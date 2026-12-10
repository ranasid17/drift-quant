"""D8 hand-counted gap/gate cases and saved-source offline audit integration."""
from copy import deepcopy
import contextlib
import csv
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from drift_data.quality.rules import evaluate,threshold,logical_findings,finding,CAPABILITIES,spans
from drift_data.quality.run import audit
from drift_data.quality.artifacts import read,validate,_csv
from drift_data.normalization.daily import returns,aligned_pair
from drift_data.normalization.daily_run import derive
from drift_data.normalization.artifacts import read as read_normalization
from drift_data.normalization.run import normalize
from drift_data.storage.store import Store,StorageError,canonical,digest
from drift_data.schemas import ContractError
from test_daily_returns import fixture,ID,DAYS,SESSIONS,REF,effect_for


def scenario(closes=('100','105','108','110','112')):
    bars,prices,effects,instruments=fixture(closes)
    for row in instruments:row['source_refs']=[REF]
    minute=[dict(r,price_method='regular-session-method-v2') for r in prices]
    rows=returns(ID,SESSIONS,prices,effects,instruments)
    tables={'instruments':instruments,'aliases':[],'sessions':deepcopy(SESSIONS),'vendor_bars':bars,'daily_prices':prices,
            'session_prices':minute,'returns':rows,'aligned_pair':aligned_pair(ID,SESSIONS,prices,rows),
            'actions':[],'action_coverage':[]}
    coverage={'requested_start':DAYS[0],'requested_end':DAYS[-1],
              'daily_returns':{'historical_identity_continuity':'verified'},
              'action_normalization':{'transitions':effects,'decisions':[]}}
    selection={'sources':[{'captured_state':{'status':'complete'},'captured_plan':{'selection':'daily'}}]}
    return tables,coverage,selection


def result(t,c,s):return evaluate(ID,t,c,s,'0.25')


class RuleTests(unittest.TestCase):
    def test_clean_declared_interval_excludes_only_one_seed(self):
        t,c,s=scenario();r=result(t,c,s)
        self.assertEqual(r['counts']['XOM']['expected_prices'],5)
        self.assertEqual(r['counts']['XOM']['expected_returns'],4)
        self.assertEqual(r['counts']['XOM']['valid_returns'],4)
        self.assertTrue(all(v['ready'] for v in r['capabilities']['aggregate'].values()))
        self.assertEqual(r['envelopes']['XOM']['declared_returns'],{'start':DAYS[1],'end':DAYS[-1]})
        self.assertEqual({i['severity'] for i in r['issues']},{'info','warning'})

    def test_internal_gap_retains_expected_denominators_and_neighbors(self):
        t,c,s=scenario(('100','105',None,'110','112'));r=result(t,c,s)
        count=r['counts']['XOM'];self.assertEqual((count['expected_returns'],count['valid_returns']),(4,2))
        spans_=r['envelopes']['XOM']['invalid_return_spans']
        self.assertEqual(spans_,[{'start':DAYS[2],'end':DAYS[3],'sessions':2}])
        self.assertFalse(r['capabilities']['aggregate']['aligned_pair_ready']['ready'])
        self.assertEqual(r['envelopes']['pair']['numerically_usable_returns']['spans'],[
            {'start':DAYS[1],'end':DAYS[1],'sessions':1},{'start':DAYS[4],'end':DAYS[4],'sessions':1}])

    def test_minute_gaps_do_not_block_daily_capabilities(self):
        t,c,s=scenario()
        for row in t['session_prices']:row.update(open_valid=False,close_valid=False,reasons=['missing_boundary_minute','missing_bar'],source_refs=[])
        r=result(t,c,s);caps=r['capabilities']['aggregate']
        self.assertTrue(caps['raw_prices_ready']['ready']);self.assertTrue(caps['total_returns_ready']['ready'])
        self.assertTrue(caps['aligned_pair_ready']['ready']);self.assertFalse(caps['regular_session_prices_ready']['ready'])

    def test_unknown_historical_identity_blocks_returns_not_observed_prices(self):
        t,c,s=scenario();c['daily_returns']['historical_identity_continuity']='unverified';r=result(t,c,s)
        self.assertTrue(r['daily_measurements_complete']);self.assertFalse(r['capabilities']['aggregate']['total_returns_ready']['ready'])
        self.assertTrue(r['capabilities']['aggregate']['raw_prices_ready']['ready'])
        self.assertEqual(len([i for i in r['issues'] if i['rule']=='historical_identity_unverified']),2)

    def test_incomplete_acquisition_cannot_get_any_ready_gate(self):
        t,c,s=scenario();s['sources'][0]['captured_state']['status']='incomplete';r=result(t,c,s)
        self.assertTrue(r['daily_measurements_complete'])
        self.assertTrue(all(not x['ready'] for x in r['capabilities']['aggregate'].values()))

    def test_payment_metadata_is_independent_of_supported_cash_return(self):
        t,c,s=scenario();key='a'*64
        event={'instrument_id':'XOM','action_key':key,'effective_date':DAYS[1],'source_refs':[REF]}
        t['actions']=[event];c['action_normalization']['decisions']=[{'instrument_id':'XOM','action_key':key,'reasons':[], 'payment_metadata_ready':False}]
        effect_for(c['action_normalization']['transitions'],DAYS[1]).update(payment_metadata_ready=False)
        r=result(t,c,s)
        self.assertTrue(r['capabilities']['aggregate']['total_returns_ready']['ready'])
        self.assertFalse(r['capabilities']['aggregate']['payment_metadata_ready']['ready'])
        self.assertTrue(r['capabilities']['instruments']['XLE']['payment_metadata_ready']['ready'])

    def test_unsupported_and_uncertain_actions_block_entire_reported_span(self):
        t,c,s=scenario()
        for e in c['action_normalization']['transitions']:
            if e['instrument_id']=='XOM' and e['session_date']>=DAYS[2]:
                e.update(actions_valid=False,reasons=['unresolved_share_continuity'],split_factor=None,cash_per_prior_share=None,payment_metadata_ready=False)
        t['returns']=returns(ID,SESSIONS,t['daily_prices'],c['action_normalization']['transitions'],t['instruments'])
        t['aligned_pair']=aligned_pair(ID,SESSIONS,t['daily_prices'],t['returns'])
        r=result(t,c,s);self.assertFalse(r['capabilities']['instruments']['XOM']['total_returns_ready']['ready'])
        self.assertTrue(r['capabilities']['instruments']['XLE']['total_returns_ready']['ready'])
        self.assertEqual(r['counts']['XOM']['valid_returns'],1)
        item=next(i for i in r['issues'] if i['rule']=='unresolved_share_continuity')
        self.assertEqual((item['interval_start'],item['interval_end']),(DAYS[2],DAYS[-1]))

    def test_zero_volume_and_jumps_are_warnings_without_mutation(self):
        t,c,s=scenario(('100','125','160','161','162'));t['daily_prices'][0]['volume']='0'
        before=deepcopy(t);r=result(t,c,s)
        anomalies=[i for i in r['issues'] if i['rule'] in ('zero_volume','large_total_return')]
        self.assertEqual(len(anomalies),3) # one zero, one >25% jump per leg; exactly 25% is not flagged.
        self.assertTrue(all(i['severity']=='warning' and not i['affected_capabilities'] for i in anomalies))
        self.assertEqual(t,before);self.assertTrue(r['capabilities']['aggregate']['total_returns_ready']['ready'])
        for i in anomalies:self.assertTrue(i['source_refs'])

    def test_content_identity_is_stable_across_locations_and_input_order(self):
        t,c,s=scenario(('100','105',None,'110','112'));a=result(t,c,s)
        for rows in t.values():rows.reverse()
        b=result(t,c,s);self.assertEqual(a,b)
        x=finding('zero_volume','XOM',DAYS[0],DAYS[0],['daily_prices','XOM',DAYS[0]],'review','0',(),[REF],severity='warning')
        changed=dict(REF,snapshot_id='d'*32,partition_id='moved')
        y=finding('zero_volume','XOM',DAYS[0],DAYS[0],['daily_prices','XOM',DAYS[0]],'review','0',(),[changed],severity='warning')
        self.assertEqual(x['issue_id'],y['issue_id']);self.assertEqual(logical_findings([x],ID),logical_findings([y],ID))
        self.assertNotEqual(x['source_refs'],y['source_refs'])

    def test_threshold_contract_and_expected_session_spans(self):
        self.assertEqual(threshold('0.25'),'0.25')
        for value in ('0','-1','NaN','1.1',.25):
            with self.assertRaises(ContractError):threshold(value)
        self.assertEqual(spans([DAYS[0],DAYS[1],DAYS[4]],DAYS),[
            {'start':DAYS[0],'end':DAYS[1],'sessions':2},{'start':DAYS[4],'end':DAYS[4],'sessions':1}])

    def test_convenience_csv_escapes_formula_cells_and_roundtrips_json(self):
        content=_csv(('a','b'),[{'a':'=malicious','b':['ordinary','x,y']}])
        row=next(csv.DictReader(io.StringIO(content.decode())))
        self.assertEqual(row['a'],"'=malicious");self.assertEqual(json.loads(row['b']),['ordinary','x,y'])


class AuditIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import test_actions
        test_actions.ActionIntegrationTests.setUpClass.__func__(cls)
    def setUp(self):
        import test_actions
        test_actions.ActionIntegrationTests.setUp(self)
        self.parent=normalize(self.config,self.acquisition,with_actions=True)['normalization_id']
        self.dataset=derive(self.config,self.parent)['normalization_id'];self.store=Store(self.config.data_root)
    def hashes(self):
        root=self.store.root/'normalizations'
        return {str(p.relative_to(root)):digest(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
    def report(self,summary):return read(self.config,self.store,self.dataset,summary['audit_id'])

    def test_saved_source_audit_reproduces_and_csv_counts_match(self):
        before=self.hashes();calls=len(self.provider.calls)
        with patch('drift_data.provider.auth.resolve_credential',side_effect=AssertionError('credential')):
            a,code=audit(self.config,self.dataset);b,again=audit(self.config,self.dataset)
        self.assertEqual((code,again),(0,0));self.assertEqual(a,b);self.assertTrue(a['artifact_verified'])
        self.assertEqual(before,self.hashes());self.assertEqual(calls,len(self.provider.calls))
        report=self.report(a);n=report['counts']['XOM']['expected_prices']
        self.assertEqual(n,9);self.assertEqual(report['counts']['XOM']['valid_returns'],8)
        self.assertEqual(report['counts']['pair']['valid_returns'],8)
        # The fixture's dividend is on the initial seed, not a valid return.
        self.assertEqual({r['kind'] for r in report['traces']},{'ordinary','invalid_or_seed'})
        directory=self.config.reports_root/self.dataset/a['audit_id']
        with (directory/'issues.csv').open(newline='') as f:rows=list(csv.DictReader(f))
        self.assertEqual({r['issue_id'] for r in rows},{r['issue_id'] for r in report['issues']})
        with (directory/'coverage.csv').open(newline='') as f:counts=list(csv.DictReader(f))
        self.assertEqual(len(counts),3);self.assertEqual(int(counts[0]['expected_returns']),8)
        self.assertFalse(report['dataset_ready']);self.assertTrue(report['daily_measurements_complete'])
        self.assertFalse(report['capabilities']['aggregate']['aligned_pair_ready']['ready'])

    def test_selected_gate_default_and_explicit_gate_have_separate_exit(self):
        a,code=audit(self.config,self.dataset,require_ready='aligned_pair_ready');self.assertEqual(code,5)
        b,code=audit(self.config,self.dataset,require_ready='raw_prices_ready');self.assertEqual(code,0)
        self.assertEqual(a['audit_id'],b['audit_id']);self.assertTrue(b['quality_gate_passed'])
        with self.assertRaises(ContractError):audit(self.config,self.dataset,require_ready='made_up')

    def test_input_corruption_preserves_failure_report_and_prior_report(self):
        good,_=audit(self.config,self.dataset)
        path=self.store.root/'normalizations'/self.dataset/'daily_prices.parquet';path.write_bytes(b'corrupt')
        bad,code=audit(self.config,self.dataset);self.assertEqual(code,6);self.assertFalse(bad['artifact_verified'])
        self.assertNotEqual(good['audit_id'],bad['audit_id'])
        report=self.report(bad);self.assertEqual(report['counts'],{})
        self.assertEqual(report['issues'][0]['rule'],'artifact_integrity_failed')
        self.assertTrue(all(not r['ready'] for r in report['capabilities']['aggregate'].values()))
        self.assertTrue(self.report(good)['artifact_verified'])

    def test_corrupt_raw_page_is_detected_even_when_normalization_is_unchanged(self):
        before=self.hashes();selection=json.loads((self.store.root/'normalizations'/self.dataset/'selection.json').read_bytes())
        snapshot=next(r['snapshot_id'] for r in selection['sources'][0]['partitions'] if r['task']['endpoint']=='day')
        page=next((self.store.root/'raw'/snapshot).rglob('*.json.gz'));page.write_bytes(b'corrupt')
        summary,code=audit(self.config,self.dataset)
        self.assertEqual(code,6);self.assertFalse(summary['artifact_verified']);self.assertEqual(self.hashes(),before)
        self.report(summary)

    def test_resealed_alias_claims_must_still_match_raw_identity_evidence(self):
        from drift_data.normalization.parquet import parquet_rows,parquet_bytes
        from drift_data.storage.store import _seal
        directory=self.store.root/'normalizations'/self.dataset
        rows=parquet_rows('aliases',(directory/'aliases.parquet').read_bytes())
        rows[0]['valid_from']='2026-11-01' # fabricate a wider verified alias interval.
        content=parquet_bytes('aliases',rows);(directory/'aliases.parquet').write_bytes(content)
        manifest=json.loads((directory/'manifest.json').read_bytes());manifest.pop('manifest_hash')
        manifest['file_hashes']['aliases.parquet']=digest(content)
        manifest['logical_hashes']['aliases']=digest(canonical(parquet_rows('aliases',content)))
        manifest=_seal(manifest);(directory/'manifest.json').write_bytes(canonical(manifest))
        with self.store._db() as db:
            db.execute('UPDATE objects SET manifest_hash=? WHERE kind=? AND id=?',(manifest['manifest_hash'],'normalization',self.dataset))
        self.assertEqual(read_normalization(self.store,self.dataset)['kind'],'d7_normalization')
        summary,code=audit(self.config,self.dataset)
        self.assertEqual(code,6);self.assertFalse(summary['artifact_verified']);self.report(summary)

    def test_failure_before_report_rename_does_not_publish_a_success(self):
        with patch('drift_data.quality.artifacts._write',side_effect=OSError('disk full SENTINEL')):
            with self.assertRaises(OSError):audit(self.config,self.dataset)
        with self.store._db() as db:self.assertEqual(db.execute('SELECT count(*) FROM quality_audits').fetchone()[0],0)
        self.assertFalse(any(p.name=='quality.json' for p in self.config.reports_root.glob('*/*/quality.json') if not p.parent.name.startswith('.')))
        self.assertEqual(read_normalization(self.store,self.dataset)['kind'],'d7_normalization')

    def test_concurrent_workers_publish_one_verified_audit(self):
        worker="""
import sys,json
from pathlib import Path
from drift_data.config import Config
from drift_data.quality.run import audit
root=Path(sys.argv[1])
result,code=audit(Config(1,('XOM','XLE'),'USD',root/'data',root/'reports'),sys.argv[2])
print(json.dumps(result));raise SystemExit(code)
"""
        children=[subprocess.Popen([sys.executable,'-c',worker,self.tmp.name,self.dataset],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for _ in range(2)]
        results=[]
        for child in children:
            stdout,stderr=child.communicate(timeout=30);self.assertEqual(child.returncode,0,stderr.decode()[-300:]);results.append(json.loads(stdout))
        self.assertEqual(results[0],results[1]);self.report(results[0])
        with self.store._db() as db:self.assertEqual(db.execute('SELECT count(*) FROM quality_audits').fetchone()[0],1)

    def test_report_tampering_is_rejected_and_parent_stays_readable(self):
        summary,_=audit(self.config,self.dataset);root=self.config.reports_root/self.dataset/summary['audit_id']
        (root/'coverage.csv').write_bytes(b'forged')
        with self.assertRaises(StorageError):self.report(summary)
        self.assertEqual(read_normalization(self.store,self.dataset)['kind'],'d7_normalization')
        with self.assertRaises(StorageError):audit(self.config,self.dataset)

    def test_report_schema_and_verdict_tampering_are_rejected(self):
        summary,_=audit(self.config,self.dataset);report=self.report(summary)
        for change in ('verdict','issue_binding','extra','method','denominator','false_complete'):
            altered=deepcopy(report)
            if change=='verdict':altered['capabilities']['aggregate']['aligned_pair_ready']['ready']=True
            if change=='issue_binding':altered['issues'][0]['audit_id']='f'*64
            if change=='extra':altered['secret']='SENTINEL'
            if change=='method':altered['return_contract']['price_return']='invented formula'
            if change=='denominator':altered['counts']['pair']['expected_returns']=1
            if change=='false_complete':altered['daily_measurements_complete']=False
            with self.assertRaises((StorageError,ContractError)):validate(altered)

    def test_changed_threshold_creates_new_sidecar_without_rewriting_parent(self):
        before=self.hashes();a,_=audit(self.config,self.dataset);b,_=audit(self.config,self.dataset,jump_threshold='0.2')
        self.assertNotEqual(a['audit_id'],b['audit_id']);self.assertEqual(before,self.hashes())
        self.assertEqual(self.report(a)['rule_contract']['jump_threshold'],'0.25')

    def test_move_report_and_store_is_path_independent(self):
        a,_=audit(self.config,self.dataset)
        from drift_data.config import Config
        root=Path(self.tmp.name)/'moved';root.mkdir()
        shutil.copytree(self.config.data_root,root/'data');shutil.copytree(self.config.reports_root,root/'reports')
        moved=Config(1,('XOM','XLE'),'USD',root/'data',root/'reports');b,_=audit(moved,self.dataset)
        self.assertEqual(a,b)

    def test_interrupted_publication_is_not_cataloged_and_cannot_be_read(self):
        from drift_data.quality import artifacts
        rename=os.rename
        def interrupted(*args):rename(*args);raise OSError('SENTINEL')
        with patch.object(artifacts.os,'rename',side_effect=interrupted):
            with self.assertRaises(OSError):audit(self.config,self.dataset)
        directory=next(p for p in (self.config.reports_root/self.dataset).iterdir() if not p.name.startswith('.'))
        with self.assertRaises(StorageError):read(self.config,self.store,self.dataset,directory.name)
        self.assertEqual(read_normalization(self.store,self.dataset)['kind'],'d7_normalization')

    def test_offline_cli_default_gate_exit_and_safe_failures(self):
        from drift_data.cli import main
        config=Path(self.tmp.name)/'config.toml';config.write_text('schema_version=1\n[data]\nsymbols=["XOM","XLE"]\ncurrency="USD"\n[storage]\ndata_root="data"\nreports_root="reports"\n')
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code=main(['audit','--config',str(config),'--dataset',self.dataset,'--require-ready'])
        self.assertEqual(code,5);self.assertEqual(json.loads(output.getvalue())['required_capability'],'aligned_pair_ready')
        with contextlib.redirect_stderr(io.StringIO()) as error:
            code=main(['audit','--config',str(config),'--dataset','../SENTINEL'])
        self.assertEqual(code,6);self.assertEqual(error.getvalue().strip(),'audit_integrity_failed')
        with contextlib.redirect_stderr(io.StringIO()) as error:
            code=main(['audit','--config',str(config),'--dataset',self.dataset,'--jump-threshold','NaN'])
        self.assertEqual(code,2);self.assertNotIn('NaN',error.getvalue())

if __name__=='__main__':unittest.main()
