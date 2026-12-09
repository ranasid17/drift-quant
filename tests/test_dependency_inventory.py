"""Reject metadata-only upgrades and builds that still use vulnerable locked tools."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("dependency_inventory", ROOT / "scripts/check_dependency_inventory.py")
inventory = importlib.util.module_from_spec(spec)
spec.loader.exec_module(inventory)


class DependencyInventoryTests(unittest.TestCase):
    def fixture(self, root):
        (root / "requirements.lock").write_text("wheel==0.46.2\njsonschema==4.25.1\n")
        (root / "requirements.txt").write_bytes((root / "requirements.lock").read_bytes())
        (root / "pyproject.toml").write_text('[build-system]\nrequires = ["wheel==0.46.2"]\n[project]\ndependencies = ["jsonschema==4.25.1"]\n')

    def test_matching_inventory_and_installed_versions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            with patch.object(inventory, "version", side_effect=lambda name: {"wheel": "0.46.2", "jsonschema": "4.25.1"}[name]):
                self.assertEqual(len(inventory.check(root, installed=True)), 2)

    def test_metadata_only_build_upgrade_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            p = root / "pyproject.toml"
            p.write_text(p.read_text().replace("0.46.2", "0.46.3"))
            with self.assertRaisesRegex(ValueError, "Project pin differs"):
                inventory.check(root)

    def test_mirror_only_upgrade_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            (root / "requirements.txt").write_text("wheel==0.46.3\n")
            with self.assertRaisesRegex(ValueError, "inventory differs"):
                inventory.check(root)

    def test_old_installed_build_tool_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            with patch.object(inventory, "version", return_value="0.45.1"):
                with self.assertRaisesRegex(ValueError, "Installed dependency differs"):
                    inventory.check(root, installed=True)

    def test_missing_installed_dependency_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.fixture(root)
            with patch.object(inventory, "version", side_effect=inventory.PackageNotFoundError):
                with self.assertRaisesRegex(ValueError, "not installed"):
                    inventory.check(root, installed=True)
