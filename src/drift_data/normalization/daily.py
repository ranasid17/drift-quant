"""Daily vendor references, adjacent returns and deterministic index segments.

Pure transformations; official auctions and regular-session minute proxies are
separate price conventions and cannot be substituted into this series.
"""
from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from fractions import Fraction
import math

from drift_data.schemas import ContractError, validate_row
from drift_data.storage.store import canonical, digest
from .contracts import DAILY_CONTRACT, daily_label, decimal_text

PRICE_METHOD = 'vendor-daily-unadjusted-close-v1'
RETURN_METHOD = 'adjacent-daily-gross-total-return-v1'
DAILY_PRICE_CONTRACT = {
    'version':PRICE_METHOD,
    'input':'unadjusted provider daily OHLCV; original qualifying-trade aggregate values',
    'date':'versioned provider daily timestamp label; expected exchange-session dates only',
    'close':'provider daily aggregate c; not certified official listing-exchange close',
    'eligibility':'provider sale-condition rules determine OHLC eligibility; a bar-start timestamp alone does not establish which sessions set its close',
    'availability':'historical delivery and finality unknown; no assumed 16:00 availability',
    'source_docs':'https://massive.com/docs/rest/stocks/aggregates/custom-bars',
    'close_docs':'https://massive.com/knowledge-base/article/how-do-i-get-the-official-closing-price-for-a-stock',
}
RETURN_CONTRACT = {
    'version':RETURN_METHOD,'price_method':PRICE_METHOD,
    'price_return':'k * current_close / previous_close - 1',
    'total_return':'(k * current_close + cash_per_prior_share) / previous_close - 1',
    'adjacency':'immediately previous expected session, never previous surviving observation',
    'cash':'D6 supported USD ex-date entitlement per prior-session share; missing pay date alone does not block',
    'index':'100 at eligible valid-close seed; exact rational gross compounding; float64 output; invalid return ends segment',
    'continuity':'unresolved identity/share changes prohibit seeding; historical identity assurance remains unverified',
    'interpretation':'gross ex-date measurement index; no taxes, costs, execution or promised reinvestment fill',
    'numerics':'exact decimal inputs and rational arithmetic; final finite float64; index underflow/overflow aborts publication',
    'tolerance':{'atol':1e-12,'rtol':1e-10},
}


def _unique(rows, fields):
    result={}
    for row in rows:
        key=tuple(row[f] for f in fields)
        if key in result:
            raise ContractError('Duplicate daily input key.')
        result[key]=row
    return result


def _finite(value, *, positive=False):
    try:
        result=float(value)
    except (ValueError,OverflowError):
        raise ContractError('Unrepresentable return or index.') from None
    if not math.isfinite(result) or (positive and result<=0):
        raise ContractError('Unrepresentable return or index.')
    return result


def calculate_return(previous_close, current_close, split_factor, cash_per_prior_share):
    """Independent exact-input calculation; zero/negative/float prices fail closed."""
    previous,current,k,cash=(Fraction(decimal_text(v)) for v in
                             (previous_close,current_close,split_factor,cash_per_prior_share))
    if previous<=0 or current<=0 or k<=0 or cash<0:
        raise ContractError('Invalid return economics.')
    price_gross=k*current/previous
    total_gross=(k*current+cash)/previous
    return _finite(price_gross-1),_finite(total_gross-1),total_gross


def daily_prices(identifier, sessions, bars):
    expected=_unique(sessions,('session_date',)); candidates=defaultdict(list)
    for bar in bars:
        if bar['endpoint_contract_id']!=DAILY_CONTRACT:
            continue
        day=daily_label(datetime.fromisoformat(bar['source_timestamp'].replace('Z','+00:00')))
        if day not in {key[0] for key in expected} or bar['instrument_id'] not in {'XOM','XLE'}:
            raise ContractError('Daily bar outside expected scope.')
        candidates[bar['instrument_id'],day].append(bar)
    result=[]
    for symbol in ('XOM','XLE'):
        for (day,) in sorted(expected):
            rows=candidates[symbol,day]; reasons=set(); values=None; refs=[]
            if not rows:
                reasons.add('missing_bar')
            else:
                economics=set()
                for bar in rows:
                    refs.extend(bar['source_refs'])
                    if bar['adjusted'] is not False:
                        reasons.add('adjustment_mismatch')
                    item=tuple(decimal_text(bar[k]) for k in ('open','high','low','close','volume'))
                    op,hi,lo,cl,vol=map(Decimal,item)
                    if not (0<lo<=op<=hi and lo<=cl<=hi):reasons.add('invalid_price')
                    if vol<0:reasons.add('invalid_volume')
                    economics.add(item)
                if len(economics)!=1:reasons.add('duplicate_conflict')
                if not reasons:values=next(iter(economics))
            row={'schema_version':1,'dataset_id':identifier,'instrument_id':symbol,'session_date':day,
                **{k:values[i] if values else None for i,k in enumerate(('open','high','low','close','volume'))},
                'price_method':PRICE_METHOD,'currency':'USD','open_valid':not reasons,'close_valid':not reasons,
                'historical_availability':'unknown','reasons':sorted(reasons),
                'source_refs':sorted({canonical(ref):ref for ref in refs}.values(),key=canonical)}
            validate_row('daily_prices',row);result.append(row)
    return result


def action_reasons(transition):
    if transition['actions_valid']:
        if transition['reasons'] or transition['split_factor'] is None or transition['cash_per_prior_share'] is None:
            raise ContractError('Invalid usable action transition.')
        return set()
    if not transition['reasons']:
        raise ContractError('Blocked action transition lacks reasons.')
    result=set()
    for reason in transition['reasons']:
        if reason=='unresolved_share_continuity':result.add('continuity_blocked')
        elif reason=='ambiguous_action_units':result.add('ambiguous_action_units')
        elif reason=='duplicate_conflict':result.add('duplicate_conflict')
        elif reason in {'unknown_dividends_coverage','unknown_splits_coverage','unknown_split_coverage','unknown_action_date'} or reason.startswith('invalid_ex_') or reason=='invalid_execution_date':
            result.add('action_coverage_unknown')
        else:result.add('unsupported_action')
    return result


def returns(identifier, sessions, prices, transitions, instruments):
    schedule=_unique(sessions,('session_date',)); price=_unique(prices,('instrument_id','session_date'))
    effects=_unique(transitions,('instrument_id','session_date'))
    expected={(symbol,day[0]) for symbol in ('XOM','XLE') for day in schedule}
    if set(price)!=expected or set(effects)!=expected:
        raise ContractError('Daily inputs lack the expected session spine.')
    identity={r['instrument_id']:r['identity_verified'] for r in instruments}
    if set(identity)!={'XOM','XLE'}:raise ContractError('Missing daily identities.')
    result=[]
    for symbol in ('XOM','XLE'):
        segment=None;level=None
        for (day,) in sorted(schedule):
            session=schedule[(day,)];current=price[symbol,day];previous_day=session['previous_session']
            previous=price.get((symbol,previous_day));effect=effects[symbol,day]
            if current['price_method']!=PRICE_METHOD or current['dataset_id']!=identifier or effect['previous_session']!=previous_day:
                raise ContractError('Daily input convention or adjacency mismatch.')
            reasons=action_reasons(effect)
            if not identity[symbol]:reasons.add('identity_unverified')
            if previous is None:reasons.add('initial_seed')
            elif not previous['close_valid']:reasons.add('previous_close_missing')
            if not current['close_valid']:reasons.add('missing_bar')
            valid=not reasons;price_return=total_return=None
            if valid:
                price_return,total_return,gross=calculate_return(previous['close'],current['close'],effect['split_factor'],effect['cash_per_prior_share'])
                if segment is not None:level*=gross
            can_seed=current['close_valid'] and identity[symbol] and 'continuity_blocked' not in reasons
            if not valid:
                segment=None;level=None
            if segment is None and can_seed:
                segment=digest(canonical({'method':RETURN_METHOD,'symbol':symbol,'seed_date':day}))
                level=Fraction(100)
            row={'schema_version':1,'dataset_id':identifier,'instrument_id':symbol,'session_date':day,
                'previous_expected_session':previous_day,
                'previous_price_key':[identifier,symbol,previous_day] if previous is not None else None,
                'current_price_key':[identifier,symbol,day],
                'split_factor':effect['split_factor'] if effect['actions_valid'] else None,
                'cash_per_prior_share':effect['cash_per_prior_share'] if effect['actions_valid'] else None,
                'price_return':price_return,'total_return':total_return,'valid':valid,'reasons':sorted(reasons),
                'action_keys':sorted(set(effect['action_keys'])),'segment_id':segment,
                'total_return_index':_finite(level,positive=True) if level is not None else None,'price_method':PRICE_METHOD}
            validate_row('returns',row);result.append(row)
    return result


def aligned_pair(identifier, sessions, prices, observations):
    price=_unique(prices,('instrument_id','session_date'));ret=_unique(observations,('instrument_id','session_date'))
    result=[]
    for session in sorted(sessions,key=lambda s:s['session_date']):
        day=session['session_date'];reasons=set();row={'schema_version':1,'dataset_id':identifier,
            'session_date':day,'previous_session':session['previous_session'],'next_session':session['next_session'],
            'price_method':PRICE_METHOD}
        for symbol in ('XOM','XLE'):
            p=price[symbol,day];r=ret[symbol,day];prefix=symbol.lower()
            row[prefix+'_price_key']=[identifier,symbol,day];row[prefix+'_return_key']=[identifier,symbol,day]
            row[prefix+'_open_valid']=p['open_valid'];row[prefix+'_close_valid']=p['close_valid'];row[prefix+'_return_valid']=r['valid']
            reasons.update(p['reasons']);reasons.update(r['reasons'])
        for kind in ('open','close','return'):
            row['pair_'+kind+'_valid']=row['xom_'+kind+'_valid'] and row['xle_'+kind+'_valid']
        row['reasons']=sorted(reasons);validate_row('aligned_pair',row);result.append(row)
    return result


def validate_daily_tables(tables,identifier):
    """Recompute derived references/returns/pairs; reject key or economic drift."""
    expected_prices=daily_prices(identifier,tables['sessions'],tables['vendor_bars'])
    if canonical(sorted(expected_prices,key=lambda r:(r['instrument_id'],r['session_date'])))!=canonical(sorted(tables['daily_prices'],key=lambda r:(r['instrument_id'],r['session_date']))):
        raise ContractError('Daily reference content mismatch.')
    for row in tables['returns']:
        if row['dataset_id']!=identifier or row['price_method']!=PRICE_METHOD:
            raise ContractError('Daily return identity mismatch.')
    for row in tables['aligned_pair']:
        if row['dataset_id']!=identifier or row['price_method']!=PRICE_METHOD:
            raise ContractError('Pair identity mismatch.')


def validate_daily_report(tables,report,identifier):
    if not isinstance(report,dict) or set(report)!={'version','price_contract','return_contract','counts','historical_identity_continuity','assurance','parent_normalization_id'} or report['version']!=1 or report['price_contract']!=DAILY_PRICE_CONTRACT or report['return_contract']!=RETURN_CONTRACT or report['historical_identity_continuity']!='unverified' or report['assurance']!='mathematical_validity_is_not_dataset_readiness':
        raise ContractError('Invalid daily-return report.')
    expected=returns(identifier,tables['sessions'],tables['daily_prices'],tables['_transitions'],tables['instruments'])
    if canonical(sorted(expected,key=lambda r:(r['instrument_id'],r['session_date'])))!=canonical(sorted(tables['returns'],key=lambda r:(r['instrument_id'],r['session_date']))):
        raise ContractError('Derived daily returns mismatch.')
    pairs=aligned_pair(identifier,tables['sessions'],tables['daily_prices'],expected)
    if canonical(pairs)!=canonical(sorted(tables['aligned_pair'],key=lambda r:r['session_date'])):
        raise ContractError('Derived daily pair mismatch.')
    if report['counts']!=counts(tables['daily_prices'],expected,pairs):
        raise ContractError('Daily coverage count mismatch.')


def counts(prices,observations,pairs):
    result={}
    for symbol in ('XOM','XLE'):
        p=[r for r in prices if r['instrument_id']==symbol];r=[r for r in observations if r['instrument_id']==symbol]
        reason_counts=defaultdict(int)
        for row in r:
            for reason in row['reasons']:reason_counts[reason]+=1
        segments=defaultdict(int)
        for row in r:
            if row['segment_id'] is not None:segments[row['segment_id']]+=1
        result[symbol]={'expected_sessions':len(p),'valid_opens':sum(x['open_valid'] for x in p),
            'valid_closes':sum(x['close_valid'] for x in p),'valid_returns':sum(x['valid'] for x in r),
            'invalid_return_reasons':dict(sorted(reason_counts.items())),
            'index_segments':len(segments),'longest_index_segment':max(segments.values(),default=0)}
    result['pair']={'expected_sessions':len(pairs),**{kind:sum(r['pair_'+kind+'_valid'] for r in pairs) for kind in ('open','close','return')}}
    return result
