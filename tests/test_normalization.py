"""D5 offline fixtures: real acquisition boundaries, synthetic economic edge cases."""
from copy import deepcopy
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
import subprocess
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from drift_data.acquisition.fetch import fetch,read_state
from drift_data.acquisition.plan import create_plan
from drift_data.config import Config
from drift_data.normalization.contracts import daily_label, daily_end, decimal_text, timestamp, DAILY_CONTRACT
from drift_data.normalization.sessions import sessions_from_calendar
from drift_data.normalization.transform import normalize_bars, session_prices
from drift_data.normalization.run import normalize
from drift_data.normalization.artifacts import read
from drift_data.provider.sanitize import decode,RawNumber
from drift_data.storage.store import Store, StorageError, canonical
from drift_data.schemas import ContractError
from drift_data.provider.auth import Credential
from test_acquisition import Provider,ASOF
from drift_data.provider.probe_calendar import freeze
import test_transport as fixtures


def instant_ms(text):
    return int(datetime.fromisoformat(text).timestamp()*1000)


def partition(endpoint='minute',rows=None,adjusted=False):
    start='2026-11-27T14:30:00+00:00'
    end='2026-11-27T18:00:00+00:00'
    payload=decode(json.dumps({'ticker':'XOM','adjusted':adjusted,'results':rows or [],'queryCount':len(rows or [])}).encode())
    return {'acquisition_id':'a'*32,'snapshot_id':'b'*32,'status':'complete','original_diagnostic':{},
      'task':{'id':'p000002','endpoint':endpoint,'symbol':'XOM','contract':'aggregates-'+endpoint+'-v2',
       'start':'2026-11-27','end':'2026-11-27','sessions':[{'date':'2026-11-27','open':start,'close':end}]},
      'pages':[{'payload':payload,'provider_status':'OK','ref':{'snapshot_id':'b'*32,'partition_id':'fetch',
         'page_index':1,'json_pointer':'/results','content_hash':'0'*64}}]}


def bar(text,**kwargs):
    row={'t':instant_ms(text),'o':10,'h':12,'l':9,'c':11,'v':100}
    row.update(kwargs)
    return row


def session():
    return {'schema_version':1,'calendar_id':'XNYS','session_date':'2026-11-27',
        'open_utc':'2026-11-27T14:30:00.000000Z','close_utc':'2026-11-27T18:00:00.000000Z',
        'previous_session':None,'next_session':None,'early_close':True,'calendar_version':'fixture','calendar_hash':'0'*64}


class ContractTests(unittest.TestCase):
    def test_daily_effective_date_transition_has_independent_oracles(self):
        self.assertEqual(daily_label(datetime.fromisoformat('2026-12-04T05:00:00+00:00')),'2026-12-04')
        self.assertEqual(daily_label(datetime.fromisoformat('2026-12-07T02:00:00+00:00')),'2026-12-07')
        self.assertEqual(daily_label(datetime.fromisoformat('2026-12-08T02:00:00+00:00')),'2026-12-08')
        self.assertEqual(daily_end('2026-12-07').isoformat(),'2026-12-08T02:00:00+00:00')
        for text in ('2026-12-07T05:00:00+00:00','2026-12-04T02:00:00+00:00','2026-12-07T02:01:00+00:00'):
            with self.assertRaises(ContractError): daily_label(datetime.fromisoformat(text))

    def test_acquisition_diagnostics_are_versioned_without_rewriting_legacy(self):
        from types import SimpleNamespace
        from drift_data.acquisition.coverage import diagnose
        task={'symbol':'XOM','endpoint':'day','start':'2026-12-07','end':'2026-12-08',
              'sessions':[{'date':'2026-12-07'},{'date':'2026-12-08'}]}
        body=json.dumps({'ticker':'XOM','adjusted':False,'queryCount':2,'results':[
            bar('2026-12-07T02:00:00+00:00'),bar('2026-12-08T02:00:00+00:00')]}).encode()
        page=SimpleNamespace(sanitized_body=body,page_index=1,storage_hash='0'*64)
        old=diagnose(task,[page])
        current=diagnose(task,[page],daily_contract=DAILY_CONTRACT)
        self.assertIn('unexpected_daily_timestamp',old['errors'])
        self.assertIn('2026-12-08',old['missing'])
        self.assertTrue(current['coverage_complete'])
        self.assertEqual(current['observed_end'],'2026-12-08')
        self.assertEqual(old,diagnose(task,[page]))
        with self.assertRaises(StorageError):diagnose(task,[page],daily_contract='unknown')

    def test_new_acquisition_plan_accepts_documented_overnight_daily_starts(self):
        captured=datetime(2026,12,9,12,tzinfo=timezone.utc)
        calendar=freeze(captured)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            config=Config(1,('XOM','XLE'),'USD',root/'data',root/'reports')
            plan=create_plan(config,start='2026-12-07',end='2026-12-08',now=captured)
            self.assertEqual(plan['policy']['daily_timestamp_contract'],DAILY_CONTRACT)
            def new_timestamp(endpoint,body):
                if endpoint=='day':
                    for row in body['results']:row['t']-=3*60*60*1000
            provider=Provider(calendar,new_timestamp);clock=fixtures.FakeTime()
            result=fetch(config,plan_id=plan['plan_id'],online=True,credential=Credential(fixtures.SECRET),
                         adapter=provider,clock=clock.clock,sleep=clock.sleep)
            self.assertEqual(result['status'],'complete')
            self.assertTrue(result['groups']['daily']['coverage_complete'])
            self.assertEqual(fetch(config,resume=result['acquisition_id']),result)

    def test_exact_decimal_no_rounding_and_overflow(self):
        self.assertEqual(decimal_text('10.120000'),'10.12')
        self.assertEqual(decimal_text('0.000000000001'),'0.000000000001')
        self.assertEqual(decimal_text('-0'),'0')
        for value in ('1e16','0.0000000000001','NaN','Infinity','1e1000000000','1e-1000000000'):
            with self.assertRaises(ContractError):decimal_text(value)
        with self.assertRaises(ContractError):timestamp(RawNumber('1e3'))

    def test_schedule_dst_holiday_weekend_and_early_close(self):
        calendar={'calendar':'XNYS','exchange_calendars':'fixture','sessions':[
            {'date':'2024-03-08','open':'2024-03-08T14:30:00+00:00','close':'2024-03-08T21:00:00+00:00'},
            {'date':'2024-03-11','open':'2024-03-11T13:30:00+00:00','close':'2024-03-11T20:00:00+00:00'},
            {'date':'2024-11-27','open':'2024-11-27T14:30:00+00:00','close':'2024-11-27T21:00:00+00:00'},
            {'date':'2024-11-29','open':'2024-11-29T14:30:00+00:00','close':'2024-11-29T18:00:00+00:00'}]}
        rows=sessions_from_calendar(calendar,'2024-03-01','2024-11-30','0'*64)
        self.assertEqual([r['session_date'] for r in rows],['2024-03-08','2024-03-11','2024-11-27','2024-11-29'])
        self.assertEqual(rows[1]['open_utc'],'2024-03-11T13:30:00.000000Z')
        self.assertFalse(rows[0]['early_close']);self.assertTrue(rows[-1]['early_close'])
        wrong=deepcopy(calendar);wrong['sessions'][1]['open']='2024-03-11T14:30:00+00:00'
        with self.assertRaises(ContractError):sessions_from_calendar(wrong,'2024-03-01','2024-11-30','0'*64)


class PriceTests(unittest.TestCase):
    def test_missing_first_minute_invalidates_only_open(self):
        part=partition(rows=[bar('2026-11-27T17:59:00+00:00')])
        bars,_=normalize_bars([part],[session()])
        prices=session_prices('0'*64,[session()],bars)
        xom=next(r for r in prices if r['instrument_id']=='XOM')
        self.assertFalse(xom['open_valid']);self.assertTrue(xom['close_valid'])
        self.assertIsNone(xom['high']);self.assertIsNone(xom['volume'])
        self.assertIsNone(xom['close_print_time'])
        self.assertEqual(xom['observed_close_start'],'2026-11-27T17:59:00.000000Z')
        self.assertEqual(xom['observed_close_end'],'2026-11-27T18:00:00.000000Z')
        self.assertEqual(xom['historical_availability'],'unknown')

    def test_missing_last_minute_invalidates_only_close(self):
        bars,_=normalize_bars([partition(rows=[bar('2026-11-27T14:30:00+00:00')])],[session()])
        row=session_prices('0'*64,[session()],bars)[0]
        self.assertTrue(row['open_valid']);self.assertFalse(row['close_valid'])

    def test_outside_session_cannot_supply_boundary(self):
        part=partition(rows=[bar('2026-11-27T14:29:00+00:00'),bar('2026-11-27T18:00:00+00:00')])
        bars,outcomes=normalize_bars([part],[session()])
        self.assertEqual(bars,[])
        self.assertEqual(outcomes[0]['status'],'quarantined')
        self.assertIn('outside_scheduled_minute',outcomes[0]['reasons'])
        self.assertFalse(session_prices('0'*64,[session()],bars)[0]['open_valid'])

    def test_exact_duplicate_retains_pointers_but_conflict_quarantines(self):
        one=bar('2026-11-27T14:30:00+00:00')
        bars,outcomes=normalize_bars([partition(rows=[one,one])],[session()])
        self.assertEqual(len(bars),1);self.assertEqual(len(bars[0]['source_refs']),2)
        self.assertEqual(outcomes[0]['exact_duplicates'],1)
        bars,outcomes=normalize_bars([partition(rows=[one,dict(one,c=10)])],[session()])
        self.assertEqual(bars,[]);self.assertIn('duplicate_conflict',outcomes[0]['reasons'])

    def test_economic_errors_and_adjusted_prices_are_quarantined(self):
        for override in ({'o':0},{'h':8},{'v':-1},{'o':1e17}):
            bars,outcomes=normalize_bars([partition(rows=[bar('2026-11-27T14:30:00+00:00',**override)])],[session()])
            self.assertEqual(bars,[]);self.assertEqual(outcomes[0]['status'],'quarantined')
        bars,outcomes=normalize_bars([partition(rows=[bar('2026-11-27T14:30:00+00:00')],adjusted=True)],[session()])
        self.assertEqual(bars,[]);self.assertIn('adjustment_mismatch',outcomes[0]['reasons'])

    def test_partition_order_does_not_change_normalized_rows(self):
        first=partition(rows=[bar('2026-11-27T14:30:00+00:00')])
        second=partition(rows=[bar('2026-11-27T17:59:00+00:00')])
        second['task']['id']='p000003';second['snapshot_id']='c'*32
        second['pages'][0]['ref']['snapshot_id']='c'*32
        self.assertEqual(normalize_bars([first,second],[session()]),normalize_bars([second,first],[session()]))

    def test_daily_bars_never_supply_regular_session_prices(self):
        part=partition('day',rows=[bar('2026-11-27T05:00:00+00:00')])
        bars,_=normalize_bars([part],[session()])
        self.assertEqual(len(bars),1);self.assertEqual(bars[0]['endpoint_contract_id'],DAILY_CONTRACT)
        rows=session_prices('0'*64,[session()],bars)
        self.assertEqual(len(rows),2);self.assertTrue(all(r['open'] is None and r['close'] is None for r in rows))


class NormalizationIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.calendar=freeze(ASOF)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        root=Path(self.tmp.name);self.config=Config(1,('XOM','XLE'),'USD',root/'data',root/'reports')
        self.clock=fixtures.FakeTime();self.provider=Provider(self.calendar)
        self.daily=self.acquire('daily','2026-11-16')
        self.minute=self.acquire('minute','2026-11-27')
    def acquire(self,selection,start):
        with patch('drift_data.acquisition.plan.freeze',return_value=self.calendar):
            plan=create_plan(self.config,start=start,end='2026-11-27',selection=selection,now=ASOF)
        result=fetch(self.config,plan_id=plan['plan_id'],online=True,credential=Credential(fixtures.SECRET),
                     adapter=self.provider,clock=self.clock.clock,sleep=self.clock.sleep)
        return result['acquisition_id']

    def test_offline_rebuild_and_early_close_boundary_rows(self):
        before=len(self.provider.calls)
        with patch('drift_data.provider.http.HTTPSAdapter.send',side_effect=AssertionError('network')):
            first=normalize(self.config,self.daily,[self.minute]);second=normalize(self.config,self.daily,[self.minute])
        self.assertEqual(first,second);self.assertEqual(len(self.provider.calls),before)
        self.assertEqual(first['row_counts']['session_prices'],first['row_counts']['sessions']*2)
        self.assertEqual(first['coverage']['XOM']['open_valid'],1)
        self.assertEqual(first['coverage']['XLE']['close_valid'],1)
        self.assertFalse(first['dataset_ready'])
        store=Store(self.config.data_root)
        manifest=read(store,first['normalization_id'])
        self.assertEqual(manifest['publication_status'],'published_partial')
        self.assertEqual(store.reconcile()['missing_directories'],[])
        self.assertEqual(list((store.root/'audits').iterdir()),[])

    def test_full_requested_spine_has_1002_rows_and_no_filled_prices(self):
        from datetime import timedelta
        from drift_data.provider.probe_calendar import availability_calendar
        captured=datetime(2026,12,9,12,tzinfo=timezone.utc)
        calendar=availability_calendar(freeze(captured),captured)
        rows=sessions_from_calendar(calendar,'2024-12-09','2026-12-08','0'*64)
        self.assertEqual(len(rows),501)
        prices=session_prices('0'*64,rows,[])
        self.assertEqual(len(prices),1002)
        self.assertTrue(all(r['open'] is None and r['close'] is None for r in prices))

    def test_process_exit_after_rename_is_orphan_not_publication(self):
        first=normalize(self.config,self.daily)
        worker = """
import os,sys
from pathlib import Path
from unittest.mock import patch
from drift_data.config import Config
from drift_data.normalization.run import normalize
root=Path(sys.argv[1])
original=os.rename
def crash(*args):
    original(*args)
    os._exit(29)
with patch('drift_data.normalization.artifacts.os.rename',side_effect=crash):
    normalize(Config(1,('XOM','XLE'),'USD',root/'data',root/'reports'),sys.argv[2],[sys.argv[3]])
"""
        child=subprocess.run([sys.executable,'-c',worker,self.tmp.name,self.daily,self.minute],capture_output=True,timeout=30)
        self.assertEqual(child.returncode,29,child.stderr.decode()[-500:])
        store=Store(self.config.data_root)
        orphans=store.reconcile()['orphan_directories']
        self.assertEqual(len(orphans),1)
        self.assertEqual(orphans[0][0],'normalization')
        with self.assertRaises(StorageError):read(store,orphans[0][1])
        self.assertFalse(read(store,first['normalization_id'])['dataset_ready'])

    def test_actual_row_pointers_match_the_original_raw_numbers(self):
        from drift_data.normalization.parquet import parquet_rows
        result=normalize(self.config,self.daily,[self.minute])
        root=self.config.data_root/'normalizations'/result['normalization_id']
        prices=parquet_rows('session_prices',(root/'session_prices.parquet').read_bytes())
        early=[r for r in prices if r['open_valid']]
        self.assertEqual(len(early),2)
        store=Store(self.config.data_root)
        for row in early:
            self.assertEqual((row['open'],row['close'],row['high'],row['low'],row['volume']),('10','11','12','9','21000'))
            self.assertEqual(len(row['source_refs']),210)
            for ref in (row['source_refs'][0],row['source_refs'][-1]):
                original=store.read_pointer(ref['snapshot_id'],ref['partition_id'],ref['page_index'],ref['json_pointer'])
                self.assertEqual(str(original['o']),'10')
                self.assertEqual(str(original['c']),'11')

    def test_corrupted_source_or_output_fails_closed(self):
        result=normalize(self.config,self.daily,[self.minute])
        path=self.config.data_root/'normalizations'/result['normalization_id']/'sessions.parquet'
        path.write_bytes(b'corrupt')
        with self.assertRaises(StorageError):read(Store(self.config.data_root),result['normalization_id'])
        _,state=read_state(self.config,self.daily)
        snapshot=next(iter(state['partitions'].values()))['snapshot_id']
        page=next((self.config.data_root/'raw'/snapshot).glob('fetch--*/page-*.json.gz'))
        page.write_bytes(b'corrupt')
        with self.assertRaises(StorageError):normalize(self.config,self.daily,[self.minute])

    def test_failed_atomic_publish_preserves_existing_artifact(self):
        first=normalize(self.config,self.daily)
        original=(self.config.data_root/'normalizations'/first['normalization_id']/'manifest.json').read_bytes()
        with patch('drift_data.normalization.artifacts.os.rename',side_effect=OSError('fixture')):
            with self.assertRaises(OSError):normalize(self.config,self.daily,[self.minute])
        self.assertEqual((self.config.data_root/'normalizations'/first['normalization_id']/'manifest.json').read_bytes(),original)
        self.assertTrue(Store(self.config.data_root).reconcile()['staging'])
        second=normalize(self.config,self.daily,[self.minute])
        self.assertNotEqual(first['normalization_id'],second['normalization_id'])


if __name__=='__main__':unittest.main()
