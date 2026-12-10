"""Verify saved D7 data against its captured source selection, not mutable jobs."""
from drift_data.acquisition.fetch import read_pages
from drift_data.provider.sanitize import decode
from drift_data.storage.store import canonical,digest,StorageError,_verify_manifest
from drift_data.normalization.artifacts import read,D7_TABLES
from drift_data.normalization.parquet import parquet_rows
from drift_data.normalization.sessions import sessions_from_calendar
from drift_data.normalization.transform import identities,normalize_bars,session_prices
from drift_data.normalization.actions import normalize_actions


def load(store,identifier,config):
    manifest=read(store,identifier)
    if manifest['kind']!='d7_normalization':
        raise StorageError('D8 requires a D7 artifact.')
    directory=store.root/'normalizations'/identifier
    # Decode JSON numbers normally in metadata; RawNumber is only for market pages.
    import json
    coverage=json.loads((directory/'coverage.json').read_bytes())
    selection=json.loads((directory/'selection.json').read_bytes())
    primary=selection['sources'][0]['captured_plan']
    if primary['symbols']!=list(config.symbols) or primary['currency']!=config.currency:
        raise StorageError('Audit scope mismatch.')
    if (coverage['requested_start'],coverage['requested_end'])!=(primary['dates']['start'],primary['dates']['end']):
        raise StorageError('Audit requested envelope mismatch.')
    tables={name:parquet_rows(name,(directory/(name+'.parquet')).read_bytes()) for name in D7_TABLES}
    parts=[];snapshot_hashes={}
    for index,source in enumerate(selection['sources']):
        plan=_verify_manifest(source['captured_plan']);state=_verify_manifest(source['captured_state'])
        if state['plan_id']!=plan['plan_id'] or source['state_hash']!=state['manifest_hash']:
            raise StorageError('Captured acquisition mismatch.')
        tasks={r['id']:r for r in plan['tasks']}
        if len(tasks)!=len(source['partitions']) or {r['task']['id'] for r in source['partitions']}!=set(tasks):
            raise StorageError('Captured task inventory mismatch.')
        wanted={'identity','day','dividends','splits'} if index==0 else {'identity','minute'}
        for record in source['partitions']:
            task=record['task'];original=state['partitions'][task['id']]
            if task!=tasks[task['id']] or record['status']!=original['status'] or record['snapshot_id']!=original['snapshot_id'] or record['original_diagnostic']!=original['diagnostic'] or record['failure']!=original['failure']:
                raise StorageError('Captured partition mismatch.')
            if task['endpoint'] not in wanted:continue
            entry={**record,'acquisition_id':source['acquisition_id'],'calendar':plan['calendar'],'pages':[]}
            if record['status'] in {'complete','quarantined'}:
                snapshot=record['snapshot_id'];pages=read_pages(store,plan,task,snapshot)
                snapshot_hashes[snapshot]=store._read(store.root/'raw'/snapshot/'manifest.json')['manifest_hash']
                for page in pages:
                    entry['pages'].append({'payload':decode(page.sanitized_body),'ref':{
                        'snapshot_id':snapshot,'partition_id':'fetch','page_index':page.page_index,
                        'json_pointer':'/results','content_hash':page.storage_hash},
                        'provider_status':page.provider_status,'retrieved_at':page.retrieved_at})
            parts.append(entry)
    calendar_hash=digest(canonical(primary['calendar']))
    if calendar_hash!=manifest['build_inputs']['calendar_hash']:
        raise StorageError('Frozen calendar hash mismatch.')
    sessions=sessions_from_calendar(primary['calendar'],primary['dates']['start'],primary['dates']['end'],calendar_hash)
    expected=identities(parts)
    expected['sessions']=sessions
    expected['vendor_bars'],outcomes=normalize_bars(parts,sessions)
    expected['session_prices']=session_prices(identifier,sessions,expected['vendor_bars'],outcomes)
    expected['actions'],expected['action_coverage'],action_report=normalize_actions(identifier,parts,sessions,primary['dates'])
    for name,rows in expected.items():
        if sorted(map(canonical,rows))!=sorted(map(canonical,tables[name])):
            raise StorageError('Source-to-table audit mismatch.')
    if canonical(outcomes)!=canonical(coverage['partitions']) or canonical(action_report)!=canonical(coverage['action_normalization']):
        raise StorageError('Source-to-report audit mismatch.')
    # The D7 reader independently rederives daily prices, returns and pair content.
    return manifest,tables,coverage,selection,parts,snapshot_hashes
