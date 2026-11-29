# D4 — daily-first acquisition acceptance

Owner @ranasid17; implementer Codex in this originating chat; no delegated agents.
Issue #6 / PR #20; branch `codex/d4-daily-first-acquisition`; baseline merged D2
`6965c5b459caaeb4dfc375f3f8042627e36892a6`.

Implemented offline plan-fetch and explicit-online fetch for XOM/XLE daily
OHLCV, references, all returned dividends/distributions and splits. Minute history
has independent plans/state; all-mode orders daily work first. New code lives in
acquisition/{plan,coverage,fetch,schemas}.py, versioned acquisition control schemas,
provider/dispatch.py, CLI and scripts/online_smoke.py. D2 doctor now shares the
root-wide dispatch ledger with fetch. No new dependencies or database server.

Behavior and commands: ACQUISITION.md. Criterion-level acceptance:
D4_ACCEPTANCE_REVIEW.md. Both remain narrower than full foundation readiness.

## Live evidence

Two explicitly online smoke invocations were run, each capped at 20 attempts,
using the existing runtime credential and five/minute pacing (40 attempts total).
No full continuous historical job was started.

The first daily/minute acquisitions were
`79246e41574349ce9128215659fe2eb0` / `324152a3ff164d4d838bda14db72fab2`.
Both succeeded, but the package fingerprint audit found an unused legacy module
in generated build output. Its original package fingerprint was independently
recomputed from commit 90b8dea plus a private preserved copy of that unused module.
The generated build/egg metadata were cleaned, the package reinstalled, and an
installed-source equality regression test was added. No source data were deleted.

The clean-package acceptance acquisitions are:

- Daily: `1686535503994e51aab17f8f1671957a` — 12 tasks/attempts, 3 September
  through 27 November 2026; 60 daily bars per symbol, one dividend record per
  symbol, two verified references, successful empty split queries.
- Minute: `a7e184357cc94eac8dcee7e7a8da76cc` — 8 tasks/attempts; the 27 November
  early close, 210/210 minute bars per symbol, valid boundaries, references
  and complete same-day action query intervals.

The clean package's full Python/JSON source fingerprint matches Git commit
`51c886f`. All 20 raw acquisitions are reverified offline. Final directory-mode
and safe smoke-error hardening was subsequently tested offline against these
same saved snapshots; it does not change provider requests or price interpretation.
Both old/new run states and snapshots are retained. Vendor event completeness,
action classification, exact auction prices and dataset readiness remain unknown
or false as documented. Daily bars are not reinterpreted as minute proxies.

Private artifacts are under configs/data/{acquisition_plans,acquisitions,raw}
and configs/reports/acquisitions/ACQUISITION_ID. Runtime outputs are ignored.
No key or raw response is posted to GitHub. The remote online workflow is manual,
trusted-main-only and pending main/secret setup; the equivalent local script is
the recorded live evidence. No local credential is copied to GitHub.

## Verification

Installed package, native macOS arm64 / existing Drift Conda Python 3.15.2:

```sh
PIP_NO_INDEX=1 ~/miniforge3/envs/drift/bin/python -m pip install --no-deps --no-build-isolation .
~/miniforge3/envs/drift/bin/python scripts/check_offline.py
~/miniforge3/envs/drift/bin/python -m pip check
git diff --check
```

Final installed-package result: **138 offline tests pass** (27.818 seconds),
with socket/DNS guards and subprocess coverage. Dependency and diff checks pass.
Both primary cache reads return complete with networking disabled. All 20
primary raw acquisitions and their exact source fingerprint were reverified.
Credential scan: 1,119 runtime files, zero literal key occurrences; roots 0700. Two Linux CI
checks pass for the provider-path revision; final-head CI is checked separately.
Issue #6 stays open until owner review/merge; D5 follows merge. D4 hands off raw
snapshots and explicit coverage, not normalized data, returns or quality readiness.
