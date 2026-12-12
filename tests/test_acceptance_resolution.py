"""Pilot evidence resolutions preserve old findings and reject unsupported shortcuts."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from drift_data import acceptance as a
from drift_data.storage.store import Store,StorageError,canonical,digest,_seal
from drift_data.provider.auth import Credential
from drift_data.provider.transport import Transport,Policy
from drift_data.quality.run import audit
import test_acquisition
import test_quality
import test_transport as fixtures


class ResolutionUnitTests(unittest.TestCase):
    def journal_case(self):
        sources=[];outcomes=[]
        for symbol in ('XOM','XLE'):
            task={'id':symbol,'endpoint':'day','symbol':symbol,'start':'2026-12-01','end':'2026-12-08','sessions':[1,2]}
            record={'task':task,'status':'quarantined','failure':None,'snapshot_id':'a'*32,
                'original_diagnostic':{'errors':['unexpected_daily_session','unexpected_daily_timestamp']}}
            if not sources:sources=[{'acquisition_id':'primary','captured_state':{'status':'incomplete'},'partitions':[]}]
            sources[0]['partitions'].append(record)
            outcomes.append({'acquisition_id':'primary','partition_id':symbol,'status':'included','reasons':[],
                             'included_rows':2,'exact_duplicates':0})
        return {'partitions':outcomes},{'primary_acquisition':'primary','sources':sources}

    def test_only_the_exact_legacy_timestamp_failures_can_be_disposed(self):
        c,s=self.journal_case();original=deepcopy((c,s))
        self.assertEqual(len(a.journal(c,s)),2);self.assertEqual((c,s),original)
        for mutate in ('missing','reason','unrelated','denied','duplicate'):
            c,s=self.journal_case()
            if mutate=='missing':c['partitions'][0]['included_rows']=1
            if mutate=='reason':c['partitions'][0]['reasons']=['invalid_price']
            if mutate=='unrelated':s['sources'][0]['partitions'][0]['original_diagnostic']['errors'].append('invalid_ohlc')
            if mutate=='denied':s['sources'][0]['partitions'][0]['status']='denied'
            if mutate=='duplicate':c['partitions'][0]['exact_duplicates']=1
            with self.assertRaises(StorageError):a.journal(c,s)

    def test_unrelated_gate_is_not_cleared_and_html_is_escaped(self):
        base={'capabilities':{'aggregate':{'daily':{'blocker_ids':['legacy'],'ready':False,'status':'partial'},
             'minute':{'blocker_ids':['legacy','missing'],'ready':False,'status':'partial'}},'instruments':{}}}
        result=a.verdicts(base,{'legacy'})
        self.assertTrue(result['aggregate']['daily']['ready']);self.assertFalse(result['aggregate']['minute']['ready'])
        self.assertEqual(base['capabilities']['aggregate']['daily']['blocker_ids'],['legacy'])
        values={k:'<script>alert(1)</script>' for k in ('dataset_id','base_audit_id','review_status','daily_candidate_ready','real_data_accepted','resolved_findings','remaining_findings','effective_capabilities','limitations')}
        self.assertNotIn(b'<script>',a.render(values))


class ResolutionIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.case=test_quality.AuditIntegrationTests('test_saved_source_audit_reproduces_and_csv_counts_match')
        original=test_acquisition.Provider
        def factory(calendar,mutate=None):
            def enrich(endpoint,body):
                if mutate:mutate(endpoint,body)
                if endpoint=='identity':body['results'].update(cik='123',share_class_figi='SYNTHETIC-SHARE')
            return original(calendar,enrich)
        with patch('test_acquisition.Provider',side_effect=factory):
            self.case.setUpClass();self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.config=self.case.config;self.store=Store(self.config.data_root)
        summary,_=audit(self.config,self.case.dataset);self.audit=summary['audit_id']
        _,_,tables,coverage,*_=a.load(self.config,self.case.dataset,self.audit)
        self.root=self.config.data_root.parent;self.docs=self.root/'documents';self.docs.mkdir()
        body=b'synthetic reviewed primary evidence';(self.docs/'source.html').write_bytes(body)
        documents=[{'id':'xom-successor','file':'source.html','url':'https://example.invalid/primary','sha256':digest(body)}]
        (self.docs/'sources.json').write_bytes(canonical(documents))
        refs=[];results=[]
        for symbol in ('XOM','XLE'):
            for day in (coverage['requested_start'],coverage['requested_end']):
                raw={'ticker':symbol,'active':True,'type':'CS' if symbol=='XOM' else 'ETF',
                    'currency_name':'usd','primary_exchange':'XNYS' if symbol=='XOM' else 'ARCX',
                    'locale':'us','market':'stocks','list_date':'1960-01-01','cik':'123',
                    'composite_figi':'SYNTHETIC','share_class_figi':'SYNTHETIC-SHARE'}
                desc={'version':'historical-reference-resolution-v1','symbol':symbol,'date':day,'host':'api.polygon.io'}
                cfg=digest(canonical(desc));snap=self.store.begin_snapshot(cfg,['identity'])
                transport=Transport(Credential(fixtures.SECRET),online=True,policy=Policy(max_attempts=1),
                    adapter=fixtures.FakeAdapter([fixtures.response({'status':'OK','results':raw})]))
                self.store.acquire_partition(snap,cfg,'identity',transport,f'https://api.polygon.io/v3/reference/tickers/{symbol}?date={day}',online=True)
                mh=self.store.publish_snapshot(snap,cfg)
                fields={k:raw[k] for k in ('ticker','active','type','currency_name','primary_exchange','list_date','cik','composite_figi','share_class_figi')}
                results.append({**desc,'config_hash':cfg,'snapshot_id':snap,'snapshot_hash':mh,'status':'complete','fields':fields})
                refs.append({'symbol':symbol,'date':day,'fields_hash':digest(canonical(fields))})
        self.receipt=self.root/'receipt.json';self.receipt.write_bytes(canonical(_seal({'version':1,'purpose':'identity-resolution-v1','results':results})))
        day=next(r['session_date'] for r in tables['returns'] if r['instrument_id']=='XOM' and r['valid'] and not r['action_keys'])
        self.approved={'version':'synthetic-reviewed-policy','start':coverage['requested_start'],'end':coverage['requested_end'],
            'documents':documents,'references':refs,'limitations':['synthetic; no universal continuity claim'],
            'bridge':{'symbol':'XOM','successor_trading_date':day,'shares_after_per_before':'1','cash_per_before_share':'0'}}

    def run_resolution(self):
        with patch.object(a,'policy',return_value=self.approved),patch('drift_data.provider.auth.resolve_credential',side_effect=AssertionError('credential')):
            return a.resolve(self.config,self.case.dataset,self.audit,[self.receipt],self.docs)

    def test_repeated_candidate_has_bound_proofs_preserves_parents_and_is_not_owner_acceptance(self):
        parent=self.case.hashes();audit_bytes=(self.config.reports_root/self.case.dataset/self.audit/'quality.json').read_bytes()
        first,code=self.run_resolution();second,again=self.run_resolution()
        self.assertEqual((code,again),(0,0));self.assertEqual(first,second)
        self.assertTrue(first['daily_candidate_ready']);self.assertFalse(first['real_data_accepted'])
        self.assertEqual({x['rule'] for x in first['resolved_findings']},{'historical_identity_unverified'})
        self.assertEqual(parent,self.case.hashes());self.assertEqual(audit_bytes,(self.config.reports_root/self.case.dataset/self.audit/'quality.json').read_bytes())
        result=Path(first['path'])/'acceptance.json';result.write_text('tampered')
        with self.assertRaises(StorageError):self.run_resolution()

    def test_missing_tampered_or_wrong_date_evidence_is_rejected(self):
        original=(self.docs/'source.html').read_bytes();(self.docs/'source.html').write_text('replaced')
        with self.assertRaises(StorageError):self.run_resolution()
        (self.docs/'source.html').write_bytes(original)
        data=json.loads(self.receipt.read_bytes());data['results'][0]['date']='2026-01-01';data.pop('manifest_hash')
        self.receipt.write_bytes(canonical(_seal(data)))
        with self.assertRaises(StorageError):self.run_resolution()

    def test_unsupported_share_exchange_does_not_get_a_resolution(self):
        self.approved['bridge']['shares_after_per_before']='2'
        with self.assertRaises(StorageError):self.run_resolution()
