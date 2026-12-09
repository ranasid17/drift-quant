# GitHub controls

Main is protected by separate technical and review rulesets. The technical rules
have no bypass actors: the GitHub Actions `offline` check must pass against an
up-to-date branch, CodeQL must report no high/critical security findings or scan
errors, commits must be signed, and force pushes/deletion are blocked.

The review rules require a PR and one approval, dismiss stale approvals, and
require review conversations to be resolved. Repository administrators can bypass
this review ruleset **through a PR only**. The owner can therefore merge their own
passing PR without self-approval; the separate technical rules still apply.
There is no automatic merging and no direct-push bypass.

CodeQL default setup scans Python and Actions. Dependabot alerts and security
updates are enabled. Weekly version-update PRs are limited to GitHub Actions;
Python is security-update-only to avoid unsolicited calendar/runtime upgrades.

`requirements.lock` remains the authoritative installation input, with exact
versions and release hashes. `requirements.txt` is an exact mirror for GitHub's
supported dependency graph/Dependabot discovery. Both include transitive and build
dependencies. Offline CI rejects any byte difference before installation.

When reviewing a Python security-update PR, deliberately resolve the patched
version and all affected dependencies, regenerate/verify the lock's wheel hashes
for supported platforms, synchronize pyproject.toml direct/build pins where
applicable, then run:

```sh
python scripts/check_dependency_inventory.py --write
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
python scripts/check_offline.py
```

Never merge an inventory-only or untested hash update. A security alert remains
open until the actual installation lock is fixed on main. Dependabot PRs need
human review and the same technical gates; they are not auto-merged.

The manual Polygon smoke workflow and its secrets/environment are outside this
hardening change. No subscription calls or historical data downloads are made.
