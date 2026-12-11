"""D9 offline presentation parity, unsafe text, canonical keys and publication."""
from copy import deepcopy
import contextlib
import csv
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest.mock import patch
from drift_data.reporting.run import report,read
from drift_data.reporting.html import safe
from drift_data.quality.run import audit
from drift_data.quality.artifacts import read as read_audit,publish as publish_audit
from drift_data.quality.rules import finding,logical_findings
from drift_data.storage.store import Store,StorageError,digest,canonical


class Document(HTMLParser):
    def __init__(self,text):
        super().__init__();self.tags=[];self.ids=[];self.links=[];self.metrics={};self.verdicts={};self.text=[];self.csp='';self.action_keys=[]
        self.feed(text)
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);self.tags.append((tag,attrs))
        if 'id' in attrs:self.ids.append(attrs['id'])
        if 'data-action-key' in attrs:self.action_keys.append(attrs['data-action-key'])
        if tag=='a':self.links.append(attrs.get('href',''))
        if 'data-metric' in attrs:self.metrics[attrs['data-symbol'],attrs['data-metric']]=json.loads(attrs['data-value'])
        if 'data-capability' in attrs:self.verdicts[attrs['data-scope'],attrs['data-capability']]=(attrs['data-ready']=='true',attrs['data-status'])
        if attrs.get('http-equiv')=='Content-Security-Policy':self.csp=attrs['content']
    def handle_data(self,data):self.text.append(data)


class HtmlReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_quality import AuditIntegrationTests
        AuditIntegrationTests.setUpClass.__func__(cls)
    def setUp(self):
        from test_quality import AuditIntegrationTests
        AuditIntegrationTests.setUp(self)
        summary,code=audit(self.config,self.dataset);self.assertEqual(code,0)
        self.audit_id=summary['audit_id'];self.saved=read_audit(self.config,self.store,self.dataset,self.audit_id)
        self.audit_root=self.config.reports_root/self.dataset/self.audit_id
    def source_hashes(self):
        paths=list(self.audit_root.iterdir())+list((self.store.root/'normalizations'/self.dataset).iterdir())
        return {str(p):digest(p.read_bytes()) for p in paths}
    def build(self,audit_id=None):
        result=report(self.config,self.dataset,audit_id or self.audit_id)
        return result,Path(result['index_path']).read_text()
    def modified_audit(self,change):
        saved=deepcopy(self.saved);change(saved)
        saved['build_inputs']['input_fingerprint']=digest(canonical(saved))
        saved['audit_id']=digest(canonical(saved['build_inputs']))
        for row in saved['issues']:row['audit_id']=saved['audit_id']
        saved['logical_findings_hash']=logical_findings(saved['issues'],self.dataset)
        publish_audit(self.config,self.store,saved)
        return saved['audit_id']

    def test_metrics_verdicts_and_csv_parity_are_saved_values(self):
        result,text=self.build();doc=Document(text)
        self.assertTrue(result['audit_artifact_verified']);self.assertFalse(result['audit_dataset_ready'])
        self.assertEqual(len(doc.metrics),19)
        for (symbol,key),value in doc.metrics.items():self.assertEqual(value,self.saved['counts'][symbol][key])
        with (self.audit_root/'coverage.csv').open(newline='') as stream:
            rows={r['instrument_id']:r for r in csv.DictReader(stream)}
        for (symbol,key),value in doc.metrics.items():self.assertEqual(int(rows[symbol][key]),value)
        self.assertEqual(len(doc.verdicts),15)
        for (symbol,cap),(ready,status) in doc.verdicts.items():
            saved=self.saved['capabilities']['aggregate'][cap] if symbol=='aggregate' else self.saved['capabilities']['instruments'][symbol][cap]
            self.assertEqual((ready,status),(saved['ready'],saved['status']))
        for item in self.saved['issues']:self.assertIn('issue-'+item['issue_id'],doc.ids)
        from drift_data.reporting.evidence import load
        self.assertEqual(set(doc.action_keys),{r['action_key'] for r in load(self.store,self.saved)['actions']})

    def test_no_acquisition_audit_or_return_recomputation(self):
        with patch('drift_data.quality.run.audit',side_effect=AssertionError('audit rerun')), \
             patch('drift_data.normalization.daily.returns',side_effect=AssertionError('return recompute')), \
             patch('drift_data.provider.auth.resolve_credential',side_effect=AssertionError('credential')), \
             patch('drift_data.provider.http.HTTPSAdapter.send',side_effect=AssertionError('network')):
            result,_=self.build()
        self.assertEqual(result['network_requests'],0)

    def test_repeated_bytes_and_parent_audit_inventory_are_immutable(self):
        before=self.source_hashes();a,text=self.build();b,again=self.build()
        self.assertEqual((a,text),(b,again));self.assertEqual(before,self.source_hashes())
        read_audit(self.config,self.store,self.dataset,self.audit_id)
        self.assertEqual(set(p.name for p in self.audit_root.iterdir()),{'manifest.json','quality.json','issues.csv','coverage.csv'})
        self.assertIn('/renderings/',a['index_path'])

    def test_static_html_has_only_bound_local_links_and_csp(self):
        result,text=self.build();doc=Document(text)
        self.assertEqual(len(doc.ids),len(set(doc.ids)))
        for href in doc.links:
            if href.startswith('#'):self.assertIn(href[1:],doc.ids)
            else:
                self.assertFalse(':' in href);self.assertTrue((Path(result['index_path']).parent/href).resolve().is_file())
        self.assertFalse(any(tag in {'script','iframe','img','object','embed','link','form'} for tag,_ in doc.tags))
        self.assertFalse(any(name.lower().startswith('on') for _,attrs in doc.tags for name in attrs))
        self.assertIn("default-src 'none'",doc.csp);self.assertIn("style-src 'sha256-",doc.csp)
        self.assertNotIn(self.tmp.name,text)
        self.assertIn('No valid cash-event trace was available',text)

    def test_untrusted_text_is_escaped_and_credentials_paths_are_redacted(self):
        attack='</pre><img src=x onerror=alert(1)><script>evil()</script> & "quoted" POLYGON_API_KEY=SENTINEL_KEY Bearer SENTINEL_AUTH /Users/alice/.config/drift/github-app/private.pem'
        def change(saved):
            row=next(r for r in saved['issues'] if r['severity']=='warning');row['expected']=attack
            row['issue_id']=finding(row['rule'],row['instrument_id'],row['interval_start'],row['interval_end'],row['entity_key'],row['expected'],row['actual'],row['affected_capabilities'],row['source_refs'],row['severity'])['issue_id']
        malicious=self.modified_audit(change);_,text=self.build(malicious);doc=Document(text)
        self.assertFalse(any(tag in {'img','script'} for tag,_ in doc.tags));self.assertIn('&lt;script&gt;evil()',text)
        for value in ('SENTINEL_KEY','SENTINEL_AUTH','/Users/alice/','private.pem'):self.assertNotIn(value,text)
        self.assertIn('[REDACTED',text);self.assertIn('"quoted"',''.join(doc.text))
        self.assertEqual(safe({'api_key':'SENTINEL','current_price_key':['ordinary']}),{'api_key':'[REDACTED]','current_price_key':['ordinary']})

    def test_changed_audited_table_fails_without_replacing_existing_html(self):
        result,text=self.build();path=self.store.root/'normalizations'/self.dataset/'actions.parquet';path.write_bytes(b'corrupt')
        with self.assertRaises(StorageError):report(self.config,self.dataset,self.audit_id)
        self.assertEqual(Path(result['index_path']).read_text(),text)
        read(self.config,self.store,self.dataset,self.audit_id,result['render_id'])

    def test_trace_must_match_actual_canonical_price_key(self):
        forged=self.modified_audit(lambda r:r['traces'][0]['current_price'].update(close='999'))
        with self.assertRaises(StorageError):self.build(forged)

    def test_saved_counts_must_match_canonical_flags(self):
        forged=self.modified_audit(lambda r:r['counts']['XOM'].update(regular_opens=1))
        with self.assertRaises(StorageError):self.build(forged)

    def test_corrupt_audit_is_not_reported_as_success(self):
        (self.audit_root/'issues.csv').write_text('corrupt')
        with self.assertRaises(StorageError):self.build()
        self.assertFalse((self.config.reports_root/self.dataset/'renderings').exists())

    def test_saved_failure_audit_renders_without_market_tables(self):
        (self.store.root/'normalizations'/self.dataset/'daily_prices.parquet').write_bytes(b'bad')
        failed,code_=audit(self.config,self.dataset);self.assertEqual(code_,6)
        with patch('drift_data.reporting.evidence.parquet_rows',side_effect=AssertionError('market read')):
            result,text=self.build(failed['audit_id'])
        self.assertFalse(result['audit_artifact_verified']);self.assertIn('Saved audit verification failed',text)
        self.assertIn('No trusted coverage counts',text);self.assertIn('all readiness gates are blocked',text.lower())
        self.assertEqual(Document(text).metrics,{})

    def test_changed_html_or_manifest_is_rejected_without_overwrite(self):
        result,_=self.build();path=Path(result['index_path']);path.write_text('changed')
        with self.assertRaises(StorageError):read(self.config,self.store,self.dataset,self.audit_id,result['render_id'])
        with self.assertRaises(StorageError):self.build()
        self.assertEqual(path.read_text(),'changed')

    def test_disk_failure_leaves_no_completed_render(self):
        with patch('drift_data.reporting.run._write',side_effect=OSError('SENTINEL disk full')):
            with self.assertRaises(OSError):self.build()
        root=self.config.reports_root/self.dataset/'renderings'/self.audit_id
        self.assertFalse(any(p.is_dir() and not p.name.startswith('.') for p in root.iterdir()))
        read_audit(self.config,self.store,self.dataset,self.audit_id)

    def test_after_rename_interruption_leaves_a_complete_reusable_manifest(self):
        from drift_data.reporting import run
        original=os.rename
        def interrupted(*args):original(*args);raise OSError('SENTINEL interruption')
        with patch.object(run.os,'rename',side_effect=interrupted):
            with self.assertRaises(OSError):self.build()
        result,_=self.build();read(self.config,self.store,self.dataset,self.audit_id,result['render_id'])
        self.assertEqual(len(list((self.config.reports_root/self.dataset/'renderings'/self.audit_id).iterdir())),1)

    def test_concurrent_workers_publish_one_identical_render(self):
        worker='''
from pathlib import Path
import sys,json
from drift_data.config import Config
from drift_data.reporting.run import report
root=Path(sys.argv[1])
print(json.dumps(report(Config(1,('XOM','XLE'),'USD',root/'data',root/'reports'),sys.argv[2],sys.argv[3])))
'''
        children=[subprocess.Popen([sys.executable,'-c',worker,self.tmp.name,self.dataset,self.audit_id],stdout=subprocess.PIPE,stderr=subprocess.PIPE) for _ in range(2)]
        rows=[]
        for child in children:
            stdout,stderr=child.communicate(timeout=30);self.assertEqual(child.returncode,0,stderr.decode()[-300:]);rows.append(json.loads(stdout))
        self.assertEqual(rows[0],rows[1]);self.assertEqual(len(list((self.config.reports_root/self.dataset/'renderings'/self.audit_id).iterdir())),1)

    def test_store_and_report_move_preserves_bytes_and_render_identity(self):
        a,text=self.build()
        from drift_data.config import Config
        root=Path(self.tmp.name)/'relocated';root.mkdir()
        shutil.copytree(self.config.data_root,root/'data');shutil.copytree(self.config.reports_root,root/'reports')
        config=Config(1,('XOM','XLE'),'USD',root/'data',root/'reports');b=report(config,self.dataset,self.audit_id)
        self.assertEqual(a['render_id'],b['render_id']);self.assertEqual(text,Path(b['index_path']).read_text())
        self.assertNotEqual(a['index_path'],b['index_path'])

    def test_symlinked_output_or_audit_file_is_rejected(self):
        result,_=self.build();path=Path(result['index_path']);path.unlink();path.symlink_to(self.audit_root/'quality.json')
        with self.assertRaises(StorageError):self.build()
        path=self.audit_root/'manifest.json';original=path.read_bytes();path.unlink();other=Path(self.tmp.name)/'manifest-copy.json';other.write_bytes(original);path.symlink_to(other)
        with self.assertRaises(StorageError):self.build()

    def test_cli_success_failure_is_separate_from_audit_status(self):
        from drift_data.cli import main
        config=Path(self.tmp.name)/'config.toml';config.write_text('schema_version=1\n[data]\nsymbols=["XOM","XLE"]\ncurrency="USD"\n[storage]\ndata_root="data"\nreports_root="reports"\n')
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code_=main(['report','--config',str(config),'--dataset',self.dataset,'--audit',self.audit_id])
        self.assertEqual(code_,0);self.assertFalse(json.loads(output.getvalue())['audit_dataset_ready'])
        with patch('drift_data.reporting.run.render',side_effect=ValueError('SENTINEL secret')):
            with contextlib.redirect_stderr(io.StringIO()) as error:
                code_=main(['report','--config',str(config),'--dataset',self.dataset,'--audit',self.audit_id])
        self.assertEqual(code_,6);self.assertEqual(error.getvalue().strip(),'report_integrity_failed')
        read_audit(self.config,self.store,self.dataset,self.audit_id)
        with contextlib.redirect_stderr(io.StringIO()) as error:
            code_=main(['report','--config',str(config),'--dataset',self.dataset,'--audit','../SENTINEL'])
        self.assertEqual(code_,6);self.assertNotIn('SENTINEL',error.getvalue())

if __name__=='__main__':unittest.main()
