"""Offline D7 build from an explicitly selected immutable D6 parent."""
from importlib.resources import files
from pathlib import Path
import json
import platform

from drift_data.identity import build_id
from drift_data.schemas import ContractError
from drift_data.storage.store import Store,canonical,digest
from .artifacts import read,publish,D6_TABLES
from .parquet import parquet_rows
from .run import runtime_dependencies
from .daily import daily_prices,returns,aligned_pair,counts,DAILY_PRICE_CONTRACT,RETURN_CONTRACT

VERSION='d7-daily-returns-v1'


def derive(config,parent_id):
    store=Store(config.data_root)
    parent=read(store,parent_id)
    if parent['kind']!='d6_normalization':
        raise ContractError('D7 requires an explicit D6 parent.')
    directory=store.root/'normalizations'/parent_id
    selection=json.loads((directory/'selection.json').read_bytes())
    coverage=json.loads((directory/'coverage.json').read_bytes())
    primary=selection['sources'][0]['captured_plan']
    if primary['symbols']!=list(config.symbols) or primary['currency']!=config.currency:
        raise ContractError('Daily parent scope mismatch.')
    selection['parent_normalization']=parent
    package_root=Path(__file__).resolve().parents[1]
    source_tree=digest(canonical({str(p.relative_to(package_root)):digest(p.read_bytes()) for p in sorted(package_root.rglob('*')) if p.suffix in {'.py','.json'}}))
    schema_root=Path(str(files('drift_data').joinpath('contracts')))
    dependencies=runtime_dependencies()
    runtime={'python':platform.python_version(),'implementation':platform.python_implementation(),
             'system':platform.system(),'machine':platform.machine()}
    descriptor={'schema_version':1,'transform_version':VERSION,
        'config_hash':digest(canonical({'parent':parent_id,'symbols':list(config.symbols),'currency':config.currency,
                                       'price':DAILY_PRICE_CONTRACT,'returns':RETURN_CONTRACT,'dependencies':dependencies,'runtime':runtime})),
        'source_tree_hash':source_tree,'calendar_hash':parent['build_inputs']['calendar_hash'],
        'schema_hash':digest(b''.join(p.read_bytes() for p in sorted(schema_root.glob('*.json')))),
        'endpoint_contract_hash':digest(canonical({'parent':parent['build_inputs']['endpoint_contract_hash'],
                                                 'price':DAILY_PRICE_CONTRACT,'returns':RETURN_CONTRACT})),
        'source_content_hashes':sorted({parent['manifest_hash'],digest(canonical(selection)),*parent['file_hashes'].values()})}
    identifier=build_id(descriptor)
    tables={name:parquet_rows(name,(directory/(name+'.parquet')).read_bytes()) for name in D6_TABLES}
    # One self-contained derivative: rekey dependent rows without editing parent bytes.
    for rows in tables.values():
        for row in rows:
            if 'dataset_id' in row:row['dataset_id']=identifier
    tables['daily_prices']=daily_prices(identifier,tables['sessions'],tables['vendor_bars'])
    effects=coverage['action_normalization']['transitions']
    tables['returns']=returns(identifier,tables['sessions'],tables['daily_prices'],effects,tables['instruments'])
    tables['aligned_pair']=aligned_pair(identifier,tables['sessions'],tables['daily_prices'],tables['returns'])
    report={'version':1,'price_contract':DAILY_PRICE_CONTRACT,'return_contract':RETURN_CONTRACT,
        'counts':counts(tables['daily_prices'],tables['returns'],tables['aligned_pair']),
        'historical_identity_continuity':'unverified','assurance':'mathematical_validity_is_not_dataset_readiness',
        'parent_normalization_id':parent_id}
    coverage.update(dataset_id=identifier,dataset_ready=False,daily_returns=report)
    coverage['derivation_runtime']={'dependencies':dependencies,'runtime':runtime}
    coverage['limitations']=[
        'D7 daily-return partial artifact; D8 quality/readiness gates have not run.',
        'Daily vendor closes are qualifying-trade aggregates, not certified official exchange closes or execution prices.',
        'Bar timestamps alone do not establish the session eligibility of the OHLC fields.',
        'Historical identity continuity, vendor event completeness, delivery times and finality remain unverified.',
        'Gross return indices are measurement series, not executable prices; no tax/cost assumptions or model work.',
        'Existing regular-session minute references retain their original method and limited coverage.']
    publish(store,descriptor,tables,coverage,selection)
    manifest=read(store,identifier)
    return {'normalization_id':identifier,'parent_normalization_id':parent_id,'price_method':DAILY_PRICE_CONTRACT['version'],
            'dataset_ready':False,'row_counts':manifest['row_counts'],'logical_hashes':manifest['logical_hashes'],
            'coverage':report['counts'],'network_requests':0}
