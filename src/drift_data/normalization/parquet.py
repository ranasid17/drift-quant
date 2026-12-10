"""Contract-checked, deterministic Arrow conversion for D5 staging.

This module does not select sources, publish datasets, or establish readiness.
"""
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO

import pyarrow as pa
import pyarrow.parquet as pq

from drift_data.schemas import ContractError, registry, validate_row

_SOURCE_REF = pa.struct([
    pa.field('snapshot_id', pa.string(), nullable=False),
    pa.field('partition_id', pa.string(), nullable=False),
    pa.field('page_index', pa.int64(), nullable=False),
    pa.field('json_pointer', pa.string(), nullable=False),
    pa.field('content_hash', pa.string(), nullable=False),
])
_TYPES = {
    'text': pa.string(), 'hash': pa.string(), 'date': pa.date32(),
    'instant': pa.timestamp('us', tz='UTC'), 'decimal': pa.decimal128(28, 12),
    'float': pa.float64(), 'integer': pa.int64(), 'bool': pa.bool_(),
    'mapping': pa.map_(pa.string(), pa.string()),
    'source_refs': pa.list_(_SOURCE_REF), 'reasons': pa.list_(pa.string()),
    'strings': pa.list_(pa.string()),
}
_NORMALIZATION_TABLES = frozenset({'instruments', 'aliases', 'sessions', 'vendor_bars', 'session_prices', 'actions', 'action_coverage', 'daily_prices', 'returns', 'aligned_pair'})


def arrow_schema(table):
    if table not in _NORMALIZATION_TABLES:
        raise ContractError('Unsupported normalization table.')
    fields = registry()['tables'][table]['fields']
    return pa.schema([pa.field('schema_version', pa.int64(), nullable=False)] + [
        pa.field(name, _TYPES[field['logical_type']], nullable=field['nullable'])
        for name, field in fields.items()
    ])


def parquet_bytes(table, rows):
    """Return canonical, key-sorted Parquet bytes after validating all rows.

    Duplicate keys fail closed. Source evidence and semantic checks remain the
    responsibility of the D5 input and transform layers.
    """
    schema = arrow_schema(table)
    spec = registry()['tables'][table]
    values = list(rows)
    for row in values:
        validate_row(table, row)
    keys = spec['primary_key']
    values.sort(key=lambda row: tuple(row[key] for key in keys))
    key_values = [tuple(row[key] for key in keys) for row in values]
    if len(key_values) != len(set(key_values)):
        raise ContractError('Duplicate primary key.')
    converted = []
    for row in values:
        item = dict(row)
        for name, field in spec['fields'].items():
            value = item[name]
            if value is None:
                continue
            kind = field['logical_type']
            if kind == 'date':
                item[name] = date.fromisoformat(value)
            elif kind == 'instant':
                item[name] = datetime.fromisoformat(value.replace('Z', '+00:00'))
            elif kind == 'decimal':
                item[name] = Decimal(value)
            elif kind == 'mapping':
                item[name] = sorted(value.items())
        converted.append(item)
    result = pa.Table.from_pylist(converted, schema=schema)
    output = BytesIO()
    pq.write_table(result, output, compression='zstd', version='2.6',
                   use_dictionary=False, write_statistics=True)
    return output.getvalue()


def parquet_rows(table, content):
    """Read and validate explicit physical types; return canonical interchange rows."""
    result = pq.read_table(BytesIO(content))
    if result.schema != arrow_schema(table):
        raise ContractError('Parquet physical schema mismatch.')
    spec = registry()['tables'][table]
    rows = result.to_pylist()
    from .contracts import decimal_text, instant
    for row in rows:
        for name, field in spec['fields'].items():
            value = row[name]
            if value is None:
                continue
            kind = field['logical_type']
            if kind == 'decimal': row[name] = decimal_text(value)
            elif kind == 'date': row[name] = value.isoformat()
            elif kind == 'instant': row[name] = instant(value)
            elif kind == 'mapping': row[name] = dict(value)
        validate_row(table,row)
    keys = spec['primary_key']
    order = [tuple(r[k] for k in keys) for r in rows]
    if order != sorted(set(order)):
        raise ContractError('Parquet primary keys are not unique and ordered.')
    return rows
