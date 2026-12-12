"""Evidence-backed pilot resolutions; original market/audit artifacts stay immutable."""
from copy import deepcopy
from importlib.resources import files
import json
import os
from pathlib import Path
import uuid
from html import escape
from jsonschema import Draft202012Validator
from drift_data.storage.store import Store,StorageError,canonical,digest,_seal,_write,_sync_dir
from drift_data.reproduction.run import load,reproduce,safe_path,tree,environment
from drift_data.provider.sanitize import decode
from drift_data.provider.probe_evidence import identity_details

VERSION='pilot-acceptance-v1'
REQUIRED=('raw_prices_ready','total_returns_ready','aligned_pair_ready')


def require(condition):
    if not condition:raise StorageError('Pilot acceptance evidence mismatch.')


def policy():
    return json.loads(files('drift_data').joinpath('contracts/pilot_acceptance_policy.json').read_text())


def documents(root,approved):
    root=safe_path(root);tree(root)
    records=json.loads((root/'sources.json').read_bytes())
    require(sorted(records,key=lambda r:r['id'])==sorted(approved,key=lambda r:r['id']))
    require({p.name for p in root.iterdir()}=={'sources.json',*(r['file'] for r in approved)})
    for r in approved:
        require(Path(r['file']).name==r['file'] and r['file'].endswith('.html'))
        require(digest((root/r['file']).read_bytes())==r['sha256'])
    return records


def references(config,receipts,approved):
    from drift_data.storage.store import _verify_manifest
    store=Store(config.data_root);observed={};snapshots={}
    for path in receipts:
        record=_verify_manifest(json.loads(safe_path(path).read_bytes()))
        require(record['purpose']=='identity-resolution-v1' and record['version']==1)
        for r in record['results']:
            require(r['status']=='complete' and r['host']=='api.polygon.io')
            key=(r['symbol'],r['date']);require(key not in observed)
            descriptor={k:r[k] for k in ('version','symbol','date','host')}
            require(descriptor['version']=='historical-reference-resolution-v1')
            require(digest(canonical(descriptor))==r['config_hash'])
            bodies=store.read_snapshot(r['snapshot_id'])
            m=store._read(store.root/'raw'/r['snapshot_id']/'manifest.json')
            require(m['manifest_hash']==r['snapshot_hash'] and m['config_hash']==r['config_hash'])
            require(set(bodies)=={'identity'} and len(bodies['identity'])==1)
            part=store._read(store.root/'raw'/r['snapshot_id']/m['partitions']['identity']['directory']/'manifest.json')
            page=part['pages'][0]
            require(page['host']==r['host'] and page['endpoint_path']=='/v3/reference/tickers/'+r['symbol'])
            require(dict(page['parameters'])=={'date':r['date']} and page['response_contract']=='ticker-reference-v3')
            raw=decode(bodies['identity'][0])['results']
            require(identity_details(r['symbol'],raw)['verified'])
            values={k:raw.get(k) for k in r['fields']}
            require(values==r['fields'])
            observed[key]={'symbol':r['symbol'],'date':r['date'],'fields':values,
                'source_ref':{'snapshot_id':r['snapshot_id'],'partition_id':'identity','page_index':1,
                              'json_pointer':'/results','content_hash':page['storage_hash']}}
            snapshots[r['snapshot_id']]=r['snapshot_hash']
    expected={(r['symbol'],r['date']):r['fields_hash'] for r in approved}
    require(set(observed)==set(expected))
    require(all(digest(canonical(observed[k]['fields']))==v for k,v in expected.items()))
    return [observed[k] for k in sorted(observed)],dict(sorted(snapshots.items()))


def journal(coverage,selection):
    """Only the known timestamp-validator failure may be superseded by this policy."""
    outcomes={(r['acquisition_id'],r['partition_id']):r for r in coverage['partitions']}
    resolved=[]
    for source in selection['sources']:
        require(source['captured_state']['status'] in {'complete','incomplete'})
        incomplete=[r for r in source['partitions'] if r['status']!='complete']
        if source['captured_state']['status']=='incomplete':
            require(source['acquisition_id']==selection['primary_acquisition'] and bool(incomplete))
        else:require(not incomplete)
        for record in source['partitions']:
            if record['status']=='complete':continue
            task=record['task']
            require(source['acquisition_id']==selection['primary_acquisition'])
            require(record['status']=='quarantined' and task['endpoint']=='day' and record['failure'] is None)
            require(set(record['original_diagnostic']['errors'])=={'unexpected_daily_session','unexpected_daily_timestamp'})
            require(task['start']<='2026-12-07'<=task['end'])
            outcome=outcomes[source['acquisition_id'],task['id']]
            require(outcome['status']=='included' and not outcome['reasons'])
            require(outcome['included_rows']==len(task['sessions']) and not outcome['exact_duplicates'])
            resolved.append({'acquisition_id':source['acquisition_id'],'partition_id':task['id'],
                'symbol':task['symbol'],'snapshot_id':record['snapshot_id'],
                'original_status':record['status'],'original_diagnostic':record['original_diagnostic'],
                'new_status':'revalidated','timestamp_contract':'aggregates-day-et-overnight-20261207-v1'})
    if resolved:
        require(len(resolved)==2 and {r['symbol'] for r in resolved}=={'XOM','XLE'})
    return resolved


def verdicts(base,resolved):
    result=deepcopy(base['capabilities'])
    for group in [result['aggregate'],*result['instruments'].values()]:
        for v in group.values():
            v['blocker_ids']=[i for i in v['blocker_ids'] if i not in resolved]
            v['ready']=not v['blocker_ids']
            if v['ready']:v['status']='ready'
    return result


def render(result):
    # No scripts, URLs, credentials, arbitrary HTML or external resources.
    values={k:result[k] for k in ('dataset_id','base_audit_id','review_status','daily_candidate_ready',
        'real_data_accepted','resolved_findings','remaining_findings','effective_capabilities','limitations')}
    return ('<!doctype html><html lang="en"><meta charset="utf-8"><title>Drift pilot acceptance review</title>'
        '<h1>Evidence-backed daily acceptance candidate</h1><p>Owner review required. Original audit remains unchanged. '
        'Daily acceptance does not imply minute coverage, official auction prices or point-in-time availability.</p><pre>'
        +escape(json.dumps(values,sort_keys=True,indent=2))+'</pre></html>').encode()


def publish(config,store,descriptor,result,proofs):
    identifier=digest(canonical(descriptor))
    target=safe_path(config.reports_root/result['dataset_id']/'acceptances'/identifier)
    blobs={'acceptance.json':canonical(result),'proofs.json':canonical(proofs),'index.html':render(result)}
    manifest=_seal({'version':1,'kind':'pilot_acceptance_candidate','acceptance_id':identifier,
        'build_inputs':descriptor,'file_hashes':{k:digest(v) for k,v in blobs.items()}})
    schema=json.loads(files('drift_data').joinpath('contracts/pilot_acceptance_manifest.schema.json').read_text())
    require(Draft202012Validator(schema).is_valid(manifest))
    with store._lock('pilot_acceptance',identifier):
        if target.exists():
            tree(target);require({p.name for p in target.iterdir()}==set(blobs)|{'manifest.json'})
            require((target/'manifest.json').read_bytes()==canonical(manifest))
            require(all((target/n).read_bytes()==v for n,v in blobs.items()))
        else:
            target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            stage=target.parent/('.staging-'+uuid.uuid4().hex);stage.mkdir(mode=0o700)
            for n,v in blobs.items():_write(stage/n,v)
            _write(stage/'manifest.json',canonical(manifest));_sync_dir(stage)
            os.rename(stage,target);_sync_dir(target.parent)
    return identifier,str(target)


def resolve(config,dataset,audit_id,receipt_paths,document_root):
    approved=policy()
    store,manifest,tables,coverage,selection,parts,snapshots,saved=load(config,dataset,audit_id)
    require((coverage['requested_start'],coverage['requested_end'])==(approved['start'],approved['end']))
    require(saved['artifact_verified'] and saved['daily_measurements_complete'])
    repeated,code=reproduce(config,dataset,audit_id);require(code==0 and repeated['matched'])
    primary=documents(document_root,approved['documents'])
    refs,new_snapshots=references(config,receipt_paths,approved['references'])
    disposition=journal(coverage,selection)
    bridge=approved['bridge']
    require(bridge['shares_after_per_before']=='1' and bridge['cash_per_before_share']=='0')
    for symbol in ('XOM','XLE'):
        last=next(r for r in refs if r['symbol']==symbol and r['date']==approved['end'])['fields']
        row=next(r for r in tables['instruments'] if r['instrument_id']==symbol)
        require(all(row['provider_identifiers'][k]==last[k] for k in ('cik','composite_figi','share_class_figi')))
    # The documented exchange has factor 1 and no cash; do not silently insert a split.
    transitions=[r for r in tables['returns'] if r['instrument_id']=='XOM' and r['session_date']==bridge['successor_trading_date']]
    require(len(transitions)==1 and transitions[0]['valid'] and not transitions[0]['action_keys'])
    resolved=[]
    for issue in saved['issues']:
        if issue['rule']=='incomplete_acquisition':
            require(bool(disposition));proof='legacy_timestamp_disposition'
        elif issue['rule']=='historical_identity_unverified':proof='documented_pilot_continuity'
        else:continue
        resolved.append({'issue_id':issue['issue_id'],'rule':issue['rule'],'instrument_id':issue['instrument_id'],
                         'resolution':proof})
    require({r['instrument_id'] for r in resolved if r['rule']=='historical_identity_unverified'}=={'XOM','XLE'})
    ids={r['issue_id'] for r in resolved};caps=verdicts(saved,ids)
    remaining=[r for r in saved['issues'] if r['issue_id'] not in ids]
    result={'version':1,'dataset_id':dataset,'base_audit_id':audit_id,'review_status':'candidate_requires_owner_review',
        'base_dataset_ready':saved['dataset_ready'],'daily_candidate_ready':all(caps['aggregate'][c]['ready'] for c in REQUIRED),
        'real_data_accepted':False,'required_capabilities':list(REQUIRED),'effective_capabilities':caps,
        'counts':saved['counts'],'envelopes':saved['envelopes'],'resolved_findings':resolved,'remaining_findings':remaining,
        'historical_identity_assurance':'reviewed_documentary_pilot_continuity','limitations':approved['limitations'],
        'original_artifacts_rewritten':False,'network_requests':0}
    proofs={'policy':approved,'primary_documents':primary,'reference_observations':refs,
        'legacy_timestamp_disposition':disposition,'documented_share_bridge':bridge,
        'normalization_manifest_hash':manifest['manifest_hash'],'base_audit_manifest_hash':store._read(config.reports_root/dataset/audit_id/'manifest.json')['manifest_hash']}
    descriptor={'version':VERSION,'dataset_id':dataset,'base_audit_id':audit_id,
        'normalization_manifest_hash':proofs['normalization_manifest_hash'],
        'base_audit_manifest_hash':proofs['base_audit_manifest_hash'],'policy_hash':digest(canonical(approved)),
        'source_tree_hash':environment()['source_tree_hash'],'original_snapshot_hashes':snapshots,
        'reference_snapshot_hashes':new_snapshots,'primary_document_hashes':{r['id']:r['sha256'] for r in primary}}
    identifier,path=publish(config,store,descriptor,result,proofs)
    return {'acceptance_id':identifier,'path':path,**result},0 if result['daily_candidate_ready'] else 5
