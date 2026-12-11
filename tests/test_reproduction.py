"""D10 raw-to-quality replay, revisions, relocation and closed failure paths."""
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch
from drift_data.reproduction.run import reproduce,diff,load,rebuild
from drift_data.reproduction.bundle import export_bundle,replay,verify
from drift_data.reproduction import logical
from drift_data.quality.run import audit
from drift_data.storage.store import StorageError,digest,canonical,_seal


class ReproductionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_quality import AuditIntegrationTests
        AuditIntegrationTests.setUpClass.__func__(cls)
    def setUp(self):
        from test_quality import AuditIntegrationTests
        AuditIntegrationTests.setUp(self)
        summary,_=audit(self.config,self.dataset);self.audit_id=summary['audit_id']
        self.root=Path(self.tmp.name)
        self.project=Path(__file__).resolve().parents[1]
    def original_hashes(self):
        return {str(p.relative_to(self.root)):digest(p.read_bytes()) for root in
                (self.store.root/'raw',self.store.root/'normalizations',self.config.reports_root/self.dataset/self.audit_id)
                for p in root.rglob('*') if p.is_file()}
    def export(self):
        return export_bundle(self.config,self.dataset,self.root/'bundle',audit_id=self.audit_id,source_root=self.project)

    def test_two_fresh_rebuilds_match_saved_tables_and_audit_without_network(self):
        before=self.original_hashes();calls=len(self.provider.calls)
        with patch('drift_data.provider.auth.resolve_credential',side_effect=AssertionError('credential')), \
             patch('drift_data.provider.http.HTTPSAdapter.send',side_effect=AssertionError('HTTP')):
            a,code=reproduce(self.config,self.dataset,self.audit_id)
            b,again=reproduce(self.config,self.dataset,self.audit_id)
        self.assertEqual((code,again),(0,0));self.assertEqual(a,b)
        self.assertTrue(a['quality_equal']);self.assertTrue(a['coverage_equal']);self.assertTrue(a['saved_audit_compared'])
        self.assertTrue(all(v['logical_equal'] and v['physical_equal'] for v in a['tables'].values()))
        self.assertFalse(a['dataset_ready']);self.assertEqual(a['network_requests'],0)
        self.assertEqual(before,self.original_hashes());self.assertEqual(calls,len(self.provider.calls))

    def test_default_audit_is_explicitly_not_a_saved_audit_comparison(self):
        result,code=reproduce(self.config,self.dataset)
        self.assertEqual(code,0);self.assertFalse(result['saved_audit_compared']);self.assertIsNone(result['selected_audit_id'])

    def test_missing_raw_input_has_no_credential_or_fetch_fallback(self):
        raw=next((self.store.root/'raw').rglob('*.json.gz'));raw.unlink()
        with patch('drift_data.acquisition.fetch.fetch',side_effect=AssertionError('fetch')), \
             patch('drift_data.provider.auth.resolve_credential',side_effect=AssertionError('credential')):
            with self.assertRaises((StorageError,OSError)):reproduce(self.config,self.dataset,self.audit_id)
        self.assertFalse((self.config.reports_root/self.dataset/'reproductions').exists())

    def test_tampered_table_and_audit_are_rejected(self):
        path=self.store.root/'normalizations'/self.dataset/'returns.parquet';original=path.read_bytes();path.write_bytes(b'bad')
        with self.assertRaises(StorageError):reproduce(self.config,self.dataset,self.audit_id)
        path.write_bytes(original)
        (self.config.reports_root/self.dataset/self.audit_id/'issues.csv').write_bytes(b'bad')
        with self.assertRaises(StorageError):reproduce(self.config,self.dataset,self.audit_id)

    def test_semantic_rebuild_mismatch_is_recorded_with_integrity_exit(self):
        original=rebuild
        def changed(*args):
            tables,coverage,content=original(*args)
            tables['daily_prices'][0]['open']='10.25'
            return tables,coverage,content
        with patch('drift_data.reproduction.run.rebuild',side_effect=changed):
            result,code=reproduce(self.config,self.dataset,self.audit_id)
        self.assertEqual(code,6);self.assertFalse(result['matched'])
        self.assertFalse(result['tables']['daily_prices']['logical_equal'])
        self.assertTrue(Path(result['result_path']).is_file())

    def test_physical_encoding_difference_is_separate_from_logical_mismatch(self):
        original=rebuild
        def encoding(*args):
            tables,coverage,content=original(*args)
            import pyarrow as pa
            import pyarrow.parquet as pq
            sink=pa.BufferOutputStream();pq.write_table(pq.read_table(pa.BufferReader(content['returns.parquet'])),sink,compression='snappy')
            content['returns.parquet']=sink.getvalue().to_pybytes()
            return tables,coverage,content
        with patch('drift_data.reproduction.run.rebuild',side_effect=encoding):
            result,code=reproduce(self.config,self.dataset,self.audit_id)
        self.assertEqual(code,0);self.assertTrue(result['tables']['returns']['logical_equal'])
        self.assertFalse(result['tables']['returns']['physical_equal'])

    def test_portable_bundle_replay_uses_frozen_inputs_and_minimal_catalog(self):
        before=self.original_hashes();bundle=self.export()
        self.assertEqual(verify(Path(bundle['bundle_path']))['bundle_id'],bundle['bundle_id'])
        with patch('drift_data.provider.auth.resolve_credential',side_effect=AssertionError('credential')), \
             patch('drift_data.provider.http.HTTPSAdapter.send',side_effect=AssertionError('HTTP')):
            result=replay(self.root/'bundle',self.root/'another-root')
        self.assertTrue(result['matched']);self.assertEqual(before,self.original_hashes())
        from drift_data.config import load_config
        config=load_config(self.root/'another-root'/'config.toml')
        replayed,code=reproduce(config,self.dataset,self.audit_id)
        native,_=reproduce(self.config,self.dataset,self.audit_id)
        self.assertEqual(code,0);self.assertEqual(native['reproduction_id'],replayed['reproduction_id'])
        self.assertFalse((config.data_root/'acquisitions').exists())
        self.assertFalse((config.data_root/'normalizations'/self.parent).exists())
        self.assertTrue((self.root/'bundle/source/requirements.lock').is_file())
        self.assertFalse(any(p.suffix=='.pem' or p.name.startswith('.env') or p.name=='catalog.sqlite3' for p in (self.root/'bundle').rglob('*')))

    def test_bundle_extra_missing_tampered_files_and_source_mismatch_fail_closed(self):
        self.export();root=self.root/'bundle';path=root/'config.toml';value=path.read_bytes()
        path.write_bytes(b'bad')
        with self.assertRaises(StorageError):replay(root,self.root/'bad-output')
        path.write_bytes(value);path.rename(root/'missing')
        with self.assertRaises(StorageError):verify(root)
        (root/'missing').rename(path)
        extra=root/'secret.pem';extra.write_text('must not be consumed')
        with self.assertRaises(StorageError):verify(root)
        extra.unlink()
        with patch('drift_data.reproduction.bundle.environment',return_value={'source_tree_hash':'f'*64}):
            with self.assertRaises(StorageError):replay(root,self.root/'wrong-source')
        self.assertFalse((self.root/'bad-output').exists());self.assertFalse((self.root/'wrong-source').exists())

    def test_symlinks_in_source_bundle_and_output_are_rejected(self):
        path=self.store.root/'normalizations'/self.dataset/'coverage.json';copy=self.root/'coverage';path.rename(copy);path.symlink_to(copy)
        with self.assertRaises(StorageError):reproduce(self.config,self.dataset)
        path.unlink();copy.rename(path);self.export()
        alias=self.root/'alias';alias.symlink_to(self.root/'bundle',target_is_directory=True)
        with self.assertRaises(StorageError):replay(alias,self.root/'out')
        destination=self.root/'destination';destination.symlink_to(self.root/'real',target_is_directory=True)
        with self.assertRaises(StorageError):replay(self.root/'bundle',destination)

    def test_export_and_replay_refuse_overwrite_and_preserve_bundle(self):
        self.export();original=(self.root/'bundle/manifest.json').read_bytes()
        with self.assertRaises(StorageError):self.export()
        output=self.root/'occupied';output.mkdir();(output/'keep').write_text('preserve')
        with self.assertRaises(StorageError):replay(self.root/'bundle',output)
        self.assertEqual((output/'keep').read_text(),'preserve');self.assertEqual((self.root/'bundle/manifest.json').read_bytes(),original)
        nested=self.store.root/'normalizations'/self.dataset/'nested-replay'
        with self.assertRaises(StorageError):replay(self.root/'bundle',nested)
        self.assertFalse(nested.exists())

    def test_interrupted_export_and_failed_replay_publish_no_destination(self):
        with patch('drift_data.reproduction.bundle._write',side_effect=OSError('SENTINEL')):
            with self.assertRaises(OSError):self.export()
        self.assertFalse((self.root/'bundle').exists())
        self.export()
        with patch('drift_data.reproduction.bundle.reproduce',return_value=({},6)):
            with self.assertRaises(StorageError):replay(self.root/'bundle',self.root/'out')
        self.assertFalse((self.root/'out').exists())

    def test_existing_reproduction_tampering_is_not_overwritten(self):
        result,_=reproduce(self.config,self.dataset,self.audit_id)
        path=Path(result['result_path']);path.write_bytes(b'bad')
        with self.assertRaises(StorageError):reproduce(self.config,self.dataset,self.audit_id)
        self.assertEqual(path.read_bytes(),b'bad')

    def test_refresh_diff_reports_price_action_and_coverage_changes_and_old_replays(self):
        from drift_data.acquisition.fetch import fetch
        from drift_data.normalization.run import normalize
        from drift_data.normalization.daily_run import derive
        from drift_data.provider.auth import Credential
        import test_transport as fixtures
        from test_acquisition import Provider
        state=json.loads((self.store.root/'acquisitions'/self.acquisition/'state.json').read_bytes())
        def mutate(endpoint,body):
            if endpoint=='day':
                body['results'][1]['c']=11.5
                body['results'].pop(2)
                body['resultsCount']=body['queryCount']=len(body['results'])
            if endpoint=='dividends':
                for row in body['results']:row.update(currency='USD',distribution_type='recurring',id='synthetic-'+row['ticker'],cash_amount=2)
        clock=fixtures.FakeTime();provider=Provider(self.calendar,mutate)
        fresh=fetch(self.config,refresh=self.acquisition,online=True,credential=Credential(fixtures.SECRET),adapter=provider,clock=clock.clock,sleep=clock.sleep)
        parent=normalize(self.config,fresh['acquisition_id'],with_actions=True)['normalization_id']
        new=derive(self.config,parent)['normalization_id'];before=self.original_hashes()
        result=diff(self.config,self.dataset,new)
        self.assertGreater(result['changed_records']['daily_prices'],0)
        self.assertGreater(result['changed_records']['actions'],0)
        self.assertTrue(result['coverage_changed'])
        detail=json.loads(Path(result['result_path']).read_bytes())
        self.assertTrue(any(r['change']=='modified' for r in detail['tables']['actions']['records']))
        self.assertEqual(before,self.original_hashes())
        self.assertEqual(reproduce(self.config,self.dataset,self.audit_id)[1],0)
        self.assertEqual(reproduce(self.config,new)[1],0)

    def test_identical_revision_diff_is_empty_and_ids_are_input_only(self):
        result=diff(self.config,self.dataset,self.dataset)
        self.assertFalse(any(result['changed_records'].values()));self.assertFalse(result['coverage_changed']);self.assertFalse(result['quality_changed'])
        a,_=reproduce(self.config,self.dataset,self.audit_id)
        manifest=json.loads((Path(a['result_path']).parent/'manifest.json').read_bytes())
        self.assertEqual(digest(canonical(manifest['build_inputs'])),a['reproduction_id'])
        self.assertNotIn('file_hashes',manifest['build_inputs'])
        self.assertNotIn('result_path',manifest['build_inputs'])

    def test_catalog_symlink_and_corrupt_raw_bytes_fail_before_replay(self):
        catalog=self.store.root/'catalog.sqlite3';copy=self.root/'catalog-copy'
        catalog.rename(copy);catalog.symlink_to(copy)
        with self.assertRaises(StorageError):reproduce(self.config,self.dataset)
        catalog.unlink();copy.rename(catalog)
        raw=next((self.store.root/'raw').rglob('*.json.gz'));raw.write_bytes(b'forged')
        with self.assertRaises(StorageError):reproduce(self.config,self.dataset)

    def test_bundle_resealed_traversal_and_wrong_dependency_lock_are_rejected(self):
        self.export();root=self.root/'bundle';manifest=json.loads((root/'manifest.json').read_bytes())
        manifest.pop('manifest_hash');manifest['build_inputs']['file_hashes']['../escape']='f'*64
        manifest['bundle_id']=digest(canonical(manifest['build_inputs']))
        (root/'manifest.json').write_bytes(canonical(_seal(manifest)))
        with self.assertRaises(StorageError):verify(root)
        with patch('drift_data.reproduction.bundle.version',return_value='0'):
            with self.assertRaises(StorageError):export_bundle(self.config,self.dataset,self.root/'bad-lock',source_root=self.project)
        self.assertFalse((self.root/'bad-lock').exists())
        from importlib.metadata import PackageNotFoundError
        with patch('drift_data.reproduction.bundle.version',side_effect=PackageNotFoundError('missing')):
            with self.assertRaises(StorageError):export_bundle(self.config,self.dataset,self.root/'missing-dependency',source_root=self.project)
        with self.assertRaises(StorageError):export_bundle(self.config,self.dataset,self.store.root/'nested-export',source_root=self.project)
        self.assertFalse((self.store.root/'nested-export').exists())

    def test_cli_integrity_errors_are_allowlisted_and_safe(self):
        from drift_data.cli import main
        config=self.root/'config.toml'
        from drift_data.reproduction.bundle import CONFIG
        config.write_bytes(CONFIG)
        for command in (['reproduce','--config',str(config),'--dataset','../SENTINEL'],
                        ['diff','--config',str(config),'--old',self.dataset,'--new','f'*64],
                        ['replay','--bundle',str(self.root/'missing'),'--output',str(self.root/'out')]):
            with contextlib.redirect_stderr(io.StringIO()) as error:
                code=main(command)
            self.assertEqual(code,6);self.assertEqual(error.getvalue().strip(),command[0]+'_integrity_failed')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=main(['reproduce','--config',str(config),'--dataset',self.dataset,'--audit',self.audit_id])
        self.assertEqual(code,0);self.assertTrue(json.loads(out.getvalue())['matched'])


class LogicalTests(unittest.TestCase):
    def test_clocks_and_location_are_excluded_but_content_hash_provenance_remains(self):
        original={'dataset_id':'a'*64,'snapshot_id':'b'*32,'retrieved_at':'now','price':'1.20',
                  'source_refs':[{'snapshot_id':'c'*32,'partition_id':'fetch','page_index':1,'json_pointer':'/results/0','content_hash':'d'*64}]}
        moved=deepcopy(original);moved.update(dataset_id='f'*64,snapshot_id='e'*32,retrieved_at='later');moved['source_refs'][0]['snapshot_id']='a'*32
        self.assertEqual(logical.table_hash([original]),logical.table_hash([moved]))
        moved['source_refs'][0]['content_hash']='e'*64
        self.assertNotEqual(logical.table_hash([original]),logical.table_hash([moved]))
        self.assertEqual(logical.rows([original],lineage=False),logical.rows([moved],lineage=False))

    def test_conflicting_action_ids_remain_visible_as_separate_records(self):
        records=[{'dataset_id':'a'*64,'instrument_id':'XOM','event_type':'cash_distribution',
                  'provider_event_id':'duplicate','action_key':key,'cash_amount':cash}
                 for key,cash in [('b'*64,'1'),('c'*64,'2')]]
        result=logical.changes('actions',[],records)
        self.assertEqual(len(result['records']),2)

    def test_decimal_changes_are_exact_not_tolerance_or_float_comparisons(self):
        self.assertNotEqual(logical.table_hash([{'close':'10.000000000001'}]),logical.table_hash([{'close':'10.000000000002'}]))
        self.assertEqual(logical.table_hash([{'close':'10'},{'close':'20'}]),logical.table_hash([{'close':'20'},{'close':'10'}]))

if __name__=='__main__':unittest.main()
