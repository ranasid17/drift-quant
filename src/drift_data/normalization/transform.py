"""Pure D5 normalization. No corporate-action economics or return calculations."""
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from drift_data.provider.probe_evidence import identity_details
from drift_data.provider.sanitize import RawNumber
from drift_data.schemas import ContractError, validate_row
from drift_data.storage.store import canonical
from .contracts import NY, DAILY_CONTRACT, decimal_text, timestamp, daily_label, daily_end, instant


def refs_sorted(refs):
    return [v for _,v in sorted({canonical(r):r for r in refs}.items())]


def identities(partitions):
    instruments = {}
    aliases = {}
    for part in partitions:
        if part['task']['endpoint'] != 'identity':
            continue
        if part['status'] != 'complete' or len(part['pages']) != 1:
            raise ContractError('Verified identity source required.')
        page = part['pages'][0]
        raw = page['payload']['results']
        symbol = part['task']['symbol']
        details = identity_details(symbol,raw)
        if not details['verified']:
            raise ContractError('Instrument identity failed verification.')
        fields = details['fields']
        ref = dict(page['ref'],json_pointer='/results')
        row = {'schema_version':1,'instrument_id':symbol,'symbol':symbol,
               'security_type':fields['type'],'currency':'USD','primary_mic':fields['primary_exchange'],
               'provider_identifiers':{k:fields[k] for k in ('cik','composite_figi','share_class_figi') if isinstance(fields.get(k),str) and fields[k]},
               'listing_start':fields['list_date'],'listing_end':None,'identity_verified':True,'source_refs':[ref]}
        if symbol in instruments:
            old = instruments[symbol]
            if {k:v for k,v in old.items() if k != 'source_refs'} != {k:v for k,v in row.items() if k != 'source_refs'}:
                raise ContractError('Conflicting instrument identities.')
            old['source_refs'] = refs_sorted(old['source_refs']+[ref])
        else:
            instruments[symbol] = row
        # A date-filtered identity proves only that observation, not a historic alias interval.
        day = part['task']['end']
        key = (symbol,day)
        alias = aliases.setdefault(key,{'schema_version':1,'instrument_id':symbol,'symbol':symbol,
            'valid_from':day,'valid_to':day,'source_refs':[]})
        alias['source_refs'] = refs_sorted(alias['source_refs']+[ref])
    if set(instruments) != {'XOM','XLE'}:
        raise ContractError('Both pilot identities are required.')
    result = {'instruments':list(instruments.values()),'aliases':list(aliases.values())}
    for name,rows in result.items():
        for row in rows:
            validate_row(name,row)
    return result


def normalize_bars(partitions, session_rows):
    sessions = {s['session_date']:s for s in session_rows}
    bars, outcomes = [], []
    for part in partitions:
        task = part['task']
        if task['endpoint'] not in {'day','minute'}:
            continue
        outcome = {'acquisition_id':part['acquisition_id'],'partition_id':task['id'],
                   'symbol':task['symbol'],'endpoint':task['endpoint'],'start':task['start'],'end':task['end'],
                   'snapshot_id':part['snapshot_id'],'original_status':part['status'],
                   'original_diagnostic':part['original_diagnostic'],'reasons':[],
                   'included_rows':0,'exact_duplicates':0,'status':'unavailable'}
        outcomes.append(outcome)
        if part['status'] not in {'complete','quarantined'}:
            outcome['reasons'] = ['missing_bar']
            continue
        errors = set()
        local = {}
        for page in part['pages']:
            payload = page['payload']
            if payload.get('adjusted') is not False:
                errors.add('adjustment_mismatch')
            if payload.get('ticker') != task['symbol']:
                errors.add('identity_unverified')
            count = payload.get('queryCount')
            if count is not None and (not isinstance(count,RawNumber) or not str(count).isdigit() or len(str(count))>4 or int(count)>=5000):
                errors.add('possible_base_bar_truncation')
            for index,raw in enumerate(payload.get('results',[])):
                try:
                    start = timestamp(raw.get('t'))
                    values = {key:decimal_text(raw[key]) for key in ('o','h','l','c','v') if isinstance(raw.get(key),RawNumber)}
                    if len(values) != 5 or any(Decimal(values[k])<=0 for k in ('o','h','l','c')):
                        raise ContractError('Invalid price.')
                    if Decimal(values['v'])<0:
                        errors.add('invalid_volume')
                    if not Decimal(values['l']) <= min(Decimal(values['o']),Decimal(values['c'])) <= max(Decimal(values['o']),Decimal(values['c'])) <= Decimal(values['h']):
                        errors.add('invalid_price')
                    if task['endpoint'] == 'day':
                        label = daily_label(start)
                        end = daily_end(label)
                        if label not in {s['date'] for s in task['sessions']}:
                            errors.add('unexpected_daily_session')
                        contract = DAILY_CONTRACT
                        scope = 'vendor_daily_all_qualifying_sessions'
                    else:
                        label = start.astimezone(NY).date().isoformat()
                        end = start+timedelta(minutes=1)
                        contract = task['contract']
                        scope = 'vendor_minute_qualifying_trades'
                        expected = task['sessions'][0]
                        lo,hi = (datetime.fromisoformat(expected[x]) for x in ('open','close'))
                        if not lo<=start<hi or (start-lo).total_seconds()%60:
                            errors.add('outside_scheduled_minute')
                        if label in sessions:
                            frozen = sessions[label]
                            if instant(lo)!=frozen['open_utc'] or instant(hi)!=frozen['close_utc']:
                                errors.add('calendar_mismatch')
                    if not task['start']<=label<=task['end']:
                        errors.add('observations_outside_request')
                    ref = dict(page['ref'],json_pointer='/results/'+str(index))
                    row = {'schema_version':1,'snapshot_id':part['snapshot_id'],'instrument_id':task['symbol'],
                           'endpoint_contract_id':contract,'interval_start':instant(start),'interval_end':instant(end),
                           'source_timestamp':instant(start),'open':values['o'],'high':values['h'],'low':values['l'],
                           'close':values['c'],'volume':values['v'],'adjusted':False,'volume_scope':scope,
                           'raw_symbol':task['symbol'],'provider_status':page['provider_status'],'source_refs':[ref]}
                    validate_row('vendor_bars',row)
                    key = row['interval_start']
                    if key in local:
                        old = local[key]
                        if any(old[k]!=row[k] for k in ('open','high','low','close','volume','interval_end')):
                            errors.add('duplicate_conflict')
                        else:
                            old['source_refs']=refs_sorted(old['source_refs']+row['source_refs'])
                            old['provider_status']='|'.join(sorted(set(old['provider_status'].split('|'))|{row['provider_status']}))
                            outcome['exact_duplicates'] += 1
                    else:
                        local[key] = row
                except (ContractError,KeyError,TypeError,ValueError,OverflowError):
                    errors.add('invalid_price_or_timestamp')
        if errors:
            outcome.update(status='quarantined',reasons=sorted(errors))
        else:
            outcome.update(status='included',included_rows=len(local))
            bars.extend(local.values())
    # Competing selected snapshots may not silently choose different economics.
    grouped = defaultdict(list)
    for row in bars:
        grouped[(row['instrument_id'],row['endpoint_contract_id'],row['interval_start'])].append(row)
    conflicts = {key for key,rows in grouped.items() if len({tuple(r[k] for k in ('open','high','low','close','volume','interval_end')) for r in rows})>1}
    if conflicts:
        affected = {r['snapshot_id'] for key in conflicts for r in grouped[key]}
        bars = [r for r in bars if r['snapshot_id'] not in affected]
        for o in outcomes:
            if o['snapshot_id'] in affected:
                o.update(status='quarantined',included_rows=0,reasons=['duplicate_conflict'])
    bars.sort(key=lambda r:(r['snapshot_id'],r['instrument_id'],r['endpoint_contract_id'],r['interval_start']))
    outcomes.sort(key=lambda o:(o['acquisition_id'],o['partition_id']))
    return bars,outcomes


def session_prices(dataset_id, session_rows, bars, outcomes=()):
    minutes = defaultdict(dict)
    for row in bars:
        if row['endpoint_contract_id'] != 'aggregates-minute-v2':
            continue
        key = (row['instrument_id'],row['interval_start'])
        old = minutes[row['instrument_id']].get(row['interval_start'])
        if old:
            # Conflicting selected economics have already been quarantined.
            old = dict(old,source_refs=refs_sorted(old['source_refs']+row['source_refs']))
        minutes[row['instrument_id']][row['interval_start']] = old or row
    out = []
    for symbol in ('XOM','XLE'):
        for session in session_rows:
            lo,hi=(datetime.fromisoformat(session[x].replace('Z','+00:00')) for x in ('open_utc','close_utc'))
            starts=[instant(lo+timedelta(minutes=i)) for i in range(int((hi-lo).total_seconds()/60))]
            observed=[minutes[symbol][s] for s in starts if s in minutes[symbol]]
            first,last=minutes[symbol].get(starts[0]),minutes[symbol].get(starts[-1])
            complete=len(observed)==len(starts)
            reasons=[]
            if not complete: reasons.append('missing_bar')
            if first is None or last is None: reasons.append('missing_boundary_minute')
            for outcome in outcomes:
                if (outcome['endpoint']=='minute' and outcome['symbol']==symbol
                        and outcome['start']<=session['session_date']<=outcome['end']
                        and outcome['status']=='quarantined'):
                    mapped = {'invalid_volume','invalid_price','duplicate_conflict','adjustment_mismatch','identity_unverified'}
                    reasons.extend(set(outcome['reasons']) & mapped)
                    if set(outcome['reasons'])-mapped:
                        reasons.append('price_semantics_unverified')
            row={'schema_version':1,'dataset_id':dataset_id,'instrument_id':symbol,'session_date':session['session_date'],
                 'open':first['open'] if first else None,'close':last['close'] if last else None,
                 'high':None,'low':None,'volume':None,
                 'observed_open_start':first['interval_start'] if first else None,
                 'observed_open_end':first['interval_end'] if first else None,
                 'observed_close_start':last['interval_start'] if last else None,
                 'observed_close_end':last['interval_end'] if last else None,
                 'open_print_time':None,'close_print_time':None,'price_method':'regular-session-method-v2',
                 'currency':'USD','open_valid':bool(first),'close_valid':bool(last),
                 'session_semantics_verified':bool(observed),'historical_availability':'unknown',
                 'reasons':sorted(set(reasons)),'source_refs':refs_sorted([ref for b in observed for ref in b['source_refs']])}
            if complete:
                row['high']=decimal_text(max(Decimal(b['high']) for b in observed))
                row['low']=decimal_text(min(Decimal(b['low']) for b in observed))
                with localcontext() as context:
                    context.prec=60
                    row['volume']=decimal_text(sum((Decimal(b['volume']) for b in observed),Decimal(0)))
            validate_row('session_prices',row)
            out.append(row)
    return out
