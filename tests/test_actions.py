"""D6 numerical oracles, explicit uncertainty and offline publication fixtures."""
from copy import deepcopy
from pathlib import Path
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from drift_data.normalization.actions import normalize_actions, exact_fraction
from drift_data.normalization.parquet import parquet_rows
from drift_data.normalization.run import normalize
from drift_data.normalization.artifacts import read
from drift_data.provider.sanitize import decode
from drift_data.schemas import ContractError, validate_row
from drift_data.storage.store import Store, StorageError, canonical, digest
from fractions import Fraction

ID='0'*64
DATES={'start':'2026-11-16','end':'2026-11-19'}
SESSIONS=[{'session_date':day,'previous_session':previous} for day,previous in [
    ('2026-11-16',None),('2026-11-17','2026-11-16'),('2026-11-18','2026-11-17'),('2026-11-19','2026-11-18')]]

def cash(**kw):
    row={'ticker':'XOM','id':'cash1','ex_dividend_date':'2026-11-17','cash_amount':'1.25',
         'currency':'USD','distribution_type':'recurring','declaration_date':'2026-11-01',
         'record_date':'2026-11-17','pay_date':'2026-12-01'}
    row.update(kw);return row

def split(**kw):
    row={'ticker':'XOM','id':'split1','execution_date':'2026-11-17','split_from':'1','split_to':'2',
         'adjustment_type':'forward_split','historical_adjustment_factor':'0.025'}
    row.update(kw);return row

def part(symbol,ep,rows=(),status='complete'):
    return {'task':{'symbol':symbol,'endpoint':ep,'id':symbol+ep,'start':DATES['start'],'end':DATES['end'],
                    'contract':'stocks-v1-'+ep},'status':status,'snapshot_id':'b'*32,
            'pages':[{'payload':decode(json.dumps({'results':rows}).encode()),'provider_status':'OK',
                      'retrieved_at':'2026-11-28T12:00:00+00:00',
                      'ref':{'snapshot_id':'b'*32,'partition_id':'fetch','page_index':1,'json_pointer':'/results','content_hash':'a'*64}}] if status=='complete' else []}

def build(cash_rows=(),split_rows=(),symbol='XOM',parts=None):
    if parts is None:
        parts=[part(s,e,(cash_rows if e=='dividends' else split_rows) if s==symbol else ())
               for s in ('XOM','XLE') for e in ('dividends','splits')]
    return normalize_actions(ID,parts,SESSIONS,DATES)

def transition(report,day='2026-11-17',symbol='XOM'):
    return next(r for r in report['transitions'] if r['instrument_id']==symbol and r['session_date']==day)

class ActionTests(unittest.TestCase):
    def test_original_cash_not_current_share_restatement_or_cumulative_factor(self):
        rows,coverage,report=build([cash(split_adjusted_cash_amount='0.125',historical_adjustment_factor='0.9')])
        self.assertEqual(rows[0]['cash_amount'],'1.25')
        self.assertEqual(rows[0]['prior_share_cash'],'1.25')
        self.assertEqual(rows[0]['cash_basis'],'original_event_share')
        self.assertEqual(transition(report)['cash_per_prior_share'],'1.25')
        self.assertEqual(report['vendor_event_completeness'],'unverified')
        for row in rows: validate_row('actions',row)
        for row in coverage: validate_row('action_coverage',row)

    def test_two_for_one_and_one_for_two_have_independent_ratio_oracles(self):
        for record,expected in [(split(),'2'),(split(split_from='2',split_to='1',adjustment_type='reverse_split'),'0.5')]:
            rows,_,report=build(split_rows=[record])
            self.assertEqual(transition(report)['split_factor'],expected)
            self.assertEqual((rows[0]['split_from'],rows[0]['split_to']),(record['split_from'],record['split_to']))

    def test_xle_distributions_use_identical_rules(self):
        rows,_,report=build([cash(ticker='XLE')],symbol='XLE')
        self.assertEqual(rows[0]['verification_state'],'verified')
        self.assertEqual(transition(report,symbol='XLE')['cash_per_prior_share'],'1.25')

    def test_missing_pay_date_only_changes_payment_readiness(self):
        rows,_,report=build([cash(pay_date=None)])
        self.assertEqual(rows[0]['ex_date'],'2026-11-17')
        t=transition(report)
        self.assertTrue(t['actions_valid']);self.assertFalse(t['payment_metadata_ready'])
        self.assertEqual(t['cash_per_prior_share'],'1.25')
        self.assertEqual(rows[0]['verification_state'],'verified')

    def test_all_distribution_types_preserved_never_recurring_filtered(self):
        for kind in ('special','supplemental','irregular','unknown',None):
            rows,cov,report=build([cash(distribution_type=kind)])
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]['distribution_type'],kind)
            self.assertFalse(transition(report)['actions_valid'])
            self.assertIsNone(rows[0]['prior_share_cash'])
            self.assertTrue(transition(report,day='2026-11-18')['actions_valid'])

    def test_exact_duplicate_merges_all_raw_pointers(self):
        rows,_,report=build([cash(),cash()])
        self.assertEqual(len(rows),1);self.assertEqual(len(rows[0]['source_refs']),2)
        self.assertEqual([r['json_pointer'] for r in rows[0]['source_refs']],['/results/0','/results/1'])
        self.assertEqual(transition(report)['cash_per_prior_share'],'1.25')

    def test_conflicting_ids_never_sum_even_when_dates_change(self):
        for second in (cash(cash_amount='2'),cash(ex_dividend_date='2026-11-18')):
            rows,_,report=build([cash(),second])
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r['prior_share_cash'] is None for r in rows))
            self.assertIn('duplicate_conflict',transition(report)['reasons'])

    def test_anonymous_candidates_and_economic_duplicates_under_new_ids_block(self):
        for rows in ([cash(id=None),cash(id=None,cash_amount='2')],[cash(),cash(id='different')]):
            _,_,report=build(rows)
            self.assertIn('duplicate_conflict',transition(report)['reasons'])
            self.assertIsNone(transition(report)['cash_per_prior_share'])

    def test_distinct_identified_cash_events_add_in_exact_prior_share_units(self):
        _,_,report=build([cash(),cash(id='cash2',cash_amount='0.10')])
        self.assertEqual(transition(report)['cash_per_prior_share'],'1.35')
        self.assertTrue(transition(report)['actions_valid'])

    def test_unknown_currency_units_and_new_economic_fields_block(self):
        for fields in ({'currency':None},{'currency':'CAD'},{'cash_amount':None},
                       {'cash_amount':'0.0000000000001'},{'cash_amount':'-1'},
                       {'cash_amount':'NaN'},
                       {'cash_basis':'post_split'},{'event_type':'spinoff'}):
            rows,_,report=build([cash(**fields)])
            self.assertFalse(transition(report)['actions_valid'],fields)
            self.assertIsNone(rows[0]['prior_share_cash'])

    def test_simultaneous_split_cash_requires_evidence_not_cumulative_fields(self):
        rows,_,report=build([cash()],[split()])
        self.assertIn('ambiguous_action_units',transition(report)['reasons'])
        self.assertIsNone(next(r for r in rows if r['event_type']=='cash_distribution')['prior_share_cash'])
        self.assertTrue(transition(report,day='2026-11-18')['actions_valid'])

    def test_multiple_share_changes_block_order_and_downstream_continuity(self):
        _,_,report=build(split_rows=[split(),split(id='split2',split_to='3')])
        self.assertIn('ambiguous_split_order',transition(report)['reasons'])
        self.assertIn('unresolved_share_continuity',transition(report,day='2026-11-19')['reasons'])

    def test_unsupported_share_change_blocks_all_subsequent_continuity(self):
        for kind in ('stock_dividend','spinoff','merger','unknown'):
            rows,_,report=build(split_rows=[split(adjustment_type=kind)])
            self.assertEqual(rows[0]['event_type'],kind)
            self.assertTrue(transition(report,day='2026-11-16')['actions_valid'])
            self.assertIn('unresolved_share_continuity',transition(report,day='2026-11-19')['reasons'])

    def test_identity_change_in_distribution_or_unknown_shape_blocks_continuity(self):
        for record in (cash(distribution_type='stock_dividend'),cash(distribution_type='spinoff'),
                       cash(event_type='merger')):
            _,_,report=build([record])
            self.assertIn('unresolved_share_continuity',transition(report,day='2026-11-19')['reasons'])

    def test_non_session_dates_preserved_and_not_shifted(self):
        dates=dict(DATES,start='2026-11-14')
        parts=[part(s,e,[cash(ex_dividend_date='2026-11-15')] if s=='XOM' and e=='dividends' else ())
               for s in ('XOM','XLE') for e in ('dividends','splits')]
        for p in parts:p['task']['start']='2026-11-14'
        rows,_,report=normalize_actions(ID,parts,SESSIONS,dates)
        self.assertEqual(rows[0]['ex_date'],'2026-11-15')
        self.assertIn('non_session_action_date',transition(report,day='2026-11-16')['reasons'])

    def test_nonterminating_ratios_overflow_and_direction_mismatch_block(self):
        for record in (split(split_from='3',split_to='1',adjustment_type='reverse_split'),
                       split(split_to='0.5'),split(split_from='0'),split(split_to='1e16')):
            _,_,report=build(split_rows=[record])
            self.assertFalse(transition(report)['actions_valid'])
        with self.assertRaises(ContractError):exact_fraction(Fraction(1,3))
        with self.assertRaises(ContractError):exact_fraction(Fraction(1,10**13))
        self.assertEqual(exact_fraction(Fraction(1,8)),'0.125')
        _,_,report=build([cash(cash_amount='9999999999999999'),cash(id='cash2',cash_amount='2')])
        self.assertIn('unsupported_action_precision',transition(report)['reasons'])

    def test_denied_missing_and_empty_are_distinct_and_scope_not_extrapolated(self):
        parts=[part(s,e) for s in ('XOM','XLE') for e in ('dividends','splits')]
        parts[0]=part('XOM','dividends',status='denied')
        rows,cov,report=build(parts=parts)
        unknown=next(r for r in cov if r['instrument_id']=='XOM' and r['action_type']=='dividends')
        self.assertIsNone(unknown['retrieved_at']);self.assertFalse(unknown['no_events'])
        self.assertFalse(unknown['request_complete']);self.assertFalse(unknown['classification_complete'])
        self.assertFalse(report['request_coverage_complete'])
        self.assertIn('unknown_dividends_coverage',transition(report)['reasons'])
        empty=next(r for r in cov if r['instrument_id']=='XLE')
        self.assertTrue(empty['no_events']);self.assertTrue(empty['request_complete'])
        _,_,report=build(parts=[])
        self.assertFalse(transition(report)['actions_valid'])

    def test_missing_split_coverage_prevents_prior_cash_conversion(self):
        parts=[part('XOM','dividends',[cash()]),part('XOM','splits',status='incomplete')]
        rows,_,report=build(parts=parts)
        self.assertIsNone(rows[0]['prior_share_cash'])
        self.assertIn('unknown_split_coverage',report['decisions'][0]['reasons'])

    def test_invalid_unknown_dates_block_interval_or_continuity(self):
        _,_,report=build([cash(ex_dividend_date=None)])
        self.assertIn('unknown_action_date',transition(report,day='2026-11-19')['reasons'])
        _,_,report=build(split_rows=[split(execution_date=None)])
        self.assertIn('unresolved_share_continuity',transition(report,day='2026-11-19')['reasons'])

    def test_out_of_scope_and_wrong_symbol_fail_closed(self):
        for record in (cash(ticker='SPY'),cash(ex_dividend_date='2026-11-20')):
            with self.assertRaises(ContractError):build([record])

    def test_report_contract_rejects_inconsistent_evidence(self):
        from drift_data.normalization.actions import validate_action_report
        rows,cov,report=build([cash()])
        # Fixture page IDs must be unique across independent queries, as in D4.
        parts=[part(s,e,[cash()] if s=='XOM' and e=='dividends' else ()) for s in ('XOM','XLE') for e in ('dividends','splits')]
        for i,p in enumerate(parts):
            p['snapshot_id']=str(i+1)*32
            p['pages'][0]['ref']['snapshot_id']=p['snapshot_id']
        rows,cov,report=build(parts=parts)
        tables={'actions':rows,'action_coverage':cov,'sessions':SESSIONS}
        validate_action_report(tables,report)
        for change in ('validity','lineage','shape','spine'):
            broken=deepcopy(report)
            if change=='validity':broken['transitions'][0]['actions_valid']=False
            if change=='lineage':broken['transitions'][0]['action_keys']=['f'*64]
            if change=='shape':broken['extra']=True
            if change=='spine':broken['transitions'].pop()
            with self.assertRaises(ContractError):validate_action_report(tables,broken)
        bad_tables=deepcopy(tables)
        next(r for r in bad_tables['action_coverage'] if r['instrument_id']=='XOM' and r['action_type']=='dividends')['no_events']=True
        with self.assertRaises(ContractError):validate_action_report(bad_tables,report)

    def test_partition_order_has_same_logical_outputs(self):
        parts=[part(s,e,[cash()] if s=='XOM' and e=='dividends' else ()) for s in ('XOM','XLE') for e in ('dividends','splits')]
        self.assertEqual(build(parts=parts),build(parts=list(reversed(parts))))

class ActionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_acquisition import ASOF
        from drift_data.provider.probe_calendar import freeze
        cls.calendar=freeze(ASOF)
    def setUp(self):
        from test_acquisition import Provider,ASOF
        from drift_data.acquisition.plan import create_plan
        from drift_data.acquisition.fetch import fetch
        from drift_data.config import Config
        from drift_data.provider.auth import Credential
        import test_transport as fixtures
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.config=Config(1,('XOM','XLE'),'USD',Path(self.tmp.name)/'data',Path(self.tmp.name)/'reports')
        def ordinary(endpoint,body):
            if endpoint=='dividends':
                for row in body['results']:row.update(currency='USD',distribution_type='recurring',id='synthetic-'+row['ticker'])
        self.provider=Provider(self.calendar,ordinary);clock=fixtures.FakeTime()
        with patch('drift_data.acquisition.plan.freeze',return_value=self.calendar):
            plan=create_plan(self.config,start='2026-11-16',end='2026-11-27',now=ASOF)
        result=fetch(self.config,plan_id=plan['plan_id'],online=True,credential=Credential(fixtures.SECRET),
                     adapter=self.provider,clock=clock.clock,sleep=clock.sleep)
        self.acquisition=result['acquisition_id']

    def test_offline_d6_rebuild_typed_roundtrip_lineage_and_d5_compatibility(self):
        before=len(self.provider.calls)
        old=normalize(self.config,self.acquisition)
        with patch('drift_data.provider.auth.resolve_credential',side_effect=AssertionError('credential')):
            with patch('drift_data.provider.http.HTTPSAdapter.send',side_effect=AssertionError('network')):
                result=normalize(self.config,self.acquisition,with_actions=True)
                self.assertEqual(result,normalize(self.config,self.acquisition,with_actions=True))
        self.assertEqual(len(self.provider.calls),before)
        self.assertNotEqual(old['normalization_id'],result['normalization_id'])
        store=Store(self.config.data_root);manifest=read(store,result['normalization_id'])
        self.assertEqual(manifest['kind'],'d6_normalization');self.assertFalse(manifest['dataset_ready'])
        self.assertEqual(manifest['row_counts']['actions'],2)
        self.assertEqual(manifest['row_counts']['action_coverage'],4)
        self.assertEqual(read(store,old['normalization_id'])['kind'],'d5_normalization')
        root=store.root/'normalizations'/result['normalization_id']
        for row in parquet_rows('actions',(root/'actions.parquet').read_bytes()):
            self.assertEqual(row['cash_amount'],'1');self.assertEqual(row['prior_share_cash'],'1')
            for ref in row['source_refs']:
                raw=store.read_pointer(ref['snapshot_id'],ref['partition_id'],ref['page_index'],ref['json_pointer'])
                self.assertEqual(digest(canonical(raw)),row['raw_record_hash'])
        report=json.loads((root/'coverage.json').read_bytes())['action_normalization']
        self.assertEqual(len(report['transitions']),manifest['row_counts']['session_prices'])
        self.assertTrue(report['request_coverage_complete'])
        self.assertFalse(list((store.root/'audits').iterdir()))
        (root/'actions.parquet').write_bytes(b'corrupt')
        with self.assertRaises(StorageError):read(store,result['normalization_id'])
        self.assertEqual(read(store,old['normalization_id'])['kind'],'d5_normalization')

    def test_d6_process_interruption_does_not_publish_or_modify_d5(self):
        old=normalize(self.config,self.acquisition)
        worker='''
import os,sys
from pathlib import Path
from unittest.mock import patch
from drift_data.config import Config
from drift_data.normalization.run import normalize
root=Path(sys.argv[1]); rename=os.rename
def crash(*args):
    rename(*args)
    os._exit(29)
with patch('drift_data.normalization.artifacts.os.rename',side_effect=crash):
    normalize(Config(1,('XOM','XLE'),'USD',root/'data',root/'reports'),sys.argv[2],with_actions=True)
'''
        child=subprocess.run([sys.executable,'-c',worker,self.tmp.name,self.acquisition],capture_output=True,timeout=30)
        self.assertEqual(child.returncode,29,child.stderr.decode()[-300:])
        store=Store(self.config.data_root);orphans=store.reconcile()['orphan_directories']
        self.assertEqual(len(orphans),1)
        with self.assertRaises(StorageError):read(store,orphans[0][1])
        self.assertEqual(read(store,old['normalization_id'])['kind'],'d5_normalization')

if __name__=='__main__':unittest.main()
