"""Offline D4 source selection; immutable raw evidence is reverified on every build."""
from drift_data.acquisition.fetch import read_state, read_pages
from drift_data.provider.sanitize import decode
from drift_data.storage.store import Store, canonical, digest, StorageError


def load_sources(config, acquisition, minute_acquisitions=(), *, with_actions=False):
    ids = [acquisition] + sorted(set(minute_acquisitions))
    if len(ids) != len(set(ids)):
        raise StorageError('Duplicate selected acquisition.')
    store = Store(config.data_root)
    primary = None
    partitions = []
    selected = []
    hashes = []
    for i, identifier in enumerate(ids):
        plan, state = read_state(config, identifier, store)
        if i == 0:
            if plan['selection'] not in {'daily','all'}:
                raise StorageError('Primary source must select daily history.')
            primary = plan
        elif plan['selection'] not in {'minute','all'}:
            raise StorageError('Supplemental source must select minute history.')
        if plan['price_method']!='regular-session-method-v2':
            raise StorageError('Unsupported regular-session method.')
        if plan['symbols'] != ['XOM','XLE'] or plan['currency'] != 'USD':
            raise StorageError('Source universe mismatch.')
        if i:
            primary_sessions = {s['date']:s for s in primary['calendar']['sessions']}
            for task in plan['tasks']:
                if task['endpoint']=='minute':
                    for session in task['sessions']:
                        if primary_sessions.get(session['date'])!=session:
                            raise StorageError('Supplemental minute calendar or scope mismatch.')
        wanted = {'identity','day'} if i == 0 else {'identity','minute'}
        if i == 0 and with_actions:
            wanted |= {'dividends','splits'}
        records = []
        for task in plan['tasks']:
            part = state['partitions'][task['id']]
            record = {'task':task, 'status':part['status'], 'snapshot_id':part['snapshot_id'],
                      'original_diagnostic':part['diagnostic'], 'failure':part['failure']}
            records.append(record)
            if task['endpoint'] not in wanted:
                continue
            entry = {**record, 'acquisition_id':identifier, 'pages':[], 'calendar':plan['calendar']}
            # Incomplete/denied evidence is represented as unavailable, never as empty success.
            if part['status'] in {'complete','quarantined'}:
                pages = read_pages(store, plan, task, part['snapshot_id'])
                snapshot_manifest = store._read(store.root/'raw'/part['snapshot_id']/'manifest.json')
                hashes.append(snapshot_manifest['manifest_hash'])
                for page in pages:
                    hashes.append(page.storage_hash)
                    entry['pages'].append({'payload':decode(page.sanitized_body),
                        'ref':{'snapshot_id':part['snapshot_id'], 'partition_id':'fetch',
                               'page_index':page.page_index,'json_pointer':'/results',
                               'content_hash':page.storage_hash}, 'provider_status':page.provider_status,
                        'retrieved_at':page.retrieved_at})
            partitions.append(entry)
        selected.append({'acquisition_id':identifier,'plan_id':plan['plan_id'],
                         'state_hash':state['manifest_hash'], 'source_fingerprint':plan['source_fingerprint'],
                         'as_of':plan['as_of'],'retrieval_interval':state['retrieval_interval'],
                         'captured_plan':plan,'captured_state':state,
                         'partitions':records})
    selection = {'primary_acquisition':acquisition,'minute_acquisitions':ids[1:], 'sources':selected}
    hashes.append(digest(canonical(selection)))
    return primary, partitions, selection, sorted(set(hashes))
