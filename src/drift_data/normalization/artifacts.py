"""Atomic partial-normalization artifacts, distinct from audited datasets."""
import json
import os
from pathlib import Path
from importlib.resources import files
from jsonschema import Draft202012Validator
from drift_data.identity import build_id
from drift_data.schemas import ContractError, registry, validate_row
from drift_data.storage.store import StorageError, canonical, digest, _seal, _verify_manifest, _write, _sync_dir, _hash
from .parquet import parquet_bytes, parquet_rows

MANIFEST_SCHEMA = json.loads(files('drift_data').joinpath('contracts/normalization_manifest.schema.json').read_text())
MANIFEST_VALIDATOR = Draft202012Validator(MANIFEST_SCHEMA)

D6_MANIFEST_VALIDATOR = Draft202012Validator(json.loads(files('drift_data').joinpath('contracts/action_normalization_manifest.schema.json').read_text()))

TABLES = ('instruments','aliases','sessions','vendor_bars','session_prices')


D6_TABLES = TABLES + ('actions','action_coverage')
D7_TABLES = D6_TABLES + ('daily_prices','returns','aligned_pair')
D7_MANIFEST_VALIDATOR = Draft202012Validator(json.loads(files('drift_data').joinpath('contracts/return_normalization_manifest.schema.json').read_text()))

def validate_tables(tables, identifier):
    if set(tables) not in (set(TABLES),set(D6_TABLES),set(D7_TABLES)):
        raise ContractError('Normalization requires all D5 tables.')
    for name, rows in tables.items():
        keys = registry()['tables'][name]['primary_key']
        seen = set()
        for row in rows:
            validate_row(name,row)
            key = tuple(row[k] for k in keys)
            if key in seen:
                raise ContractError('Duplicate normalized primary key.')
            seen.add(key)
    instruments = {r['instrument_id'] for r in tables['instruments']}
    if instruments != {'XOM','XLE'}:
        raise ContractError('Normalization requires both instruments.')
    sessions = {r['session_date'] for r in tables['sessions']}
    expected = {(symbol,day) for symbol in instruments for day in sessions}
    actual = {(r['instrument_id'],r['session_date']) for r in tables['session_prices']}
    if actual != expected or any(r['dataset_id'] != identifier for r in tables['session_prices']):
        raise ContractError('Incomplete expected session-price spine.')
    for name in ('aliases','vendor_bars','session_prices') + (('actions','action_coverage') if 'actions' in tables else ()):
        for row in tables[name]:
            if row['instrument_id'] not in instruments:
                raise ContractError('Unknown instrument foreign key.')
    for name in ('actions','action_coverage'):
        for row in tables.get(name,[]):
            if row['dataset_id'] != identifier:
                raise ContractError('Action dataset mismatch.')
    for row in tables.get('action_coverage',[]):
        if row['interval_start'] > row['interval_end'] or (row['no_events'] and not row['request_complete']):
            raise ContractError('Invalid action coverage.')
    for row in tables.get('actions',[]):
        if not row['source_refs']:
            raise ContractError('Action lacks provenance.')
    if 'daily_prices' in tables:
        from .daily import validate_daily_tables
        validate_daily_tables(tables,identifier)
    for row in tables['aliases']:
        if row['valid_to'] is not None and row['valid_to'] < row['valid_from']:
            raise ContractError('Invalid alias interval.')
    for row in tables['vendor_bars']:
        if not row['source_refs']:
            raise ContractError('Observed bar lacks provenance.')
    for row in tables['session_prices']:
        if row['open_valid'] != (row['open'] is not None) or row['close_valid'] != (row['close'] is not None):
            raise ContractError('Price validity mismatch.')
        if (row['open_valid'] or row['close_valid']) and not row['source_refs']:
            raise ContractError('Observed session price lacks provenance.')


def _read_directory(store, directory, identifier):
    manifest = store._read(directory/'manifest.json')
    d7 = manifest.get('kind') == 'd7_normalization'
    d6 = manifest.get('kind') == 'd6_normalization'
    table_names = D7_TABLES if d7 else D6_TABLES if d6 else TABLES
    if not (D7_MANIFEST_VALIDATOR if d7 else D6_MANIFEST_VALIDATOR if d6 else MANIFEST_VALIDATOR).is_valid(manifest):
        raise StorageError('Normalization envelope schema failure.')
    fields = {'version','kind','dataset_id','build_inputs','file_hashes','logical_hashes','row_counts','dataset_ready','publication_status','manifest_hash'}
    if set(manifest)!=fields or manifest['version']!=1 or manifest['kind'] not in {'d5_normalization','d6_normalization','d7_normalization'} or manifest['dataset_ready'] is not False or manifest['publication_status']!='published_partial':
        raise StorageError('Invalid normalization envelope.')
    if manifest['dataset_id']!=identifier or build_id(manifest['build_inputs'])!=identifier:
        raise StorageError('Normalization input identity mismatch.')
    names = {name+'.parquet' for name in table_names}|{'coverage.json','selection.json'}
    if set(manifest['file_hashes']) != names or set(manifest['row_counts'])!=set(table_names) or set(manifest['logical_hashes'])!=set(table_names):
        raise StorageError('Normalization file inventory mismatch.')
    if {p.name for p in directory.iterdir()} != names|{'manifest.json'}:
        raise StorageError('Unexpected normalization files.')
    tables = {}
    for name in sorted(names):
        content = (directory/name).read_bytes()
        if digest(content)!=manifest['file_hashes'][name]:
            raise StorageError('Normalization file integrity failure.')
        if name.endswith('.parquet'):
            table = name.removesuffix('.parquet')
            tables[table] = parquet_rows(table,content)
            if len(tables[table])!=manifest['row_counts'][table] or digest(canonical(tables[table]))!=manifest['logical_hashes'][table]:
                raise StorageError('Normalization logical content mismatch.')
    validate_tables(tables,identifier)
    coverage = json.loads((directory/'coverage.json').read_bytes())
    selection = json.loads((directory/'selection.json').read_bytes())
    if coverage.get('dataset_id')!=identifier or coverage.get('dataset_ready') is not False or digest(canonical(selection)) not in manifest['build_inputs']['source_content_hashes']:
        raise StorageError('Normalization coverage or source selection mismatch.')
    if d6 or d7:
        from .actions import validate_action_report
        validate_action_report(tables,coverage.get('action_normalization'))
    if d7:
        from .daily import validate_daily_report
        parent = _verify_manifest(selection['parent_normalization'])
        if not D6_MANIFEST_VALIDATOR.is_valid(parent) or build_id(parent['build_inputs'])!=parent['dataset_id'] or parent['manifest_hash'] not in manifest['build_inputs']['source_content_hashes']:
            raise StorageError('D7 parent lineage mismatch.')
        if coverage['daily_returns']['parent_normalization_id']!=parent['dataset_id']:
            raise StorageError('D7 parent reference mismatch.')
        validate_daily_report({**tables,'_transitions':coverage['action_normalization']['transitions']},coverage.get('daily_returns'),identifier)
    for source in selection['sources']:
        captured_state = _verify_manifest(source['captured_state'])
        captured_plan = _verify_manifest(source['captured_plan'])
        if captured_state['manifest_hash']!=source['state_hash'] or captured_state['plan_id']!=source['plan_id'] or captured_plan['plan_id']!=source['plan_id']:
            raise StorageError('Captured source lineage mismatch.')
    return manifest


def read(store, identifier):
    _hash(identifier)
    manifest = _read_directory(store,store.root/'normalizations'/identifier,identifier)
    with store._db() as db:
        record = db.execute('SELECT manifest_hash FROM objects WHERE kind=? AND id=?',('normalization',identifier)).fetchone()
    if not record or record[0]!=manifest['manifest_hash']:
        raise StorageError('Normalization artifact is not cataloged.')
    return manifest


def publish(store, descriptor, tables, coverage, selection):
    identifier = build_id(descriptor)
    validate_tables(tables,identifier)
    table_names = D7_TABLES if 'daily_prices' in tables else D6_TABLES if 'actions' in tables else TABLES
    root = store.root/'normalizations'
    root.mkdir(exist_ok=True,mode=0o700)
    with store._lock('normalization',identifier):
        destination = root/identifier
        files = {name+'.parquet':parquet_bytes(name,tables[name]) for name in table_names}
        files.update({'coverage.json':canonical(coverage),'selection.json':canonical(selection)})
        logical = {name:parquet_rows(name,files[name+'.parquet']) for name in table_names}
        manifest = _seal({'version':1,'kind':'d7_normalization' if 'daily_prices' in tables else 'd6_normalization' if 'actions' in tables else 'd5_normalization','dataset_id':identifier,'build_inputs':descriptor,
             'file_hashes':{k:digest(v) for k,v in files.items()},
             'logical_hashes':{k:digest(canonical(v)) for k,v in logical.items()},
             'row_counts':{k:len(v) for k,v in logical.items()},'dataset_ready':False,'publication_status':'published_partial'})
        if destination.exists():
            existing = read(store,identifier)
            if existing!=manifest:
                raise StorageError('Normalization artifact already exists with different outputs.')
            return identifier
        stage = store._stage('normalization')
        for name,content in files.items():
            _write(stage/name,content)
        _write(stage/'manifest.json',canonical(manifest))
        _read_directory(store,stage,identifier)
        _sync_dir(stage)
        os.rename(stage,destination)
        _sync_dir(root)
        with store._db() as db:
            db.execute('INSERT INTO objects VALUES (?,?,?)',('normalization',identifier,manifest['manifest_hash']))
        return identifier
