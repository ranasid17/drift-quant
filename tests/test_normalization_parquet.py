import io
import unittest

import pyarrow.parquet as pq

from drift_data.normalization.parquet import arrow_schema, parquet_bytes
from drift_data.schemas import ContractError


def instrument(symbol):
    return {'schema_version': 1, 'instrument_id': symbol, 'symbol': symbol,
            'security_type': 'equity', 'currency': 'USD', 'primary_mic': 'XNYS',
            'provider_identifiers': {'z': 'two', 'a': 'one'},
            'listing_start': '2020-01-02', 'listing_end': None,
            'identity_verified': True, 'source_refs': []}


class ParquetTests(unittest.TestCase):
    def test_shuffled_input_has_same_output_and_typed_round_trip(self):
        rows = [instrument('XOM'), instrument('XLE')]
        one = parquet_bytes('instruments', rows)
        self.assertEqual(one, parquet_bytes('instruments', reversed(rows)))
        table = pq.read_table(io.BytesIO(one))
        self.assertEqual(table.schema, arrow_schema('instruments'))
        self.assertEqual(table.column('symbol').to_pylist(), ['XLE', 'XOM'])
        self.assertEqual(str(table.column('listing_start')[0].as_py()), '2020-01-02')
        self.assertEqual(table.column('provider_identifiers')[0].as_py(), [('a', 'one'), ('z', 'two')])

    def test_duplicates_and_invalid_contract_fail_closed(self):
        row = instrument('XOM')
        with self.assertRaises(ContractError):
            parquet_bytes('instruments', [row, row])
        with self.assertRaises(ContractError):
            parquet_bytes('instruments', [dict(row, currency='EUR')])
        with self.assertRaises(ContractError):
            arrow_schema('quality_issues')

    def test_empty_table_preserves_explicit_schema(self):
        table = pq.read_table(io.BytesIO(parquet_bytes('sessions', [])))
        self.assertEqual(table.schema, arrow_schema('sessions'))
        self.assertEqual(table.num_rows, 0)


if __name__ == '__main__':
    unittest.main()
