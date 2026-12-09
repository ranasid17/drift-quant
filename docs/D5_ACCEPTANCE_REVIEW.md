# D5 acceptance review — PR31 / issue7

Implementation and native acceptance prepared for owner review. Review/merge
requires passing GitHub offline and CodeQL checks for the current PR head.
PR31 closes issue7 only after human merge. Acquisition issue30 retains its
historical record and current resumption evidence.

## Implemented behavior

The offline `normalize` CLI verifies selected D4 evidence, normalizes identities,
conservative observed aliases, frozen sessions and vendor bars, and materializes
the entire expected session-price spine. It uses exact decimal128(28,12) values
and typed Parquet. It saves a reproducible, atomically published partial artifact
without fabricating a D8 audit or dataset-ready marker. See NORMALIZATION.md.

The December 7, 2026 vendor daily timestamp change is handled by an explicit
versioned contract. New D4 plans freeze it; plans lacking the new policy field
retain their legacy diagnostics. Source timestamps, old states and raw snapshots
are never rewritten to make coverage pass. Provider documentation and the NYSE
core-session schedule are linked in NORMALIZATION.md.

## Acceptance evidence

| Issue criterion | Evidence | Limits |
| --- | --- | --- |
| Independent schedule fixtures | Ordinary, DST transition, holiday/weekend adjacency and early-close fixtures; core hours checked in New York rules loaded from pinned tzdata; primary/supplemental calendars must match | The frozen schedule is input evidence; future calendar revisions require new builds |
| Scheduled opening/final minute boundaries | Separate missing-open/missing-close tests, extended-hours exclusion, null exact print timestamps; preserved real early close has 210 minutes per instrument | No newly acquired minute history; valid regular-session references cover one sampled date per instrument |
| Finite positive OHLC, extrema, volume, duplicates | Exact precision/overflow/exponent tests, nonnegative volume and coherent OHLC; exact duplicate pointers retained; conflicting snapshots/partitions excluded | Exclusions remain visible; no arbitrary last-row winner or automatic fill |
| Every expected row and honest price scopes | Real 501-session calendar produces 1002 session-price rows; daily wider-scope bars cannot supply regular-session prices; missing observations remain null/false with reasons | Wider daily OHLCV is independently useful but does not certify executable prices or returns |
| Source and reproducibility | Verified request/page/row pointers; captured sealed plans/states; schema/input/runtime fingerprints; two network-blocked real rebuilds produce equal IDs/hashes | Revised vendor data is not a point-in-time vintage; historical alias continuity remains unverified |
| Atomic partial output | Explicit envelope schema and physical types; key/count/hash rereads; failed rename preserves prior output; child process killed after rename creates an uncataloged orphan | Trusted local POSIX filesystem only; no Docker or hardware power-loss acceptance claimed |

## Actual acquisition and dataset evidence

Approved resumption used the original frozen source/runtime, passed 55 synthetic
resume/preflight checks, then made exactly four additional provider requests.
Total acquisition reservations: 88. All 36 action-query partitions are complete.
Two repeated daily partitions remain quarantined in the original midnight-only
D4 state; D5 revalidates their 11 rows each under the documented effective-date
contract and includes them with original/current dispositions recorded.

Requested daily interval: 2024-12-09..2026-12-08. Both instruments have 501 daily
observations with no missing expected daily sessions. This describes the
requested interval, not an independently measured oldest subscription boundary.

Normalized artifact:
`6be19ef4274ea00171b02bf0b366391d77574c3d49e3c070f4ce9ed9947e7520`.

| Table | Rows |
| --- | ---: |
| instruments | 2 |
| aliases | 4 |
| sessions | 501 |
| vendor_bars | 1422 (1002 daily + 420 preserved minutes) |
| session_prices | 1002 |

Each instrument has one valid opening/closing reference date, November 27, 2026.
The remaining 500 dates per instrument have unavailable regular-session prices.
No daily values were substituted. Original source snapshots remain intact.
The raw resumed state is unchanged by normalization. All local normalized builds
are partial and `dataset_ready=false`; D6/D7/D8 have not run.

Action query results retained as raw evidence: eight dividend rows per symbol,
one XLE split row, no XOM split rows, across nine queries per endpoint/symbol.
Successful query completeness is distinct from independently verified vendor
completeness. No action economics or total returns are computed here.

## Reproduction and private paths

Primary acquisition: `b7169d1d91a64ad49d7738c908bbbd8c`.
Primary plan: `ab1996a155fc369f9461c956032c83afdd95e309944787c49808bced8d9ccbc7`.
Preserved minute acquisition: `a7e184357cc94eac8dcee7e7a8da76cc`.
Frozen source fingerprint: `65663c0f2291c677b075ce24446d8c835914837e78327d431471327ff2afe432`.

Private paths relative to repo:
- `configs/data/normalizations/ARTIFACT_ID/` — five tables, coverage, selection, manifest.
- `configs/reports/resumption/job.json` — actual worker PID, request cap and completion.
- `configs/reports/resumption/state-before.json` — original paused checkpoint.
- `configs/reports/resumption/D5_VERIFICATION.json` — counts, logical hashes, repeat equality.
- `configs/reports/acquisitions/ACQUISITION_ID/` — original D4 summary and diagnostics.

The frozen acquisition environment stayed unchanged. Native D5 tests and builds
used `/private/tmp/drift-d5-clean-20261209`, Conda Python 3.15.2, PyArrow 26.0.1.
The user's existing Conda environment was not modified. Temp environments are
not permanent reproducibility assets; lock files and saved raw evidence are.

Commands run:

```sh
python scripts/check_dependency_inventory.py --installed
python -m pip check
python scripts/check_offline.py
drift-data normalize --config configs/data_v1.toml \
  --acquisition b7169d1d91a64ad49d7738c908bbbd8c \
  --minute-acquisition a7e184357cc94eac8dcee7e7a8da76cc
```

The two final real builds ran with `POLYGON_API_KEY` removed and DNS/socket guards
active. Final native installed-package result: **177 offline tests passed** in 44.381
seconds; dependency inventory, pip consistency and diff checks pass. Fresh GitHub
check results for the final PR head are recorded in the PR description. Licensed tables and raw pages are not
committed or uploaded as CI artifacts.
