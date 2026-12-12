"""D12 acceptance never converts successful replay into a readiness waiver."""
import importlib.util
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch
from drift_data.quality.run import audit
from drift_data.reproduction.bundle import export_bundle
from drift_data.storage.store import StorageError
import test_quality

spec=importlib.util.spec_from_file_location('foundation_verify',Path(__file__).resolve().parents[1]/'scripts/foundation_verify.py')
foundation=importlib.util.module_from_spec(spec);spec.loader.exec_module(foundation)


class FoundationAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.case=test_quality.AuditIntegrationTests('test_saved_source_audit_reproduces_and_csv_counts_match')
        self.case.setUpClass();self.case.setUp();self.addCleanup(self.case.doCleanups)
        self.summary,_=audit(self.case.config,self.case.dataset)
        self.temporary=tempfile.TemporaryDirectory();self.addCleanup(self.temporary.cleanup)
        self.bundle=Path(self.temporary.name)/'bundle'
        export_bundle(self.case.config,self.case.dataset,self.bundle,
            audit_id=self.summary['audit_id'],source_root=Path(__file__).resolve().parents[1])

    def test_complete_replay_preserves_blockers_and_inputs(self):
        result=foundation.verify(self.case.config,self.case.dataset,self.summary['audit_id'],self.bundle)
        self.assertTrue(result['portable_replay_matched'])
        self.assertFalse(result['engineering_complete']);self.assertFalse(result['real_data_accepted'])
        self.assertEqual(result['network_requests'],0)
        self.assertGreater(result['existing_files_unchanged'],0)
        self.assertIn('historical_identity_unverified',result['issue_rules'])

    def test_unrelated_bundle_is_rejected_before_reproduction(self):
        with patch.object(foundation,'reproduce') as rebuild:
            with self.assertRaises(StorageError):foundation.verify(self.case.config,'0'*64,self.summary['audit_id'],self.bundle)
        rebuild.assert_not_called()

    def test_guard_blocks_network_and_changed_existing_evidence(self):
        def attempt(*args):socket.create_connection(('example.com',443))
        with patch.object(foundation,'reproduce',side_effect=attempt):
            with self.assertRaisesRegex(StorageError,'Network access forbidden'):
                foundation.verify(self.case.config,self.case.dataset,self.summary['audit_id'],self.bundle)
        path=self.bundle/'config.toml';before={path:foundation.digest(path.read_bytes())}
        path.write_text('changed')
        with self.assertRaises(StorageError):foundation.unchanged(before)
