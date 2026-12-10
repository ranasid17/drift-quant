"""Atomic JSON/CSV audit sidecars; parent artifacts are never rewritten."""
import csv
import io
import json
import os
import uuid
from importlib.resources import files
from jsonschema import Draft202012Validator
from drift_data.schemas import FORMATS,validate_row
from drift_data.storage.store import canonical,digest,StorageError,_hash,_seal,_write,_sync_dir,_verify_manifest
from .rules import CAPABILITIES,VERSION,logical_findings,_verdict,finding

FILES=('quality.json','issues.csv','coverage.csv')
ISSUE_FIELDS=('audit_id','issue_id','rule','rule_version','severity','instrument_id','interval_start','interval_end','entity_key','expected','actual','affected_capabilities','resolution_state','source_refs')
COVERAGE_FIELDS=('instrument_id','method','expected_prices','expected_returns','observed_daily','daily_opens','daily_closes','regular_opens','regular_closes','valid_returns','action_supported_returns','payment_supported_transitions','initial_seed_exclusions','index_segments','longest_index_segment','return_reasons','actions','cash_distributions','share_changes','blocked_actions')


def _schema(name):
    return json.loads(files('drift_data').joinpath('contracts/'+name+'.schema.json').read_text())


def _cell(value):
    if value is None:return ''
    text=canonical(value).decode() if isinstance(value,(list,dict,bool)) else str(value)
    # Spreadsheet-safe convenience CSV; canonical JSON remains authoritative.
    return "'"+text if text.startswith(('=','+','-','@','\t','\r')) else text


def _csv(fields,rows):
    stream=io.StringIO(newline='');writer=csv.DictWriter(stream,fieldnames=fields,lineterminator='\n')
    writer.writeheader()
    for row in rows:writer.writerow({name:_cell(row.get(name)) for name in fields})
    return stream.getvalue().encode()


def outputs(report):
    coverage=[dict(values,instrument_id=symbol,method=report['price_method']) for symbol,values in sorted(report['counts'].items())]
    return {'quality.json':canonical(report),'issues.csv':_csv(ISSUE_FIELDS,report['issues']),
            'coverage.csv':_csv(COVERAGE_FIELDS,coverage)}


def validate(report):
    if not Draft202012Validator(_schema('quality_report'),format_checker=FORMATS).is_valid(report):
        raise StorageError('Invalid quality report schema.')
    from drift_data.normalization.daily import DAILY_PRICE_CONTRACT,RETURN_CONTRACT
    from .rules import threshold
    if report['price_contract']!=DAILY_PRICE_CONTRACT or report['return_contract']!=RETURN_CONTRACT or report['rule_contract']['jump_threshold']!=report['build_inputs']['jump_threshold'] or threshold(report['rule_contract']['jump_threshold'])!=report['rule_contract']['jump_threshold']:
        raise StorageError('Audit method contract mismatch.')
    identifier=report['dataset_id'];issues=report['issues']
    if not report['artifact_verified'] and any(v['ready'] for v in report['capabilities']['aggregate'].values()):
        raise StorageError('Failed audit claims readiness.')
    if report['rule_contract']['version']!=VERSION or len({r['issue_id'] for r in issues})!=len(issues):
        raise StorageError('Invalid issue inventory.')
    if report['artifact_verified']:
        from drift_data.normalization.artifacts import D7_MANIFEST_VALIDATOR
        parent=_verify_manifest(report['input_manifest'])
        if not D7_MANIFEST_VALIDATOR.is_valid(parent) or parent['dataset_id']!=identifier or parent['manifest_hash']!=report['build_inputs']['dataset_manifest_hash']:
            raise StorageError('Invalid audited input manifest.')
        n=parent['row_counts']['sessions'];expected_returns=max(0,n-1)
        if set(report['counts'])!={'XOM','XLE','pair'}:
            raise StorageError('Verified audit lacks counts.')
        for symbol in ('XOM','XLE','pair'):
            count=report['counts'][symbol]
            if count['expected_prices']!=n or count['expected_returns']!=expected_returns or not 0<=count['valid_returns']<=expected_returns or not 0<=count['daily_closes']<=n or not 0<=count['daily_opens']<=n:
                raise StorageError('Audit denominators or counts mismatch.')
        for symbol in ('XOM','XLE'):
            count=report['counts'][symbol]
            if count['initial_seed_exclusions']!=1 or count['cash_distributions']+count['share_changes']!=count['actions'] or count['blocked_actions']>count['actions']:
                raise StorageError('Audit action/seed counts mismatch.')
        if sum(report['counts'][s]['actions'] for s in ('XOM','XLE'))!=parent['row_counts']['actions']:
            raise StorageError('Audit action inventory mismatch.')
        complete=bool(expected_returns) and all(report['counts'][s]['daily_closes']==n and report['counts'][s]['valid_returns']==expected_returns for s in ('XOM','XLE'))
        if report['daily_measurements_complete']!=complete:
            raise StorageError('Audit numerical completeness mismatch.')
    elif report['input_manifest'] is not None or report['counts'] or report['daily_measurements_complete']:
        raise StorageError('Failed audit claims verified content.')
    for row in issues:
        expected=finding(row['rule'],row['instrument_id'],row['interval_start'],row['interval_end'],row['entity_key'],
            row['expected'],row['actual'],row['affected_capabilities'],row['source_refs'],row['severity'])
        if expected['issue_id']!=row['issue_id']:raise StorageError('Issue content identity mismatch.')
        validate_row('quality_issues',row)
        if row['audit_id']!=report['audit_id'] or row['affected_capabilities']!=sorted(set(row['affected_capabilities'])):
            raise StorageError('Invalid audit issue binding.')
    if report['logical_findings_hash']!=logical_findings(issues,identifier):
        raise StorageError('Audit logical findings mismatch.')
    if report['audit_id']!=digest(canonical(report['build_inputs'])) or report['build_inputs']['dataset_id']!=identifier:
        raise StorageError('Audit identity mismatch.')
    for symbol in ('XOM','XLE',None):
        verdicts=report['capabilities']['aggregate'] if symbol is None else report['capabilities']['instruments'][symbol]
        for cap in CAPABILITIES:
            count=report['counts'].get(symbol or 'pair',{})
            usable=count.get({'raw_prices_ready':'daily_closes','regular_session_prices_ready':'regular_closes',
                'total_returns_ready':'valid_returns','aligned_pair_ready':'valid_returns','payment_metadata_ready':'payment_supported_transitions'}[cap],0)
            if symbol is None:
                key={'raw_prices_ready':'daily_closes','regular_session_prices_ready':'regular_closes','total_returns_ready':'valid_returns',
                    'aligned_pair_ready':'valid_returns','payment_metadata_ready':'payment_supported_transitions'}[cap]
                usable=min(report['counts'].get(s,{}).get(key,0) for s in ('XOM','XLE'))
            if verdicts[cap]!=_verdict(issues,cap,symbol,usable):
                raise StorageError('Audit capability verdict mismatch.')


def _read(config,store,dataset_id,audit_id,catalog):
    _hash(dataset_id);_hash(audit_id)
    directory=config.reports_root/dataset_id/audit_id
    if directory.is_symlink() or any((directory/name).is_symlink() for name in (*FILES,'manifest.json')):
        raise StorageError('Quality audit symlink rejected.')
    manifest=store._read(directory/'manifest.json')
    if not Draft202012Validator(_schema('quality_audit_manifest')).is_valid(manifest):
        raise StorageError('Invalid quality audit manifest.')
    if manifest['dataset_id']!=dataset_id or manifest['audit_id']!=audit_id or set(p.name for p in directory.iterdir())!=set(FILES)|{'manifest.json'}:
        raise StorageError('Quality audit inventory mismatch.')
    content={name:(directory/name).read_bytes() for name in FILES}
    if {name:digest(value) for name,value in content.items()}!=manifest['file_hashes']:
        raise StorageError('Quality audit file integrity failure.')
    report=json.loads(content['quality.json']);validate(report)
    if report['audit_id']!=audit_id or report['dataset_id']!=dataset_id or outputs(report)!=content:
        raise StorageError('Quality audit report/CSV mismatch.')
    if catalog:
        with store._db() as db:
            row=db.execute('SELECT manifest_hash FROM quality_audits WHERE dataset_id=? AND audit_id=?',(dataset_id,audit_id)).fetchone()
        if not row or row[0]!=manifest['manifest_hash']:raise StorageError('Quality audit is not cataloged.')
    return report


def read(config,store,dataset_id,audit_id):
    return _read(config,store,dataset_id,audit_id,True)


def publish(config,store,report):
    validate(report);dataset_id=report['dataset_id'];audit_id=report['audit_id']
    _hash(dataset_id);_hash(audit_id)
    with store._lock('quality-audit',audit_id):
        with store._db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS quality_audits (dataset_id TEXT NOT NULL, audit_id TEXT NOT NULL, manifest_hash TEXT NOT NULL, PRIMARY KEY(dataset_id,audit_id))')
        parent=config.reports_root/dataset_id;parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        if parent.is_symlink():raise StorageError('Audit output directory symlink rejected.')
        destination=parent/audit_id
        content=outputs(report)
        manifest=_seal({'schema_version':1,'kind':'quality_audit','dataset_id':dataset_id,'audit_id':audit_id,
                        'file_hashes':{name:digest(value) for name,value in content.items()}})
        if destination.exists():
            if read(config,store,dataset_id,audit_id)!=report:raise StorageError('Audit already exists with different content.')
            return
        stage=parent/('.staging-'+uuid.uuid4().hex);stage.mkdir(mode=0o700)
        for name,value in content.items():_write(stage/name,value)
        _write(stage/'manifest.json',canonical(manifest))
        # Verify staged content without moving the parent or changing its manifest.
        if any((stage/name).read_bytes()!=value for name,value in content.items()):raise StorageError('Audit stage integrity failure.')
        _sync_dir(stage);os.rename(stage,destination);_sync_dir(parent)
        with store._db() as db:
            db.execute('INSERT INTO quality_audits VALUES (?,?,?)',(dataset_id,audit_id,manifest['manifest_hash']))
        read(config,store,dataset_id,audit_id)
