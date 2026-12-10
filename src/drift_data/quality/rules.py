"""Pure deterministic findings and capability gates over verified D7 tables."""
from collections import Counter,defaultdict
from decimal import Decimal
from fractions import Fraction
from drift_data.schemas import validate_row,ContractError
from drift_data.storage.store import canonical,digest
from drift_data.normalization.daily import PRICE_METHOD

VERSION='d8-quality-v1'
CAPABILITIES=('raw_prices_ready','regular_session_prices_ready','total_returns_ready','aligned_pair_ready','payment_metadata_ready')
DAILY=('raw_prices_ready','total_returns_ready','aligned_pair_ready')
RETURNS=('total_returns_ready','aligned_pair_ready')
REGULAR=('regular_session_prices_ready',)
PAYMENT=('payment_metadata_ready',)
REMEDIATION={
 'incomplete_acquisition':'Resolve or explicitly version the incomplete source acquisition; do not rewrite its historical evidence.',
 'historical_identity_unverified':'Provide versioned evidence/resolution of identity and share continuity across the requested interval.',
 'historical_availability_unknown':'Require separately verified historical delivery/finality for any point-in-time consumer.',
 'vendor_event_completeness_unverified':'Retain the vendor coverage limitation; request completeness is not independent event assurance.',
 'zero_volume':'Inspect source trades/coverage; preserve the observed zero without clipping or deletion.',
 'large_total_return':'Inspect price/action lineage; preserve the observed return without clipping or deletion.',
}


def threshold(value):
    from drift_data.normalization.contracts import decimal_text
    text=decimal_text(value)
    if not 0<Decimal(text)<=1:raise ContractError('Jump threshold must be in (0,1].')
    return text


def spans(days,expected):
    selected=set(days);result=[];positions={day:i for i,day in enumerate(expected)}
    for day in expected:
        if day not in selected:continue
        if result and positions[day]==positions[result[-1]['end']]+1:
            result[-1]['end']=day;result[-1]['sessions']+=1
        else:result.append({'start':day,'end':day,'sessions':1})
    return result


def envelope(days,expected):
    selected=sorted(set(days))
    return {'start':selected[0] if selected else None,'end':selected[-1] if selected else None,
            'sessions':len(selected),'spans':spans(selected,expected)}


def portable_ref(ref):
    return {k:ref[k] for k in ('content_hash','page_index','json_pointer')}


def finding(rule,symbol,start,end,entity,expected,actual,affected,refs=(),severity='error'):
    refs=sorted({canonical(r):r for r in refs}.values(),key=canonical)
    semantic={'rule':rule,'rule_version':VERSION,'instrument_id':symbol,'interval_start':start,'interval_end':end,
        'entity_key':entity,'expected':expected,'actual':actual,'affected_capabilities':sorted(affected),
        'severity':severity,'source_refs':sorted({canonical(portable_ref(r)):portable_ref(r) for r in refs}.values(),key=canonical)}
    return {'schema_version':1,'audit_id':'pending','issue_id':digest(canonical(semantic)),
            **{k:v for k,v in semantic.items() if k!='source_refs'},'source_refs':refs,'resolution_state':'open'}


def _refs(rows):
    return [ref for row in rows for ref in row.get('source_refs',[])]


def _group_invalid(issues,rows,expected,symbol,table,affected):
    by_reason=defaultdict(list)
    for row in rows:
        for reason in row['reasons']:by_reason[reason].append(row['session_date'])
    by_day={r['session_date']:r for r in rows}
    for reason,days in sorted(by_reason.items()):
        for span in spans(days,expected):
            selected=[by_day[d] for d in expected if span['start']<=d<=span['end']]
            issues.append(finding(reason,symbol,span['start'],span['end'],[table,symbol,span['start'],span['end']],
                'supported observation on every expected session',f"{span['sessions']} affected expected sessions",
                affected,_refs(selected),severity='info' if reason=='initial_seed' else 'error'))


def _verdict(issues,cap,symbol,usable):
    blocked=sorted(r['issue_id'] for r in issues if r['severity']=='error' and cap in r['affected_capabilities']
                   and (symbol is None or r['instrument_id'] in (None,symbol)))
    ready=not blocked
    return {'ready':ready,'status':'ready' if ready else 'partial' if usable else 'blocked','blocker_ids':blocked}


def evaluate(identifier,tables,coverage,selection,jump_threshold):
    days=[s['session_date'] for s in sorted(tables['sessions'],key=lambda r:r['session_date'])]
    if not days:raise ContractError('Audit requires expected sessions.')
    start,end=coverage['requested_start'],coverage['requested_end'];ret_days=days[1:]
    issues=[];counts={};envelopes={};usable={}
    actions={(r['instrument_id'],r['action_key']):r for r in tables['actions']}
    for source in selection['sources']:
        if source['captured_state']['status']!='complete':
            for symbol in ('XOM','XLE'):
                issues.append(finding('incomplete_acquisition',symbol,start,end,['acquisition',symbol,source['captured_plan']['selection']],
                    'complete acquisition',source['captured_state']['status'],CAPABILITIES))
    for symbol in ('XOM','XLE'):
        prices=[r for r in tables['daily_prices'] if r['instrument_id']==symbol]
        minute=[r for r in tables['session_prices'] if r['instrument_id']==symbol]
        returns=[r for r in tables['returns'] if r['instrument_id']==symbol]
        effects=[r for r in coverage['action_normalization']['transitions'] if r['instrument_id']==symbol]
        instrument=next(r for r in tables['instruments'] if r['instrument_id']==symbol)
        if not instrument['identity_verified']:
            issues.append(finding('identity_unverified',symbol,start,end,['instruments',symbol],'verified observed identity','unverified',CAPABILITIES,instrument['source_refs']))
        # D7's captured one-date aliases do not prove historical continuity.
        if coverage['daily_returns']['historical_identity_continuity']!='verified':
            issues.append(finding('historical_identity_unverified',symbol,start,end,['aliases',symbol],
                'verified historical identity/share continuity','unverified',RETURNS,instrument['source_refs']))
        issues.append(finding('historical_availability_unknown',symbol,start,end,['availability',symbol],
            'verified historical delivery/finality','unknown',(),severity='warning'))
        issues.append(finding('vendor_event_completeness_unverified',symbol,start,end,['action_coverage',symbol],
            'independent vendor event-database assurance','unverified',(),severity='warning'))
        _group_invalid(issues,prices,days,symbol,'daily_prices',DAILY)
        _group_invalid(issues,minute,days,symbol,'session_prices',REGULAR)
        return_evidence=[]
        price_map={r['session_date']:r for r in prices}
        for row in returns:
            parents=[price_map[d] for d in (row['session_date'],row['previous_expected_session']) if d in price_map]
            parents += [actions[symbol,k] for k in row['action_keys']]
            return_evidence.append(dict(row,source_refs=_refs(parents)))
        _group_invalid(issues,return_evidence,days,symbol,'returns',RETURNS)
        action_rows=[dict(r,reasons=r['reasons']) for r in effects]
        for row in action_rows:
            row['source_refs']=_refs([actions[symbol,key] for key in row['action_keys']])
        _group_invalid(issues,action_rows,days,symbol,'action_transitions',RETURNS+PAYMENT)
        for decision in coverage['action_normalization']['decisions']:
            if decision['instrument_id']!=symbol:continue
            event=actions[symbol,decision['action_key']];day=event['effective_date']
            for reason in decision['reasons']:
                issues.append(finding(reason,symbol,day or start,day or end,['actions',symbol,decision['action_key']],
                    'supported action with verified prior-share units','blocked',RETURNS+PAYMENT,event['source_refs']))
            if not decision['payment_metadata_ready']:
                issues.append(finding('payment_date_missing',symbol,day or start,day or end,['actions',symbol,decision['action_key']],
                    'valid payment metadata','missing or invalid',PAYMENT,event['source_refs']))
        for row in tables['action_coverage']:
            if row['instrument_id']==symbol and not (row['request_complete'] and row['classification_complete'] and row['entitlement_verified']):
                issues.append(finding('action_query_incomplete',symbol,row['interval_start'],row['interval_end'],
                    ['action_coverage',symbol,row['action_type'],row['interval_start']],
                    'complete, entitled, classified query','incomplete',RETURNS+PAYMENT,
                    [p['ref'] for chain in coverage['action_normalization'].get('page_chains',[]) if chain['page_chain_hash']==row['page_chain_hash'] for p in chain['pages']]))
        for row in prices+minute:
            if row.get('volume') is not None and Decimal(row['volume'])==0:
                issues.append(finding('zero_volume',symbol,row['session_date'],row['session_date'],
                    ['daily_prices' if row['price_method']==PRICE_METHOD else 'session_prices',symbol,row['session_date']],
                    'review zero volume','0',(),row['source_refs'],severity='warning'))
        # A minute row may be excluded from the aggregate: warn on its raw zero too.
        for row in tables['vendor_bars']:
            if row['instrument_id']==symbol and row['endpoint_contract_id']=='aggregates-minute-v2' and Decimal(row['volume'])==0:
                issues.append(finding('zero_volume',symbol,row['interval_start'][:10],row['interval_start'][:10],
                    ['vendor_bars',symbol,row['interval_start']], 'review zero volume','0',(),row['source_refs'],severity='warning'))
        price_by_day={r['session_date']:r for r in prices}
        for row in returns:
            if row['valid'] and abs(Fraction(str(row['total_return'])))>Fraction(jump_threshold):
                parent=price_by_day[row['previous_expected_session']]
                refs=price_by_day[row['session_date']]['source_refs']+parent['source_refs']+_refs([actions[symbol,k] for k in row['action_keys']])
                issues.append(finding('large_total_return',symbol,row['session_date'],row['session_date'],
                    ['returns',symbol,row['session_date']], 'absolute gross total return <= '+jump_threshold,
                    str(row['total_return']),(),refs,severity='warning'))
        valid_returns=[r['session_date'] for r in returns if r['valid'] and r['session_date'] in ret_days]
        good_actions=[r['session_date'] for r in effects if r['actions_valid'] and r['session_date'] in ret_days]
        closes=[r['session_date'] for r in prices if r['close_valid']]
        segments=Counter(r['segment_id'] for r in returns if r['segment_id'] is not None)
        counts[symbol]={'expected_prices':len(days),'expected_returns':len(ret_days),'initial_seed_exclusions':1,
            'observed_daily':sum(bool(r['source_refs']) for r in prices),'daily_opens':sum(r['open_valid'] for r in prices),
            'daily_closes':len(closes),'regular_opens':sum(r['open_valid'] for r in minute),'regular_closes':sum(r['close_valid'] for r in minute),
            'valid_returns':len(valid_returns),'action_supported_returns':len(good_actions),
            'payment_supported_transitions':sum(r['payment_metadata_ready'] for r in effects),
            'index_segments':len(segments),'longest_index_segment':max(segments.values(),default=0),
            'return_reasons':dict(sorted(Counter(reason for r in returns for reason in r['reasons']).items())),
            'actions':sum(r['instrument_id']==symbol for r in tables['actions']),
            'cash_distributions':sum(r['instrument_id']==symbol and r.get('event_type')=='cash_distribution' for r in tables['actions']),
            'share_changes':sum(r['instrument_id']==symbol and r.get('event_type')!='cash_distribution' for r in tables['actions']),
            'blocked_actions':sum(r['instrument_id']==symbol and bool(r['reasons']) for r in coverage['action_normalization']['decisions'])}
        envelopes[symbol]={'requested_prices':{'start':start,'end':end},'declared_returns':{'start':ret_days[0] if ret_days else None,'end':ret_days[-1] if ret_days else None},
            'observed_prices':envelope([r['session_date'] for r in prices if r['source_refs']],days),
            'usable_prices':envelope(closes,days),'action_supported_returns':envelope(good_actions,days),
            'numerically_usable_returns':envelope(valid_returns,days),'missing_price_spans':spans(set(days)-set(closes),days),
            'invalid_return_spans':spans(set(ret_days)-set(valid_returns),days)}
        usable[symbol]={'raw_prices_ready':len(closes),'regular_session_prices_ready':counts[symbol]['regular_closes'],
            'total_returns_ready':len(valid_returns),'aligned_pair_ready':len(valid_returns),
            'payment_metadata_ready':counts[symbol]['payment_supported_transitions']}
    pair=tables['aligned_pair'];pair_returns=[r['session_date'] for r in pair if r['pair_return_valid'] and r['session_date'] in ret_days]
    counts['pair']={'expected_prices':len(days),'expected_returns':len(ret_days),
        'daily_opens':sum(r['pair_open_valid'] for r in pair),'daily_closes':sum(r['pair_close_valid'] for r in pair),'valid_returns':len(pair_returns)}
    envelopes['pair']={'numerically_usable_returns':envelope(pair_returns,days),
        'invalid_return_spans':spans(set(ret_days)-set(pair_returns),days)}
    if not ret_days:
        issues.append(finding('no_return_interval',None,start,end,['sessions'],'at least two expected sessions','seed only',RETURNS))
    issues=sorted({r['issue_id']:r for r in issues}.values(),key=lambda r:r['issue_id'])
    per_instrument={symbol:{cap:_verdict(issues,cap,symbol,usable[symbol][cap]) for cap in CAPABILITIES} for symbol in ('XOM','XLE')}
    aggregate={cap:_verdict(issues,cap,None,min(usable[s][cap] for s in ('XOM','XLE'))) for cap in CAPABILITIES}
    return {'issues':issues,'counts':counts,'envelopes':envelopes,'capabilities':{'instruments':per_instrument,'aggregate':aggregate},
        'daily_measurements_complete':all(counts[s]['daily_closes']==len(days) and counts[s]['valid_returns']==len(ret_days) for s in ('XOM','XLE')) and bool(ret_days),
        'historical_availability':'unknown','vendor_event_completeness':'unverified',
        'remediation':{r['rule']:REMEDIATION.get(r['rule'],'Resolve the scoped missing/invalid evidence and create a new immutable artifact; do not trim, fill or clip.') for r in issues if r['severity']!='info'}}


def failure(identifier):
    issue=finding('artifact_integrity_failed',None,None,None,['normalization',identifier],
        'verified D7 artifact and source lineage','verification failed',CAPABILITIES)
    return {'issues':[issue],'counts':{},'envelopes':{},
        'capabilities':{'instruments':{s:{c:_verdict([issue],c,s,0) for c in CAPABILITIES} for s in ('XOM','XLE')},
                        'aggregate':{c:_verdict([issue],c,None,0) for c in CAPABILITIES}},
        'daily_measurements_complete':False,'historical_availability':'unknown','vendor_event_completeness':'unverified',
        'remediation':{'artifact_integrity_failed':'Restore verified artifact/raw bytes or create a new version; do not consume this failed audit as ready.'}}


def logical_findings(issues,identifier):
    rows=[]
    for item in issues:
        row={k:v for k,v in item.items() if k not in ('audit_id','issue_id','source_refs')}
        row['entity_key']=[v for v in row['entity_key'] if v!=identifier]
        row['source_refs']=sorted({canonical(portable_ref(r)):portable_ref(r) for r in item['source_refs']}.values(),key=canonical)
        rows.append(row)
    return digest(canonical(sorted(rows,key=canonical)))
