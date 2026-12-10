"""Offline D8 orchestration; a successful audit can disclose failed quality gates."""
import json
import platform
from pathlib import Path
from importlib.resources import files
from drift_data.schemas import ContractError
from drift_data.provider.errors import ProviderError
from drift_data.storage.store import Store,StorageError,_hash,canonical,digest
from drift_data.normalization.artifacts import D7_TABLES
from drift_data.normalization.daily import PRICE_METHOD,DAILY_PRICE_CONTRACT,RETURN_CONTRACT
from drift_data.normalization.run import runtime_dependencies
from . import evidence,artifacts
from .rules import VERSION,CAPABILITIES,threshold,evaluate,failure,logical_findings


def _fingerprint(store,identifier):
    directory=store.root/'normalizations'/identifier
    if directory.is_symlink():raise StorageError('Audit input directory symlink rejected.')
    result={}
    for name in ('manifest.json','selection.json','coverage.json',*(n+'.parquet' for n in D7_TABLES)):
        path=directory/name
        if path.is_symlink():raise StorageError('Audit input symlink rejected.')
        try:result[name]=digest(path.read_bytes())
        except FileNotFoundError:result[name]='missing'
    if directory.is_dir():result['inventory_hash']=digest(canonical(sorted(p.name for p in directory.iterdir())))
    return digest(canonical(result))


def _traces(tables):
    price={(r['instrument_id'],r['session_date']):r for r in tables['daily_prices']}
    actions={(r['instrument_id'],r['action_key']):r for r in tables['actions']}
    observations=sorted(tables['returns'],key=lambda r:(r['session_date'],r['instrument_id']))
    examples=[]
    for label,predicate in [('ordinary',lambda r:r['valid'] and not r['action_keys']),
                            ('cash_event',lambda r:r['valid'] and any(actions[r['instrument_id'],k]['event_type']=='cash_distribution' for k in r['action_keys'])),
                            ('invalid_or_seed',lambda r:not r['valid'])]:
        row=next((r for r in observations if predicate(r)),None)
        if row is not None:
            examples.append({'kind':label,'synthetic':False,'return':row,'current_price':price[row['instrument_id'],row['session_date']],
                'previous_price':price.get((row['instrument_id'],row['previous_expected_session'])),
                'actions':[actions[row['instrument_id'],k] for k in row['action_keys']]})
    return examples


def audit(config,identifier,*,jump_threshold='0.25',require_ready=None):
    _hash(identifier);jump=threshold(jump_threshold)
    if require_ready is not None and require_ready not in CAPABILITIES:raise ContractError('Unknown audit capability.')
    store=Store(config.data_root);fingerprint=_fingerprint(store,identifier)
    verified=False;manifest=None;tables={};coverage={};selection={};parts=[];snapshots={}
    try:
        manifest,tables,coverage,selection,parts,snapshots=evidence.load(store,identifier,config)
        if _fingerprint(store,identifier)!=fingerprint:raise StorageError('Audit input changed.')
        result=evaluate(identifier,tables,coverage,selection,jump);verified=True
    except (StorageError,ContractError,ProviderError,OSError,ValueError,TypeError,KeyError,IndexError):
        # Never trust corrupt artifact content enough to display arbitrary text.
        result=failure(identifier)
    package=Path(__file__).resolve().parents[1]
    source_hash=digest(canonical({str(p.relative_to(package)):digest(p.read_bytes()) for p in sorted(package.rglob('*')) if p.suffix in {'.py','.json'}}))
    schema_hash=digest(files('drift_data').joinpath('contracts/quality_report.schema.json').read_bytes())
    descriptor={'version':VERSION,'dataset_id':identifier,'input_fingerprint':fingerprint,
        'dataset_manifest_hash':manifest['manifest_hash'] if verified else None,'source_tree_hash':source_hash,
        'schema_hash':schema_hash,'jump_threshold':jump,'source_snapshot_hashes':sorted(set(snapshots.values())) if verified else [],
        'dependencies':runtime_dependencies(),'runtime':{'python':platform.python_version(),'implementation':platform.python_implementation(),
        'system':platform.system(),'machine':platform.machine()}}
    audit_id=digest(canonical(descriptor))
    for row in result['issues']:row['audit_id']=audit_id
    report={'schema_version':1,'audit_id':audit_id,'dataset_id':identifier,'price_method':PRICE_METHOD,
        'artifact_verified':verified,'dataset_ready':False,'publication_status':'audit_sidecar',
        'build_inputs':descriptor,'rule_contract':{'version':VERSION,'jump_threshold':jump,'first_return':'one disclosed initial seed; no internal trimming',
            'ready':'all selected-capability blockers resolved over the full declared envelope',
            'warnings':'zero volume and absolute total return strictly greater than threshold; no deletion/clipping',
            'assurance':'numerical completeness is separate from historical continuity and source completion'},
        **result,'logical_findings_hash':logical_findings(result['issues'],identifier),
        'input_manifest':manifest if verified else None,
        'normalization_summary':{'exact_duplicates':sum(r['exact_duplicates'] for r in coverage['partitions']),
            'partition_statuses':{status:sum(r['status']==status for r in coverage['partitions']) for status in ('included','quarantined','unavailable')},
            'revalidated_legacy_quarantines':sum(r['original_status']=='quarantined' and r['status']=='included' for r in coverage['partitions'])} if verified else None,
        'source_evidence':[], 'traces':_traces(tables) if verified else [],
        'price_contract':DAILY_PRICE_CONTRACT,'return_contract':RETURN_CONTRACT,
        'limitations':['Daily aggregate references are not certified auction prices or executable fills.',
            'This audit does not rewrite the partial D7 artifact or certify delivery/finality.',
            'HTML rendering, portable reproduction and Docker acceptance are separate later packets.']}
    if verified:
        for source in selection['sources']:
            report['source_evidence'].append({'acquisition_id':source['acquisition_id'],'plan_id':source['plan_id'],
                'state_hash':source['state_hash'],'status':source['captured_state']['status'],'as_of':source['as_of'],
                'selection':source['captured_plan']['selection'],
                'retrieval_interval':source['retrieval_interval'],'requested':source['captured_plan']['dates'],
                'partitions':[{'symbol':r['task']['symbol'],'endpoint':r['task']['endpoint'],'start':r['task']['start'],'end':r['task']['end'],
                    'status':r['status'],'snapshot_id':r['snapshot_id'],'snapshot_hash':snapshots.get(r['snapshot_id']),
                    'observed_start':r['original_diagnostic'].get('observed_start') if r['original_diagnostic'] else None,
                    'observed_end':r['original_diagnostic'].get('observed_end') if r['original_diagnostic'] else None,
                    'row_count':r['original_diagnostic'].get('row_count') if r['original_diagnostic'] else None,
                    'access_evidence':'successful_saved_response' if r['snapshot_id'] in snapshots else 'unavailable',
                    'normalized_status':next((p['status'] for p in coverage['partitions'] if p['acquisition_id']==source['acquisition_id'] and p['partition_id']==r['task']['id']),'not_applicable')}
                    for r in source['partitions']]})
    artifacts.publish(config,store,report)
    gate=report['capabilities']['aggregate'][require_ready]['ready'] if require_ready else None
    return {'dataset_id':identifier,'audit_id':audit_id,'artifact_verified':verified,'dataset_ready':False,
        'daily_measurements_complete':report['daily_measurements_complete'],'issues':len(report['issues']),
        'severity_counts':{severity:sum(r['severity']==severity for r in report['issues']) for severity in ('error','warning','info')},
        'capabilities':report['capabilities']['aggregate'],'required_capability':require_ready,'quality_gate_passed':gate,
        'logical_findings_hash':report['logical_findings_hash'],'network_requests':0}, 6 if not verified else 5 if gate is False else 0
