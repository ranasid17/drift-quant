"""Versioned exact logical comparisons, separate from provenance and file encoding."""
from collections import Counter
import json
from drift_data.schemas import registry
from drift_data.storage.store import canonical, digest

VERSION = 'd10-replay-v1'
# These fields describe a build/location/observation clock rather than economics.
LOCATION_FIELDS = frozenset({'dataset_id', 'audit_id', 'snapshot_id', 'partition_id',
    'acquisition_id', 'retrieved_at', 'retrieval_interval', 'page_chain_hash'})


def portable(value, *, lineage=True):
    if isinstance(value, dict):
        result = {k:portable(v, lineage=lineage) for k,v in value.items()
                  if k not in LOCATION_FIELDS and (lineage or k != 'source_refs')}
        if 'source_refs' in result:
            result['source_refs'] = sorted({canonical(r):r for r in result['source_refs']}.values(),key=canonical)
        return result
    if isinstance(value, list):
        return [portable(v, lineage=lineage) for v in value]
    return value


def rows(values, *, lineage=True):
    projected = [portable(r, lineage=lineage) for r in values]
    # Provenance lists are sets; table ordering is fixed independently of location IDs.
    for row in projected:
        if 'source_refs' in row:
            row['source_refs'] = sorted({canonical(r):r for r in row['source_refs']}.values(), key=canonical)
    return sorted(projected, key=canonical)


def table_hash(values):
    return digest(canonical(rows(values)))


def quality(result):
    value = portable(result)
    # IDs of findings encode provenance; compare their content and gate meaning.
    value['issues'] = sorted([{k:v for k,v in i.items() if k != 'issue_id'}
                              for i in value['issues']], key=canonical)
    for group in [value['capabilities']['aggregate'], *value['capabilities']['instruments'].values()]:
        for verdict in group.values():
            verdict.pop('blocker_ids', None)
    return value


def coverage(value):
    return {'requested_start':value['requested_start'], 'requested_end':value['requested_end'],
            'partitions':sorted([portable(p) for p in value['partitions']], key=canonical),
            'actions':portable(value['action_normalization']),
            'daily_counts':value['daily_returns']['counts'],
            'historical_identity_continuity':value['daily_returns']['historical_identity_continuity']}


def keyed(table, values):
    keys = [k for k in registry()['tables'][table]['primary_key'] if k not in LOCATION_FIELDS]
    result = {}
    event_ids = Counter((r['instrument_id'],r['event_type'],r['provider_event_id']) for r in values) if table == 'actions' else {}
    for row in values:
        if table == 'actions' and row['provider_event_id'] and event_ids[row['instrument_id'],row['event_type'],row['provider_event_id']] == 1:
            key = [row['instrument_id'], row['event_type'], row['provider_event_id']]
        else:
            key = [row[k] for k in keys]
        encoded = canonical(key).decode()
        if encoded in result:
            from drift_data.storage.store import StorageError
            previous = result[encoded]
            if portable(previous,lineage=False) != portable(row,lineage=False):
                raise StorageError('Ambiguous logical comparison key.')
            row = dict(previous,source_refs=previous.get('source_refs',[])+row.get('source_refs',[]))
        result[encoded] = row
    return result


def changes(table, old, new):
    before, after = keyed(table,old), keyed(table,new)
    changed=[];provenance=[]
    for key in sorted(before.keys() | after.keys()):
        left,right = before.get(key),after.get(key)
        if portable(left,lineage=False) != portable(right,lineage=False):
            changed.append({'key':json.loads(key),
                'change':'added' if left is None else 'removed' if right is None else 'modified',
                'before':portable(left,lineage=False),'after':portable(right,lineage=False)})
        elif portable(left) != portable(right):
            provenance.append({'key':json.loads(key),
                               'before':portable(left),'after':portable(right)})
    return {'records':changed,'provenance_only':provenance}
