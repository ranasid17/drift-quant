"""Native policy/setup and binary sentinel scanner tests; Docker proofs run in CI."""
from compression import zstd
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from docker_prepare import prepare
from docker_verify import scan,scan_image,VerificationError
from drift_data.storage.store import StorageError


class DockerWorkspaceTests(unittest.TestCase):
    def test_private_workspace_uses_nonroot_host_identity_and_is_reusable(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'space $literal'
            path=Path(prepare(root));before=path.read_bytes()
            self.assertEqual(path.read_bytes(),Path(prepare(root)).read_bytes())
            self.assertIn(('DRIFT_UID='+str(os.getuid())).encode(),before)
            self.assertIn(b"space $literal'",before)
            self.assertEqual(path.stat().st_mode & 0o777,0o600)
            for name in ('data','reports','replay'):
                self.assertEqual((root/name).stat().st_mode & 0o777,0o700)
            self.assertNotIn(b'POLYGON',before)

    def test_refuses_root_unrelated_directory_and_immutable_artifact(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'workspace'
            with patch('docker_prepare.os.getuid',return_value=0):
                with self.assertRaises(StorageError):prepare(root)
            self.assertFalse(root.exists());root.mkdir();(root/'keep').write_text('preserve')
            with self.assertRaises(StorageError):prepare(root)
            self.assertEqual((root/'keep').read_text(),'preserve')
            (root/'manifest.json').write_text('{}')
            with self.assertRaises(StorageError):prepare(root/'nested')
            self.assertFalse((root/'nested').exists())

    def test_symlink_or_public_workspace_configuration_fails_closed(self):
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)/'workspace';env=Path(prepare(root));outside=Path(temporary)/'outside'
            env.rename(outside);env.symlink_to(outside)
            with self.assertRaises(StorageError):prepare(root)
            env.unlink();outside.rename(env);env.chmod(0o644)
            with self.assertRaises(StorageError):prepare(root)

    def test_pinned_base_matches_record_and_images_have_no_credential_build_args(self):
        record=json.loads((ROOT/'docker/base.json').read_text());text=(ROOT/'Dockerfile').read_text()
        self.assertIn(record['image']+'@'+record['index_digest'],text)
        self.assertEqual({p['platform']['architecture'] for p in record['platforms']},{'arm64','amd64'})
        self.assertNotIn('\nARG ',text)
        self.assertIn('USER 10001:10001',text)
        self.assertNotIn('COPY . ',text.split('FROM base AS build')[1])


class SentinelScannerTests(unittest.TestCase):
    def test_detects_binary_sentinel_across_stream_chunk_boundary(self):
        secret=b'D11_TEST_SENTINEL'
        with self.assertRaises(VerificationError):scan(io.BytesIO(b'x'*(1024*1024-5)+secret),[secret])
        scan(io.BytesIO(b'benign content'),[secret])

    def test_detects_plain_gzip_and_zstd_image_members_without_extraction(self):
        secret=b'D11_TEST_SENTINEL'
        for encode in (lambda v:v,gzip.compress,zstd.compress):
            with self.subTest(encode=encode),tempfile.TemporaryDirectory() as temporary:
                path=Path(temporary)/'image.tar';payload=encode(b'prefix'+secret+b'suffix')
                with tarfile.open(path,'w') as archive:
                    member=tarfile.TarInfo('layer-or-blob');member.size=len(payload)
                    archive.addfile(member,io.BytesIO(payload))
                with self.assertRaises(VerificationError):scan_image(path,[secret])
                self.assertEqual(list(Path(temporary).iterdir()),[path])

if __name__=='__main__':unittest.main()
