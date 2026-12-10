"""Offline verified-source normalization entry point."""
from importlib.metadata import distribution
from importlib.resources import files
from pathlib import Path
from drift_data.identity import build_id
from drift_data.storage.store import Store,canonical,digest
from .contracts import CONTRACT, METHOD_CONTRACT, DAILY_CONTRACT, daily_label
from .sources import load_sources
from .sessions import sessions_from_calendar
from .transform import identities, normalize_bars, session_prices
from .artifacts import publish,read
from datetime import datetime
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
import platform

from .actions import ACTION_CONTRACT, normalize_actions

VERSION = 'd5-normalization-v1'


def runtime_dependencies():
    pending = {'pyarrow','jsonschema','exchange-calendars','tzdata','packaging'}
    result = {}
    while pending:
        name = canonicalize_name(pending.pop())
        if name in result:
            continue
        package = distribution(name)
        result[name] = package.version
        for text in package.requires or ():
            requirement = Requirement(text)
            if requirement.marker is None or requirement.marker.evaluate({'extra':''}):
                pending.add(canonicalize_name(requirement.name))
    return dict(sorted(result.items()))


def normalize(config, acquisition, minute_acquisitions=(), *, with_actions=False):
    plan,parts,selection,hashes = load_sources(config,acquisition,minute_acquisitions,with_actions=with_actions)
    calendar_hash = digest(canonical(plan['calendar']))
    schema_hash = digest(b''.join(p.read_bytes() for p in sorted(Path(str(files('drift_data').joinpath('contracts'))).glob('*.json'))))
    package_root = Path(__file__).resolve().parents[1]
    source_tree = digest(canonical({str(p.relative_to(package_root)):digest(p.read_bytes()) for p in sorted(package_root.rglob('*')) if p.suffix in {'.py','.json'}}))
    dependencies = runtime_dependencies()
    runtime = {'python':platform.python_version(),'implementation':platform.python_implementation(),
               'system':platform.system(),'machine':platform.machine()}
    descriptor = {'schema_version':1,'transform_version':'d6-actions-v1' if with_actions else VERSION,'config_hash':digest(canonical({
        'symbols':list(config.symbols),'currency':config.currency,'dates':plan['dates'],
        'selection':selection,'action_contract':ACTION_CONTRACT if with_actions else None,'dependencies':dependencies,'runtime':runtime})),
        'source_tree_hash':source_tree,'calendar_hash':calendar_hash,'schema_hash':schema_hash,
        'endpoint_contract_hash':digest(canonical({'original':plan['contracts'],'daily':CONTRACT,'method':METHOD_CONTRACT})),
        'source_content_hashes':hashes}
    identifier = build_id(descriptor)
    tables = identities(parts)
    tables['sessions'] = sessions_from_calendar(plan['calendar'],plan['dates']['start'],plan['dates']['end'],calendar_hash)
    tables['vendor_bars'],outcomes = normalize_bars(parts,tables['sessions'])
    tables['session_prices'] = session_prices(identifier,tables['sessions'],tables['vendor_bars'],outcomes)
    expected = {s['session_date'] for s in tables['sessions']}
    daily = {}
    for symbol in config.symbols:
        observed = {daily_label(datetime.fromisoformat(r['source_timestamp'].replace('Z','+00:00'))) for r in tables['vendor_bars'] if r['instrument_id']==symbol and r['endpoint_contract_id']==DAILY_CONTRACT}
        prices = [r for r in tables['session_prices'] if r['instrument_id']==symbol]
        daily[symbol] = {'expected_sessions':len(expected),'observed_daily_sessions':len(observed),
            'missing_daily_sessions':sorted(expected-observed),'open_valid':sum(r['open_valid'] for r in prices),
            'close_valid':sum(r['close_valid'] for r in prices)}
    action_parts = [p for p in selection['sources'][0]['partitions'] if p['task']['endpoint'] in {'dividends','splits'}]
    action_queries = {'partitions':len(action_parts),'completed':sum(p['status']=='complete' for p in action_parts),
                      'vendor_event_completeness':'unverified','classification':'not_run'}
    coverage = {'version':1,'dataset_id':identifier,'dataset_ready':False,'historical_availability':'unknown',
        'requested_start':plan['dates']['start'],'requested_end':plan['dates']['end'],
        'daily_contract':CONTRACT,'price_method':METHOD_CONTRACT,'action_queries':action_queries,'dependencies':dependencies,'runtime':runtime,'symbols':daily,'partitions':outcomes,
        'limitations':['D5 partial artifact; D6 actions, D7 returns and D8 quality gate have not run.',
        'Daily OHLCV includes wider vendor sessions and is not regular-session execution evidence.',
        'Identity aliases cover only explicitly observed reference dates; historical continuity is unverified.',
        'Historical delivery, vendor finality and point-in-time availability remain unknown.',
        'Original D4 diagnostics remain immutable; D5 daily timestamp interpretation is independently versioned.']}
    if with_actions:
        tables['actions'],tables['action_coverage'],report = normalize_actions(identifier,parts,tables['sessions'],plan['dates'])
        coverage['action_normalization'] = report
        coverage['limitations'][0] = 'D6 partial artifact; D7 returns and D8 quality gate have not run.'
        coverage['action_queries']['classification'] = 'see action_normalization and action_coverage'
    store = Store(config.data_root)
    publish(store,descriptor,tables,coverage,selection)
    manifest = read(store,identifier)
    return {'normalization_id':identifier,'dataset_ready':False,'row_counts':manifest['row_counts'],
            'logical_hashes':manifest['logical_hashes'],'coverage':daily}
