"""Render a verified saved audit into a separate immutable local presentation."""
import json
import os
import uuid
from importlib.resources import files
from jsonschema import Draft202012Validator
from drift_data.quality.artifacts import read as read_audit
from drift_data.storage.store import Store,StorageError,canonical,digest,_hash,_seal,_write,_sync_dir
from .evidence import load
from .html import render,VERSION


def schema():return json.loads(files('drift_data').joinpath('contracts/html_report_manifest.schema.json').read_text())


def directory(config,dataset_id,audit_id,render_id):
    for value in (dataset_id,audit_id,render_id):_hash(value)
    root=config.reports_root/dataset_id
    for path in (root,root/'renderings',root/'renderings'/audit_id,root/'renderings'/audit_id/render_id):
        if path.is_symlink():raise StorageError('HTML report directory symlink rejected.')
    return root/'renderings'/audit_id/render_id


def read(config,store,dataset_id,audit_id,render_id):
    target=directory(config,dataset_id,audit_id,render_id)
    if {p.name for p in target.iterdir()}!={'index.html','manifest.json'} or any((target/n).is_symlink() for n in ('index.html','manifest.json')):
        raise StorageError('HTML report inventory mismatch.')
    manifest=store._read(target/'manifest.json')
    if not Draft202012Validator(schema()).is_valid(manifest):raise StorageError('HTML report manifest schema failure.')
    if (manifest['dataset_id'],manifest['audit_id'],manifest['render_id'])!=(dataset_id,audit_id,render_id) or digest(canonical(manifest['build_inputs']))!=render_id:
        raise StorageError('HTML report identity mismatch.')
    if manifest['build_inputs']['dataset_id']!=dataset_id or manifest['build_inputs']['audit_id']!=audit_id:
        raise StorageError('HTML report parent mismatch.')
    if digest((target/'index.html').read_bytes())!=manifest['file_hashes']['index.html']:
        raise StorageError('HTML report file integrity failure.')
    return manifest


def report(config,dataset_id,audit_id):
    _hash(dataset_id);_hash(audit_id);store=Store(config.data_root)
    audit_root=config.reports_root/dataset_id/audit_id
    if (config.reports_root/dataset_id).is_symlink():raise StorageError('Audit parent symlink rejected.')
    saved=read_audit(config,store,dataset_id,audit_id)
    audit_manifest=store._read(audit_root/'manifest.json')
    tables=load(store,saved)
    renderer=files('drift_data').joinpath('reporting')
    fingerprint=digest(canonical({p.name:digest(p.read_bytes()) for p in sorted(renderer.iterdir(),key=lambda p:p.name) if p.name.endswith('.py')}))
    descriptor={'renderer_version':VERSION,'dataset_id':dataset_id,'audit_id':audit_id,
        'audit_manifest_hash':audit_manifest['manifest_hash'],'audit_file_hashes':audit_manifest['file_hashes'],
        'input_manifest_hash':saved['build_inputs']['dataset_manifest_hash'],
        'renderer_hash':fingerprint,'schema_hash':digest(files('drift_data').joinpath('contracts/html_report_manifest.schema.json').read_bytes())}
    render_id=digest(canonical(descriptor));content=render(saved,tables)
    if store._read(audit_root/'manifest.json')!=audit_manifest or any(digest((audit_root/name).read_bytes())!=expected for name,expected in audit_manifest['file_hashes'].items()):
        raise StorageError('Saved audit changed while rendering.')
    manifest=_seal({'schema_version':1,'kind':'html_quality_report','dataset_id':dataset_id,'audit_id':audit_id,
        'render_id':render_id,'build_inputs':descriptor,'file_hashes':{'index.html':digest(content)}})
    target=directory(config,dataset_id,audit_id,render_id)
    with store._lock('html-report',render_id):
        if target.exists():
            if read(config,store,dataset_id,audit_id,render_id)!=manifest:
                raise StorageError('HTML report exists with different content.')
        else:
            target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            stage=target.parent/('.staging-'+uuid.uuid4().hex);stage.mkdir(mode=0o700)
            _write(stage/'index.html',content);_write(stage/'manifest.json',canonical(manifest))
            _sync_dir(stage);os.rename(stage,target);_sync_dir(target.parent)
            read(config,store,dataset_id,audit_id,render_id)
    return {'dataset_id':dataset_id,'audit_id':audit_id,'render_id':render_id,'index_path':str(target/'index.html'),
        'html_sha256':manifest['file_hashes']['index.html'],'audit_artifact_verified':saved['artifact_verified'],
        'audit_dataset_ready':saved['dataset_ready'],'network_requests':0}
