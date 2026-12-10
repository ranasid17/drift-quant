"""D6 conservative action economics over verified, saved D4 action partitions.

No prices, returns, online requests, inferred events or coverage extrapolation.
Unresolved events remain rows with provenance and explicit downstream blockers.
"""
from collections import defaultdict
from datetime import date, datetime
from decimal import Decimal, localcontext
from fractions import Fraction

from drift_data.schemas import ContractError, registry
from drift_data.storage.store import canonical, digest
from .contracts import decimal_text, instant

ACTION_CONTRACT = {
    'version':'massive-actions-v1-d6-1',
    'dividends':'/stocks/v1/dividends; ex_dividend_date inclusive; no distribution filter',
    'splits':'/stocks/v1/splits; execution_date inclusive; no adjustment filter',
    'cash':'cash_amount is original event-share cash; split_adjusted_cash_amount is current-share restatement, never substituted',
    'ratio':'split_to / split_from; new shares per old share; never historical_adjustment_factor',
    'same_day':'split/cash units and multiple share changes unresolved without independent ordering evidence',
    'assurance':'complete saved queries do not independently certify the vendor event database',
    'docs':[
        'https://massive.com/docs/rest/stocks/corporate-actions/dividends',
        'https://massive.com/docs/rest/stocks/corporate-actions/splits',
        'https://massive.com/knowledge-base/article/does-massive-adjust-historic-dividends-for-splits',
    ],
}
DIVIDEND_FIELDS = {'id','ticker','ex_dividend_date','declaration_date','record_date','pay_date',
                   'currency','cash_amount','split_adjusted_cash_amount','distribution_type',
                   'frequency','historical_adjustment_factor'}
SPLIT_FIELDS = {'id','ticker','execution_date','split_from','split_to','adjustment_type','historical_adjustment_factor'}
DISTRIBUTIONS = {'recurring','special','supplemental','irregular','unknown'}
SPLITS = {'forward_split','reverse_split','stock_dividend'}


def exact_fraction(value):
    """Exact rational to v1 decimal; reject nonterminating or unrepresentable units."""
    denominator = value.denominator
    for factor in (2,5):
        while denominator % factor == 0:
            denominator //= factor
    if denominator != 1:
        raise ContractError('Nonterminating action units.')
    with localcontext() as context:
        context.prec = 120
        return decimal_text(Decimal(value.numerator)/Decimal(value.denominator))


def _date(value, reasons, field, *, required=False):
    if value is None and not required:
        return None
    try:
        if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
            raise ValueError()
        return value
    except (ValueError,TypeError):
        reasons.add('invalid_'+field)
        return None


def _number(value, reasons, field):
    try:
        text = decimal_text(value)
        if Decimal(text) <= 0:
            raise ContractError('Nonpositive action value.')
        return text
    except ContractError:
        reasons.add('invalid_'+field)
        return None


def _event(identifier, task, raw, ref, sessions):
    reasons = set()
    row = {name:None for name in registry()['tables']['actions']['fields']}
    raw_hash = digest(canonical(raw))
    row.update(schema_version=1,dataset_id=identifier,instrument_id=task['symbol'],
               action_key=raw_hash,raw_record_hash=raw_hash,source_refs=[ref])
    dividend = task['endpoint']=='dividends'
    known = DIVIDEND_FIELDS if dividend else SPLIT_FIELDS
    if set(raw)-known:
        reasons.add('unsupported_record_fields')
    if raw.get('ticker') != task['symbol']:
        raise ContractError('Action symbol mismatch.')
    event_id = raw.get('id')
    if event_id is not None and (not isinstance(event_id,str) or not event_id):
        reasons.add('invalid_event_id')
    else:
        row['provider_event_id'] = event_id
    when = 'ex_dividend_date' if dividend else 'execution_date'
    day = _date(raw.get(when),reasons,when,required=True)
    if day is not None and not task['start'] <= day <= task['end']:
        raise ContractError('Action outside bound query.')
    if day is not None and day not in sessions:
        reasons.add('non_session_action_date')
    row['effective_date'] = day
    row['ex_date'] = day if dividend else None
    row['event_type'] = 'cash_distribution' if dividend else str(raw.get('adjustment_type') or 'unknown_share_change')
    ratio = None
    if dividend:
        for source,target in [('declaration_date','declaration_date'),('record_date','record_date'),('pay_date','pay_date')]:
            row[target] = _date(raw.get(source),reasons,source)
        # Payment metadata cannot move or invalidate ex-date cash economics.
        payment_reasons = {r for r in reasons if r in {'invalid_declaration_date','invalid_record_date','invalid_pay_date'}}
        reasons -= payment_reasons
        row['distribution_type'] = raw.get('distribution_type') if isinstance(raw.get('distribution_type'),str) else None
        if row['distribution_type'] not in DISTRIBUTIONS or row['distribution_type']=='unknown':
            reasons.add('unknown_distribution_type')
        elif row['distribution_type']!='recurring':
            reasons.add('unsupported_distribution_type')
        row['currency'] = raw.get('currency') if isinstance(raw.get('currency'),str) else None
        if row['currency']!='USD':
            reasons.add('unsupported_currency')
        row['cash_amount'] = _number(raw.get('cash_amount'),reasons,'cash_amount')
        row['cash_basis'] = 'original_event_share' if row['cash_amount'] is not None else None
    else:
        payment_reasons = set()
        row['split_from'] = _number(raw.get('split_from'),reasons,'split_from')
        row['split_to'] = _number(raw.get('split_to'),reasons,'split_to')
        if row['event_type'] not in {'forward_split','reverse_split'}:
            reasons.add('unsupported_share_change')
        if row['split_from'] and row['split_to']:
            factor = Fraction(row['split_to'])/Fraction(row['split_from'])
            try:
                ratio = exact_fraction(factor)
            except ContractError:
                reasons.add('unsupported_split_precision')
            if (row['event_type']=='forward_split' and factor<=1) or (row['event_type']=='reverse_split' and factor>=1):
                reasons.add('split_direction_mismatch')
    classification = not ({'unknown_distribution_type','unsupported_record_fields'} & reasons) if dividend else row['event_type'] in SPLITS and 'unsupported_record_fields' not in reasons
    return row, {'reasons':reasons,'payment_reasons':payment_reasons,'split_factor':ratio,
                 'classification_complete':classification,'task':task,'dividend':dividend,
                 'identity_unresolved':not dividend or 'unsupported_record_fields' in reasons or
                     row['distribution_type'] is not None and row['distribution_type'] not in DISTRIBUTIONS}


def normalize_actions(identifier, partitions, sessions, dates):
    """Return typed actions, request coverage and conservative per-session effects.

    Duplicate raw records merge pointers. Conflicting IDs, ambiguous anonymous
    economic candidates, and same economics under different IDs never sum.
    Distinct identified, economically different cash events can add exactly.
    """
    session_days = {s['session_date'] for s in sessions}
    events = {}
    metadata = {}
    coverage = []
    chains = []
    parts = [p for p in partitions if p['task']['endpoint'] in {'dividends','splits'}]
    for part in sorted(parts,key=lambda p:(p['task']['symbol'],p['task']['endpoint'],p['task']['start'],p['task']['id'])):
        task = part['task']; pages = part['pages']; keys = []
        complete = part['status']=='complete' and bool(pages)
        refs = []
        for page in pages:
            refs.append({'ref':page['ref'],'retrieved_at':page['retrieved_at']})
            payload = page['payload']
            if page['provider_status']!='OK' or not isinstance(payload.get('results'),list):
                raise ContractError('Invalid action page.')
            for i,raw in enumerate(payload['results']):
                if not isinstance(raw,dict):
                    raise ContractError('Invalid action record.')
                ref = dict(page['ref'],json_pointer=page['ref']['json_pointer']+'/'+str(i))
                row,info = _event(identifier,task,raw,ref,session_days)
                key = (task['symbol'],task['endpoint'],row['raw_record_hash'])
                keys.append(key)
                if key in events:
                    events[key]['source_refs'].append(ref)
                else:
                    events[key],metadata[key] = row,info
        chain = {'task':task,'status':part['status'],'snapshot_id':part['snapshot_id'],'pages':refs}
        chain_hash = digest(canonical(chain)); chains.append(dict(chain,page_chain_hash=chain_hash))
        coverage.append({'schema_version':1,'dataset_id':identifier,'instrument_id':task['symbol'],
            'action_type':task['endpoint'],'interval_start':task['start'],'interval_end':task['end'],
            'endpoint_contract_id':task['contract'],
            'retrieved_at':max((instant(datetime.fromisoformat(p['retrieved_at'].replace('Z','+00:00'))) for p in pages),default=None),
            'page_chain_hash':chain_hash,'request_complete':complete,'entitlement_verified':complete,
            'classification_complete':complete and all(metadata[k]['classification_complete'] for k in keys),
            'no_events':complete and not keys})
    # Group IDs globally, including changed dates, before any arithmetic.
    groups = defaultdict(list)
    for key,row in events.items():
        info=metadata[key]; day=row['effective_date']
        if row['provider_event_id']:
            groups[('id',row['instrument_id'],info['dividend'],row['provider_event_id'])].append(key)
        else:
            groups[('anonymous',row['instrument_id'],info['dividend'],day,row['distribution_type'],row['event_type'])].append(key)
        economic = {k:row[k] for k in ('event_type','effective_date','currency','cash_amount','distribution_type','split_from','split_to')}
        groups[('economics',row['instrument_id'],digest(canonical(economic)))].append(key)
    for keys in groups.values():
        if len(keys)>1:
            for key in keys: metadata[key]['reasons'].add('duplicate_conflict')
    by_day = defaultdict(list)
    for key,row in events.items():
        by_day[row['instrument_id'],row['effective_date']].append(key)
    for keys in by_day.values():
        split_keys = [k for k in keys if not metadata[k]['dividend']]
        if len(split_keys)>1:
            for key in split_keys: metadata[key]['reasons'].add('ambiguous_split_order')
        if split_keys:
            for key in keys:
                if metadata[key]['dividend']: metadata[key]['reasons'].add('ambiguous_action_units')
    def covered(symbol,endpoint,start,end):
        intervals = sorted((r['interval_start'],r['interval_end']) for r in coverage
                           if r['instrument_id']==symbol and r['action_type']==endpoint and r['request_complete'])
        cursor = date.fromisoformat(start).toordinal()
        for lower,upper in intervals:
            a,b = date.fromisoformat(lower).toordinal(),date.fromisoformat(upper).toordinal()
            if a>cursor: break
            if b>=cursor: cursor=b+1
        return cursor>date.fromisoformat(end).toordinal()
    # Prior-share cash requires absence of an unresolved share change on that date.
    for key,row in events.items():
        info=metadata[key]; day=row['effective_date']
        if info['dividend'] and day and not covered(row['instrument_id'],'splits',day,day):
            info['reasons'].add('unknown_split_coverage')
        if info['dividend'] and not info['reasons']:
            row['prior_share_cash'] = row['cash_amount']
        row['verification_state'] = 'verified' if not info['reasons'] else 'blocked'
        row['source_refs'] = sorted({canonical(r):r for r in row['source_refs']}.values(),key=canonical)
    transitions = []
    for symbol in ('XOM','XLE'):
        for session in sorted(sessions,key=lambda s:s['session_date']):
            day=session['session_date']; previous=session['previous_session']
            lower = date.fromordinal(date.fromisoformat(previous).toordinal()+1).isoformat() if previous else dates['start']
            reasons = set(); selected=[]; persistent=[]
            for endpoint in ('dividends','splits'):
                if not covered(symbol,endpoint,lower,day): reasons.add('unknown_'+endpoint+'_coverage')
            for key,row in events.items():
                if row['instrument_id']!=symbol: continue
                info=metadata[key]; effective=row['effective_date']
                uncertain_date = effective is None
                active = lower <= (effective or info['task']['start']) <= day
                if active: selected.append(key); reasons.update(info['reasons'])
                if info['identity_unresolved'] and info['reasons'] and (effective or info['task']['start'])<=day:
                    reasons.add('unresolved_share_continuity'); persistent.append(key)
                if uncertain_date and info['task']['start']<=day<=info['task']['end']:
                    reasons.add('unknown_action_date'); selected.append(key)
            selected = sorted(set(selected)); cash='0'; factor='1'
            if not reasons:
                try:
                    cash = exact_fraction(sum((Fraction(events[k]['prior_share_cash']) for k in selected if metadata[k]['dividend']),Fraction(0)))
                    splits=[metadata[k]['split_factor'] for k in selected if not metadata[k]['dividend']]
                    factor = splits[0] if splits else '1'
                except (ContractError,TypeError): reasons.add('unsupported_action_precision')
            transitions.append({'instrument_id':symbol,'session_date':day,'previous_session':previous,
                'actions_valid':not reasons,'split_factor':None if reasons else factor,
                'cash_per_prior_share':None if reasons else cash,
                'payment_metadata_ready':not reasons and all(events[k]['pay_date'] is not None and not metadata[k]['payment_reasons'] for k in selected if metadata[k]['dividend']),
                'action_keys':sorted({events[k]['action_key'] for k in selected+persistent}), 'reasons':sorted(reasons)})
    decisions = [{'instrument_id':events[k]['instrument_id'],'action_key':events[k]['action_key'],
                  'reasons':sorted(metadata[k]['reasons']),'payment_metadata_reasons':sorted(metadata[k]['payment_reasons']),
                  'payment_metadata_ready':not metadata[k]['dividend'] or events[k]['pay_date'] is not None and not metadata[k]['payment_reasons'],
                  'split_factor':metadata[k]['split_factor']} for k in sorted(events)]
    report={'version':1,'contract':ACTION_CONTRACT,'vendor_event_completeness':'unverified',
            'historical_availability':'unknown','scope_start':dates['start'],'scope_end':dates['end'],
            'page_chains':chains,'decisions':decisions,'transitions':transitions,
            'request_coverage_complete':all(covered(s,e,dates['start'],dates['end']) for s in ('XOM','XLE') for e in ('dividends','splits')),
            'limitations':['Only queried dividends and share-change endpoints are covered; absence of mergers, spin-offs or ticker changes is not independently established.',
                           'Unresolved share changes block subsequent continuity; no automatic resolution or date shifting.',
                           'Payment-date readiness is distinct from ex-date economics. No return calculation or D8 readiness gate has run.']}
    return sorted(events.values(),key=lambda r:(r['instrument_id'],r['action_key'])),coverage,report


def validate_action_report(tables, report):
    """Validate persisted D6 evidence and its cross-table links on publish/read."""
    import json
    from importlib.resources import files
    from jsonschema import Draft202012Validator
    from drift_data.schemas import FORMATS
    schema=json.loads(files('drift_data').joinpath('contracts/action_normalization_report.schema.json').read_text())
    if not Draft202012Validator(schema,format_checker=FORMATS).is_valid(report):
        raise ContractError('Invalid D6 action report.')
    actions={(r['instrument_id'],r['action_key']):r for r in tables['actions']}
    decisions={(r['instrument_id'],r['action_key']):r for r in report['decisions']}
    if len(decisions)!=len(report['decisions']) or set(decisions)!=set(actions):
        raise ContractError('Action decision inventory mismatch.')
    for key,row in actions.items():
        reasons=decisions[key]['reasons']
        if reasons!=sorted(set(reasons)) or row['verification_state']!=('blocked' if reasons else 'verified'):
            raise ContractError('Action verification state mismatch.')
        if reasons and row['prior_share_cash'] is not None:
            raise ContractError('Blocked cash has a usable entitlement.')
        if row['event_type']=='cash_distribution' and not reasons and row['prior_share_cash']!=row['cash_amount']:
            raise ContractError('Cash share basis mismatch.')
    expected={(s,r['session_date']) for s in ('XOM','XLE') for r in tables['sessions']}
    observed={(r['instrument_id'],r['session_date']) for r in report['transitions']}
    if expected!=observed or len(observed)!=len(report['transitions']):
        raise ContractError('Incomplete action transition spine.')
    for row in report['transitions']:
        if row['reasons']!=sorted(set(row['reasons'])) or row['actions_valid']!= (not row['reasons']):
            raise ContractError('Action transition validity mismatch.')
        if any((row['instrument_id'],key) not in actions for key in row['action_keys']):
            raise ContractError('Action transition lineage mismatch.')
        for field in ('split_factor','cash_per_prior_share'):
            if (row[field] is not None)!=row['actions_valid']:
                raise ContractError('Action effect nullability mismatch.')
        if not row['actions_valid'] and row['payment_metadata_ready']:
            raise ContractError('Blocked transition claims payment readiness.')
    chains={r['page_chain_hash']:r for r in report['page_chains']}
    if len(chains)!=len(report['page_chains']) or set(chains)!={r['page_chain_hash'] for r in tables['action_coverage']}:
        raise ContractError('Action page-chain inventory mismatch.')
    for row in tables['action_coverage']:
        chain=dict(chains[row['page_chain_hash']]);recorded=chain.pop('page_chain_hash')
        task=chain['task']
        if digest(canonical(chain))!=recorded or (row['instrument_id'],row['action_type'],row['interval_start'],row['interval_end'],row['endpoint_contract_id'])!=(task['symbol'],task['endpoint'],task['start'],task['end'],task['contract']):
            raise ContractError('Action query lineage mismatch.')
        complete=chain['status']=='complete' and bool(chain['pages'])
        retrieved=max((instant(datetime.fromisoformat(p['retrieved_at'].replace('Z','+00:00'))) for p in chain['pages']),default=None)
        if row['request_complete']!=complete or row['entitlement_verified']!=complete or row['retrieved_at']!=retrieved:
            raise ContractError('Action coverage evidence mismatch.')
        matching=[(key,event) for key,event in actions.items() if any(ref['snapshot_id']==chain['snapshot_id'] for ref in event['source_refs'])]
        classified=complete and all('unknown_distribution_type' not in decisions[key]['reasons'] and
                                   'unsupported_record_fields' not in decisions[key]['reasons'] and
                                   (event['event_type']=='cash_distribution' or event['event_type'] in SPLITS)
                                   for key,event in matching)
        if row['no_events']!=(complete and not matching) or row['classification_complete']!=classified:
            raise ContractError('Action classification or empty-result mismatch.')
    known_pages={(p['ref']['snapshot_id'],p['ref']['partition_id'],p['ref']['page_index'],p['ref']['content_hash'])
                 for chain in chains.values() for p in chain['pages']}
    for event in actions.values():
        if any((ref['snapshot_id'],ref['partition_id'],ref['page_index'],ref['content_hash']) not in known_pages for ref in event['source_refs']):
            raise ContractError('Action source page mismatch.')
