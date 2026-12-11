"""Rebuild frozen raw inputs in isolation and retain immutable comparison evidence."""
from copy import deepcopy
from importlib.resources import files
import json
import os
from pathlib import Path
import platform
import uuid
from jsonschema import Draft202012Validator
from drift_data.storage.store import Store, StorageError, canonical, digest, _hash, _seal, _write, _sync_dir
from drift_data.quality import evidence
from drift_data.quality.artifacts import read as read_audit
from drift_data.quality.rules import evaluate
from drift_data.normalization import transform, daily
from drift_data.normalization.actions import normalize_actions
from drift_data.normalization.sessions import sessions_from_calendar
from drift_data.normalization.parquet import parquet_bytes, parquet_rows
from drift_data.normalization.run import runtime_dependencies
from . import logical


def safe_path(path):
    path = Path(path).absolute()
    aliases = {'/tmp':'/private/tmp', '/var':'/private/var', '/etc':'/private/etc'}
    if '..' in path.parts or any(p.is_symlink() and not (str(p) in aliases and str(p.resolve()) == aliases[str(p)]) for p in (path,*path.parents)):
        raise StorageError('Replay symlink rejected.')
    return path.resolve()


def tree(path):
    safe_path(path)
    for entry in path.rglob('*'):
        safe_path(entry)
        if not entry.is_file() and not entry.is_dir():
            raise StorageError('Replay special file rejected.')


def source_files():
    root = Path(str(files('drift_data')))
    return {str(p.relative_to(root)):p.read_bytes() for p in sorted(root.rglob('*'))
            if p.suffix in {'.py','.json'}}


def environment():
    source = source_files()
    return {'source_tree_hash':digest(canonical({k:digest(v) for k,v in source.items()})),
            'dependencies':runtime_dependencies(), 'python':platform.python_version(),
            'implementation':platform.python_implementation(), 'system':platform.system(),
            'machine':platform.machine(), 'logical_contract':logical.VERSION}


def load(config, identifier, audit_id=None):
    _hash(identifier)
    safe_path(config.data_root);safe_path(config.reports_root)
    for name in ('catalog.sqlite3','raw','normalizations','locks','staging','datasets','audits'):
        safe_path(config.data_root/name)
    store = Store(config.data_root)
    root = store.root/'normalizations'/identifier
    tree(root)
    selection = json.loads((root/'selection.json').read_bytes())
    # Refuse links before existing readers follow them. Only selected source IDs.
    for source in selection['sources']:
        for record in source['partitions']:
            snapshot = record['snapshot_id']
            if record['status'] in {'complete','quarantined'} and snapshot:
                from drift_data.storage.store import _name
                _name(snapshot);tree(store.root/'raw'/snapshot)
    manifest,tables,coverage,selection,parts,snapshots = evidence.load(store,identifier,config)
    saved = None
    if audit_id is not None:
        _hash(audit_id);tree(config.reports_root/identifier/audit_id)
        saved=read_audit(config,store,identifier,audit_id)
        if not saved['artifact_verified'] or saved['input_manifest'] != manifest:
            raise StorageError('Replay audit/input mismatch.')
    return store,manifest,tables,coverage,selection,parts,snapshots,saved


def rebuild(identifier, coverage, selection, parts):
    plan=selection['sources'][0]['captured_plan']
    calendar_hash=digest(canonical(plan['calendar']))
    tables=transform.identities(parts)
    tables['sessions']=sessions_from_calendar(plan['calendar'],plan['dates']['start'],plan['dates']['end'],calendar_hash)
    tables['vendor_bars'],outcomes=transform.normalize_bars(parts,tables['sessions'])
    tables['session_prices']=transform.session_prices(identifier,tables['sessions'],tables['vendor_bars'],outcomes)
    tables['actions'],tables['action_coverage'],action_report=normalize_actions(identifier,parts,tables['sessions'],plan['dates'])
    tables['daily_prices']=daily.daily_prices(identifier,tables['sessions'],tables['vendor_bars'])
    tables['returns']=daily.returns(identifier,tables['sessions'],tables['daily_prices'],action_report['transitions'],tables['instruments'])
    tables['aligned_pair']=daily.aligned_pair(identifier,tables['sessions'],tables['daily_prices'],tables['returns'])
    rebuilt=deepcopy(coverage)
    rebuilt['partitions']=outcomes;rebuilt['action_normalization']=action_report
    rebuilt['daily_returns']['counts']=daily.counts(tables['daily_prices'],tables['returns'],tables['aligned_pair'])
    # Round-trip the explicit Arrow decimal/time contracts before logical comparison.
    content={name+'.parquet':parquet_bytes(name,values) for name,values in tables.items()}
    tables={name:parquet_rows(name,content[name+'.parquet']) for name in tables}
    return tables,rebuilt,content


def publish(directory, descriptor, result, content=None):
    """Filesystem manifest is the completion record; never amend a parent artifact."""
    identifier=digest(canonical(descriptor));target=safe_path(directory/identifier)
    blobs=dict(content or {}, **{'result.json':canonical(result)})
    manifest=_seal({'version':1,'kind':'offline_replay_evidence','id':identifier,
                    'build_inputs':descriptor,'file_hashes':{k:digest(v) for k,v in blobs.items()}})
    schema=json.loads(files('drift_data').joinpath('contracts/replay_evidence.schema.json').read_text())
    if not Draft202012Validator(schema).is_valid(manifest):raise StorageError('Replay evidence schema failure.')
    directory.mkdir(parents=True,exist_ok=True,mode=0o700)
    if target.exists():
        tree(target)
        if {p.name for p in target.iterdir()} != set(blobs)|{'manifest.json'} or (target/'manifest.json').read_bytes()!=canonical(manifest) or any((target/n).read_bytes()!=v for n,v in blobs.items()):
            raise StorageError('Replay evidence exists with different content.')
    else:
        stage=directory/('.staging-'+uuid.uuid4().hex);stage.mkdir(mode=0o700)
        for name,value in blobs.items():_write(stage/name,value)
        _write(stage/'manifest.json',canonical(manifest));_sync_dir(stage)
        # Callers serialize publication with the store lock.
        os.rename(stage,target);_sync_dir(directory)
    return identifier,str(target/'result.json')


def reproduce(config, identifier, audit_id=None):
    store,manifest,original,coverage,selection,parts,snapshots,saved=load(config,identifier,audit_id)
    rebuilt,rebuilt_coverage,content=rebuild(identifier,coverage,selection,parts)
    jump=saved['rule_contract']['jump_threshold'] if saved else '0.25'
    baseline=evaluate(identifier,original,coverage,selection,jump)
    quality=evaluate(identifier,rebuilt,rebuilt_coverage,selection,jump)
    comparisons={name:{'logical_equal':logical.table_hash(original[name])==logical.table_hash(rebuilt[name]),
        'physical_equal':manifest['file_hashes'][name+'.parquet']==digest(content[name+'.parquet']),
        'expected_logical_hash':logical.table_hash(original[name]),'rebuilt_logical_hash':logical.table_hash(rebuilt[name]),
        'rows':len(rebuilt[name])} for name in original}
    quality_equal=logical.quality(baseline)==logical.quality(quality)
    if saved:
        quality_equal=quality_equal and logical.quality({k:saved[k] for k in baseline})==logical.quality(quality)
    coverage_equal=logical.coverage(coverage)==logical.coverage(rebuilt_coverage)
    matched=all(v['logical_equal'] for v in comparisons.values()) and quality_equal and coverage_equal
    current=environment()
    descriptor={'version':logical.VERSION,'operation':'reproduce','dataset_id':identifier,
        'input_manifest_hash':manifest['manifest_hash'],'audit_id':audit_id,
        'audit_manifest_hash':store._read(config.reports_root/identifier/audit_id/'manifest.json')['manifest_hash'] if saved else None,
        'environment':current,'jump_threshold':jump}
    result={'version':1,'operation':'reproduce','dataset_id':identifier,'selected_audit_id':audit_id,
        'matched':matched,'tables':comparisons,'quality_equal':quality_equal,'coverage_equal':coverage_equal,
        'saved_audit_compared':saved is not None,'logical_quality_hash':digest(canonical(logical.quality(quality))),
        'original_build_inputs':manifest['build_inputs'],'active_environment':current,
        'source_matches_original':current['source_tree_hash']==manifest['build_inputs']['source_tree_hash'],
        'source_snapshot_hashes':dict(sorted(snapshots.items())), 'dataset_ready':False,'network_requests':0}
    content.update({'rebuilt_quality.json':canonical(quality),'rebuilt_coverage.json':canonical(logical.coverage(rebuilt_coverage))})
    with store._lock('reproduction',digest(canonical(descriptor))):
        rid,path=publish(config.reports_root/identifier/'reproductions',descriptor,result,content)
    return {**result,'reproduction_id':rid,'result_path':path}, 0 if matched else 6


def diff(config, old, new):
    left=load(config,old);right=load(config,new)
    store=left[0];current=environment()
    descriptor={'version':logical.VERSION,'operation':'diff','old':old,'new':new,
                'old_manifest_hash':left[1]['manifest_hash'],'new_manifest_hash':right[1]['manifest_hash'],'environment':current}
    tables={name:logical.changes(name,left[2][name],right[2][name]) for name in left[2]}
    before=evaluate(old,left[2],left[3],left[4],'0.25');after=evaluate(new,right[2],right[3],right[4],'0.25')
    result={'version':1,'operation':'diff','old':old,'new':new,'tables':tables,
        'coverage':{'changed':logical.coverage(left[3])!=logical.coverage(right[3]),
                    'before':logical.coverage(left[3]),'after':logical.coverage(right[3])},
        'quality':{'changed':logical.quality(before)!=logical.quality(after),
                   'before':logical.quality(before),'after':logical.quality(after)},
        'physical_changes':{n:left[1]['file_hashes'][n]!=right[1]['file_hashes'][n] for n in left[1]['file_hashes']},
        'network_requests':0}
    with store._lock('revision-diff',digest(canonical(descriptor))):
        rid,path=publish(config.reports_root/'revisions',descriptor,result)
    return {'diff_id':rid,'result_path':path,'old':old,'new':new,
        'changed_records':{n:len(v['records']) for n,v in tables.items()},
        'provenance_only_records':{n:len(v['provenance_only']) for n,v in tables.items()},
        'coverage_changed':result['coverage']['changed'],'quality_changed':result['quality']['changed'],'network_requests':0}
