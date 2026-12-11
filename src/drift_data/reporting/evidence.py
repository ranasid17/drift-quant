"""Read audited tables by their saved hashes; never rederive market observations."""
from collections import Counter
from drift_data.normalization.parquet import parquet_rows
from drift_data.storage.store import StorageError,canonical,digest


def load(store,audit):
    if not audit['artifact_verified']:return {}
    manifest=audit['input_manifest'];identifier=audit['dataset_id']
    directory=store.root/'normalizations'/identifier
    if directory.is_symlink():raise StorageError('Report input symlink rejected.')
    tables={}
    for name,expected in manifest['file_hashes'].items():
        path=directory/name
        if path.is_symlink():raise StorageError('Report input symlink rejected.')
        content=path.read_bytes()
        if digest(content)!=expected:raise StorageError('Audited input changed.')
        if name.endswith('.parquet'):
            table=name.removesuffix('.parquet');rows=parquet_rows(table,content)
            if len(rows)!=manifest['row_counts'][table] or digest(canonical(rows))!=manifest['logical_hashes'][table]:
                raise StorageError('Report table integrity failure.')
            tables[table]=rows
    # Count stored validity flags, not alternate prices/returns or new findings.
    for symbol in ('XOM','XLE'):
        p=[r for r in tables['daily_prices'] if r['instrument_id']==symbol]
        r=[r for r in tables['returns'] if r['instrument_id']==symbol]
        m=[r for r in tables['session_prices'] if r['instrument_id']==symbol]
        a=[r for r in tables['actions'] if r['instrument_id']==symbol]
        count=audit['counts'][symbol]
        expected={'expected_prices':len(tables['sessions']),'expected_returns':max(0,len(tables['sessions'])-1),
            'observed_daily':sum(bool(x['source_refs']) for x in p),'daily_opens':sum(x['open_valid'] for x in p),
            'daily_closes':sum(x['close_valid'] for x in p),'regular_opens':sum(x['open_valid'] for x in m),
            'regular_closes':sum(x['close_valid'] for x in m),'valid_returns':sum(x['valid'] for x in r),
            'actions':len(a),'cash_distributions':sum(x['event_type']=='cash_distribution' for x in a),
            'share_changes':sum(x['event_type']!='cash_distribution' for x in a),
            'blocked_actions':sum(x['verification_state']=='blocked' for x in a),
            'return_reasons':dict(sorted(Counter(reason for x in r for reason in x['reasons']).items()))}
        if any(count[key]!=value for key,value in expected.items()):raise StorageError('Saved audit count/table mismatch.')
    pair=audit['counts']['pair']
    for kind,field in (('daily_opens','pair_open_valid'),('daily_closes','pair_close_valid'),('valid_returns','pair_return_valid')):
        if pair[kind]!=sum(r[field] for r in tables['aligned_pair']):raise StorageError('Saved pair count/table mismatch.')
    keys={name:{(r['instrument_id'],r.get('session_date',r.get('action_key'))):r for r in tables[name]}
          for name in ('daily_prices','returns','actions')}
    for trace in audit['traces']:
        for name,row in [('returns',trace['return']),('daily_prices',trace['current_price']),('daily_prices',trace['previous_price']),
                         *(('actions',a) for a in trace['actions'])]:
            if row is None:continue
            key=(row['instrument_id'],row.get('session_date',row.get('action_key')))
            if canonical(keys[name].get(key))!=canonical(row):raise StorageError('Saved trace/table key mismatch.')
    return tables
