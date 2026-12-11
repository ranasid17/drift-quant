"""Explicit, local directory export; no archives, arbitrary extraction or code execution."""
import json
import os
from pathlib import Path, PurePosixPath
import re
import uuid
from functools import cache
from importlib.metadata import version, PackageNotFoundError
from importlib.resources import files
from jsonschema import Draft202012Validator
from drift_data.config import Config
from drift_data.storage.store import Store,StorageError,canonical,digest,_seal,_verify_manifest,_write,_sync_dir
from .run import load,reproduce,safe_path,tree,source_files,environment
from .logical import VERSION

CONFIG = b'schema_version=1\n[data]\nsymbols=["XOM","XLE"]\ncurrency="USD"\n[storage]\ndata_root="data"\nreports_root="reports"\n'
PROJECT_FILES = ('requirements.lock','pyproject.toml','README.md','LICENSE')


@cache
def source_names():
    return frozenset(source_files())


def allowed(name):
    path=PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or str(path)!=name or '\\' in name:
        return False
    return bool(re.fullmatch(r'data/raw/[0-9a-f]{32}/(?:acquisition\.json|manifest\.json|fetch--[0-9a-f]{32}/(?:manifest\.json|page-[0-9]{6}\.json\.gz))',name)
        or re.fullmatch(r'data/normalizations/[0-9a-f]{64}/(?:manifest\.json|coverage\.json|selection\.json|[a-z_]+\.parquet)',name)
        or re.fullmatch(r'reports/[0-9a-f]{64}/[0-9a-f]{64}/(?:manifest\.json|quality\.json|issues\.csv|coverage\.csv)',name)
        or name in {'config.toml',*('source/'+n for n in PROJECT_FILES)}
        or (name.startswith('source/src/drift_data/') and name.removeprefix('source/src/drift_data/') in source_names()))


def verify(root):
    root=safe_path(root);tree(root)
    value=_verify_manifest(json.loads((root/'manifest.json').read_bytes()))
    schema=json.loads(files('drift_data').joinpath('contracts/replay_bundle.schema.json').read_text())
    if not Draft202012Validator(schema).is_valid(value):raise StorageError('Replay bundle schema failure.')
    inputs=value['build_inputs']
    if value['bundle_id']!=digest(canonical(inputs)):raise StorageError('Replay bundle identity mismatch.')
    expected=inputs['file_hashes']
    if set(str(p.relative_to(root)) for p in root.rglob('*') if p.is_file())!=set(expected)|{'manifest.json'}:
        raise StorageError('Replay bundle inventory mismatch.')
    for name,hash_value in expected.items():
        if not allowed(name) or digest((root/name).read_bytes())!=hash_value:
            raise StorageError('Replay bundle integrity failure.')
    if (root/'config.toml').read_bytes()!=CONFIG:raise StorageError('Replay config mismatch.')
    # The bundle is data, never a source of automatically executed code.
    active=source_files()
    exported={n.removeprefix('source/src/drift_data/'):expected[n] for n in expected if n.startswith('source/src/drift_data/')}
    if exported!={n:digest(v) for n,v in active.items()} or inputs['source_tree_hash']!=environment()['source_tree_hash']:
        raise StorageError('Install the matching replay source before replaying.')
    if inputs['lock_hash']!=expected.get('source/requirements.lock'):
        raise StorageError('Replay lock binding mismatch.')
    return value


def export_bundle(config,identifier,output,*,audit_id=None,source_root='.'):
    store,manifest,tables,coverage,selection,parts,snapshots,saved=load(config,identifier,audit_id)
    output=safe_path(output);project=safe_path(source_root)
    if output.exists():raise StorageError('Export destination already exists.')
    data_root=safe_path(config.data_root);reports_root=safe_path(config.reports_root)
    if data_root in output.parents or reports_root in output.parents:
        # Keep bundles separate from immutable source artifact/report inventories.
        if output.parent != reports_root/'exports':
            raise StorageError('Export destination overlaps source store.')
    content={'config.toml':CONFIG}
    normal=store.root/'normalizations'/identifier
    for p in normal.iterdir():content['data/normalizations/'+identifier+'/'+p.name]=p.read_bytes()
    for snapshot in sorted(snapshots):
        root=store.root/'raw'/snapshot;raw_manifest=store._read(root/'manifest.json')
        for name in ('manifest.json','acquisition.json'):
            content['data/raw/'+snapshot+'/'+name]=(root/name).read_bytes()
        for partition in raw_manifest['partitions'].values():
            directory=root/partition['directory'];part=store._read(directory/'manifest.json')
            for name in ('manifest.json',*(p['file'] for p in part['pages'])):
                content['data/raw/'+snapshot+'/'+directory.name+'/'+name]=(directory/name).read_bytes()
    if saved:
        root=config.reports_root/identifier/audit_id
        for p in root.iterdir():content['reports/'+identifier+'/'+audit_id+'/'+p.name]=p.read_bytes()
    for name,value in source_files().items():
        path=safe_path(project/'src'/'drift_data'/name)
        if path.read_bytes()!=value:raise StorageError('Export source does not match installed package.')
        content['source/src/drift_data/'+name]=value
    for name in PROJECT_FILES:
        path=safe_path(project/name);content['source/'+name]=path.read_bytes()
    locked = re.findall(r'^([\w.-]+)==([^\s\\]+)',content['source/requirements.lock'].decode(),re.MULTILINE)
    try:
        matches = bool(locked) and all(version(name) == pinned for name,pinned in locked)
    except PackageNotFoundError:
        matches = False
    if not matches:raise StorageError('Export runtime does not match dependency lock.')
    inputs={'version':VERSION,'dataset_id':identifier,'audit_id':audit_id,
            'dataset_manifest_hash':manifest['manifest_hash'],'source_tree_hash':environment()['source_tree_hash'],
            'lock_hash':digest(content['source/requirements.lock']),
            'file_hashes':{n:digest(v) for n,v in sorted(content.items())}}
    envelope=_seal({'version':1,'kind':'local_replay_bundle','bundle_id':digest(canonical(inputs)),'build_inputs':inputs})
    output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    stage=output.parent/('.staging-export-'+uuid.uuid4().hex);stage.mkdir(mode=0o700)
    for name,value in content.items():
        if not allowed(name):raise StorageError('Export file rejected.')
        target=stage/name;target.parent.mkdir(parents=True,exist_ok=True,mode=0o700);_write(target,value)
    _write(stage/'manifest.json',canonical(envelope));verify(stage)
    for folder in sorted((p for p in stage.rglob('*') if p.is_dir()),key=lambda p:len(p.parts),reverse=True):_sync_dir(folder)
    _sync_dir(stage)
    os.rename(stage,output);_sync_dir(output.parent)
    return {'bundle_id':envelope['bundle_id'],'bundle_path':str(output),'files':len(content),'network_requests':0}


def replay(bundle,output):
    root=safe_path(bundle);manifest=verify(root);inputs=manifest['build_inputs']
    output=safe_path(output)
    if output.exists() or root==output or root in output.parents or output in root.parents:
        raise StorageError('Replay destination must be a new separate directory.')
    if any((parent/'manifest.json').is_file() for parent in output.parents):
        raise StorageError('Replay destination overlaps an immutable artifact.')
    output.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    stage=output.parent/('.staging-replay-'+uuid.uuid4().hex);stage.mkdir(mode=0o700)
    for name in inputs['file_hashes']:
        if name.startswith('source/'):continue
        content=(root/name).read_bytes()
        if digest(content)!=inputs['file_hashes'][name]:raise StorageError('Bundle changed during replay.')
        target=stage/name;target.parent.mkdir(parents=True,exist_ok=True,mode=0o700);_write(target,content)
    config=Config(1,('XOM','XLE'),'USD',stage/'data',stage/'reports');store=Store(config.data_root)
    # Reconstruct only selected verified catalog records, never copy the user's DB.
    normal=store._read(store.root/'normalizations'/inputs['dataset_id']/'manifest.json')
    if normal['manifest_hash']!=inputs['dataset_manifest_hash']:raise StorageError('Replay dataset binding mismatch.')
    with store._db() as db:
        db.execute('INSERT INTO objects VALUES (?,?,?)',('normalization',inputs['dataset_id'],normal['manifest_hash']))
        for p in (store.root/'raw').iterdir():
            raw=store._read(p/'manifest.json')
            db.execute('INSERT INTO objects VALUES (?,?,?)',('snapshot',p.name,raw['manifest_hash']))
        if inputs['audit_id']:
            audit=store._read(config.reports_root/inputs['dataset_id']/inputs['audit_id']/'manifest.json')
            db.execute('CREATE TABLE quality_audits (dataset_id TEXT NOT NULL,audit_id TEXT NOT NULL,manifest_hash TEXT NOT NULL,PRIMARY KEY(dataset_id,audit_id))')
            db.execute('INSERT INTO quality_audits VALUES (?,?,?)',(inputs['dataset_id'],inputs['audit_id'],audit['manifest_hash']))
    result,code=reproduce(config,inputs['dataset_id'],inputs['audit_id'])
    if code:raise StorageError('Portable replay did not reproduce logical content.')
    # Never publish a workspace unless its full raw-to-quality replay passed.
    for folder in sorted((p for p in stage.rglob('*') if p.is_dir()),key=lambda p:len(p.parts),reverse=True):_sync_dir(folder)
    _sync_dir(stage);os.rename(stage,output);_sync_dir(output.parent)
    return {'bundle_id':manifest['bundle_id'],'dataset_id':inputs['dataset_id'],'matched':True,
            'reproduction_id':result['reproduction_id'],'workspace':str(output),'network_requests':0}
