"""Keep GitHub's supported dependency manifest identical to the installation lock."""
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
locked = (root / "requirements.lock").read_bytes()
if sys.argv[1:] == ["--write"]:
    (root / "requirements.txt").write_bytes(locked)
elif sys.argv[1:]:
    raise SystemExit("Usage: python scripts/check_dependency_inventory.py [--write]")
elif (root / "requirements.txt").read_bytes() != locked:
    raise SystemExit("Dependency inventory differs from requirements.lock. Review the lock and hashes, then run python scripts/check_dependency_inventory.py --write")
