# Build dependency security updates

## Installation contract

Build tools in pyproject.toml must match requirements.lock. requirements.txt must
remain an exact byte mirror of the lock. Offline CI checks both invariants before
installing anything, then checks every installed locked package's actual version
and runs pip check before running the installed-package tests. Tests include the
previously missed metadata-only upgrade and old installed-build-tool cases.

The installation remains binary-only, hash-required, and without dependency
resolution when installing the Drift package. Application/runtime dependency
versions remain unchanged.

## Wheel update (PR23)

- wheel 0.45.1 -> 0.46.2, matching the existing Dependabot proposal.
- Add packaging 26.4, required by wheel >=0.46 (packaging>=24.0).
- Preserve setuptools 80.9.0 until the separate setuptools update.
- Refresh from main to include the corrected workflow and complete inventory.

## Setuptools update (PR24)

- setuptools 80.9.0 -> 84.1.0, matching the existing Dependabot proposal and the
  patched versions recorded in issue #25.
- Includes the PR23 wheel/packaging lock changes so the complete patched build
  stack can be validated together. Merge PR23 first; after that refresh PR24 from
  main and require fresh green checks before merging.

## Provenance

Universal wheel hashes come from the version-specific official PyPI JSON release
metadata, excluding yanked files. Hash-required pip installation verifies the
actual downloaded artifacts; no source distributions or hash-free installs are
used. Sources:

- https://pypi.org/pypi/wheel/0.46.2/json
- https://pypi.org/pypi/setuptools/84.1.0/json
- https://pypi.org/pypi/packaging/26.4/json

Validation uses an isolated clone of the existing Conda Python 3.15 environment;
the user's drift environment is not modified. GitHub CI verifies Ubuntu Linux
with Python 3.15. Passing checks on a PR do not close #25: after merge, verify the
actual main lock, main's submitted dependency inventory, and alert resolution.
No Polygon credentials, provider requests, or data downloads are involved.
