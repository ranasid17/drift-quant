# D4 daily-first raw acquisition

XOM/XLE only, current subscription and `api.polygon.io`, unadjusted prices.
This packet archives raw history. It does not normalize Parquet tables, classify
corporate-action economics, compute returns or certify a ready dataset.

## Plan before fetching

`plan-fetch` is offline: no credentials, DNS or provider access. Explicit starts
are required because sampled history and advertised plan windows are not exact
account entitlement guarantees. The planner never silently clips requested starts
to a common envelope. Denied or missing data remain explicit in acquisition state.

```sh
conda activate drift
cd /Users/sidrana/Projects/drift

# Example small daily slice; use reviewed explicit bounds for longer history.
drift-data plan-fetch --config configs/data_v1.toml \
  --start 2026-09-03 --end 2026-11-27 --selection daily

# Copy the plan_id from that offline preview.
drift-data fetch --config configs/data_v1.toml --plan PLAN_ID --online
```

`--selection daily` is the default: two ticker-reference queries, daily OHLCV in
31-calendar-day chunks and split/dividend queries in 90-calendar-day chunks.
Daily bars use day-base aggregates, not minute-base aggregates. Each chunk's
maximum possible number of daily bars is below the explicit 5,000 base-bar limit.
Every returned distribution is archived without a recurring-only filter.

`--selection minute` selects one regular-session minute partition per symbol per
exchange session plus references and actions. `--selection all` orders daily
prices/actions before minute requests and reports source completion separately.
For independently resumable minute work, use a separate minute plan:

```sh
drift-data plan-fetch --config configs/data_v1.toml \
  --start 2026-11-27 --end 2026-11-27 --selection minute
```

Optional `--minute-start` and `--actions-start` retain different source envelopes;
for example, a wider daily/action interval can coexist with shorter minute
history. No pair intersection discards per-instrument/source history. Both symbols
use each explicitly selected source interval; observed coverage is reported per
symbol. Bounds outside access are reported as failures, never obtained from an
alternate provider, QUSA cache or different credential.

Without `--end`, the planner resolves the latest completed session on a prior
New York calendar date. `--as-of` freezes an aware ISO instant no later than run
time. Explicit ends after the eligible exchange date are rejected. Starts before
the documented price floor are rejected. The frozen calendar, available cutoff,
requested bounds, endpoint contracts and implementation/dependency fingerprint
are part of the sealed plan identity. Preview gives minimum HTTP calls and the
minimum spacing time; pagination, retries and an existing dispatch wait add time.

The current-day exclusion is conservative: the documented 20:15 ET release and
midnight Basic FAQ conflict. Provider availability/finality are not guaranteed by
exchange close or the eligible date. A delayed success is still archived; a denial
stays a denial. Daily OHLCV remains vendor daily data and is not automatically
labeled the accepted minute-boundary open/close proxy or an official auction price.

The first derived return later needs the preceding session's close. Request that
seed date explicitly if required; acquisition does not silently extend bounds.

## Budgets, credentials and progress

Only `fetch --online` loads the runtime `POLYGON_API_KEY` or an explicit
`--credentials-file`. No automatic dotenv/QUSA discovery, host switch or key on
the command line. One worker uses five requests/minute, and every HTTP attempt,
retry and page consumes the invocation budget. A shared persisted dispatch ledger
and root-wide lock coordinate D2 doctor and D4 fetch, including sequential runs.
Other roots/hosts still require the operator to respect the account-wide quota.

Defaults: 80 attempts and 1,200 seconds. Explicit limits accept 1..5,000 attempts
and 1..86,400 seconds. A cap/deadline stops with saved state and no automatic new
invocation. Progress reports update after each partition. Read the report files
while a long run owns the writer lock; concurrent fetch/doctor commands can fail
with a bounded lock timeout.

## Cache, resume and refresh

```sh
# Offline verified cache lookup. A missing cache exits 4; never fetches silently.
drift-data fetch --config configs/data_v1.toml --plan PLAN_ID

# Inspect a specific saved acquisition offline.
drift-data fetch --config configs/data_v1.toml --resume ACQUISITION_ID

# Continue, skipping only compatible hash-verified completed partitions.
drift-data fetch --config configs/data_v1.toml --resume ACQUISITION_ID --online

# Explicit new immutable lineage, retaining the old plan/as-of/requests.
drift-data fetch --config configs/data_v1.toml --refresh ACQUISITION_ID --online
```

Exactly one of `--plan`, `--resume` or `--refresh` is required. Even with
`--online`, `--plan` returns an existing acquisition without silently continuing
or refreshing it. Use the explicit resume/refresh command. Resume requires the
original implementation/dependency fingerprint; cached inspection can verify
compatible old data without loading credentials. New code or moving dates require
a new plan. Refresh verifies original lineage and creates new snapshots; it does
not update the old acquisition. A corrupt cache raises an integrity error rather
than fetching replacement data invisibly.

Complete page chains survive interruption and are reverified. An unfinished
chain restarts from page one in a new snapshot; prior journals/pages remain linked
in the partition history. A deliberate resume retries unsuccessful partitions
once through the queue, including denials; one invocation never spins on a 403.
Completed raw publication between a process exit and state commit is recovered
without refetching it. Orphan publication/catalog mismatches remain errors.

The retrieval interval spans dispatched attempts and continuations, including
failed attempts. It is distinct from frozen `as_of`: paginated vendor history
is not a transactional snapshot or a historical point-in-time vintage.

## States and failure behavior

Per partition: `pending`, `incomplete`, `denied`, `quarantined`, `complete`.

- Identity failures block dependent requests for that symbol; the other symbol's
  evidence remains independent.
- Authentication failure stops the whole invocation. 403s remain typed unknown
  access or explicit entitlement evidence; no tier/cutoff is inferred.
- Malformed/adjusted envelopes fail acquisition. Invalid OHLCV, duplicate or
  out-of-range timestamps, unexpected daily timestamps, and truncation signals
  quarantine successfully archived evidence. They cannot publish complete acquisition.
- Requests use limits larger than the maximum possible planned bars. A reported
  base count reaching/exceeding the limit is rejected as possible truncation.
  Missing rows remain gaps even without a limit signal; transport success never
  proves coverage. Minute requests end at scheduled close minus one millisecond.
- Missing daily sessions/interior minutes/boundary minutes are explicit diagnostics,
  never filled or replaced by another time. A completed raw acquisition can have
  coverage gaps: the CLI then exits 5 and `dataset_ready` remains false.
- An empty successful action query records `empty_no_events` and query completion.
  A denied/missing action query has no zero-event diagnostic. Vendor event
  completeness and classification completeness are not certified by D4.
- Reservation or page-journal persistence failure stops before the next dispatch;
  network retries cannot turn disk failure into success.

Exit codes: 0 complete requested raw coverage; 2 argument/contract error or missing
online opt-in; 3 credentials/auth unavailable; 4 cache miss, incomplete acquisition,
budget/deadline stop or interruption; 5 completed raw acquisition with coverage
gaps; 6 storage/control-schema/integrity/locking failure. CLI output is allowlisted
IDs, counts and statuses, not raw market values, paths, keys or exception bodies.

## Storage and schemas

Under the config-relative data root (`configs/data` in the checked-in config):

- `acquisition_plans/PLAN_ID/plan.json`: immutable sealed plan; `latest.json` is
  the verified mutable index to the most recently created acquisition.
- `acquisitions/ACQUISITION_ID/state.json`: sealed resumable state, per-partition
  snapshot history, diagnostics, invocation reservations and retrieval interval.
- `acquisitions/ACQUISITION_ID/manifest.json`: final raw-acquisition publication,
  only after every requested partition is complete. Contains source snapshots,
  plan/fingerprint, refresh parent and retrieval interval; `dataset_ready=false`.
- `raw/SNAPSHOT_ID/`: D3 page journals, complete or failed attempts and immutable
  published raw snapshots, verified against its SQLite catalog.
- `provider_dispatch.json`: shared sealed last-dispatch reservation, without keys.

Under `configs/reports/acquisitions/ACQUISITION_ID/`: `ACQUISITION.json` and
`ACQUISITION.md`. Reports separate daily/minute/reference/action completion,
requested/observed dates, rows, missing dates/minutes, errors, source hashes,
refresh lineage and resume instructions. The `requested` flag distinguishes a
source not selected from an unfinished source. All runtime outputs are ignored. Acquisition writers restrict the dedicated
data/report roots to owner-only access (0700); repository parent permissions
are not changed. Control files use atomic owner-only temporary files.

Packaged `contracts/acquisition.schema.json` defines plan/state control shapes,
required fields, scope, IDs, nullable failures, statuses and timestamp types.
Cross-field validators bind state to the plan, each acquisition to its exact
request/configuration, responses to the endpoint, and completed diagnostics to
reparsed verified pages. Normalized table schemas remain unchanged.

## Verification and manual online workflow

Build from a clean checkout. The installed-package suite compares Python/JSON
sources with the checkout and catches stale build modules before acceptance.

```sh
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .
python scripts/check_offline.py
python -m pip check
python scripts/online_smoke.py --online --config configs/data_v1.toml
```

The smoke script allows at most 20 reserved attempts across two new plans:
about 85 calendar days of daily history plus one recent early-close minute
session, both symbols, references and action queries. It requires an observed
dividend sample, complete requested coverage and successful early-close minute
data. Failed/unsupported observations produce a nonzero exit, not a synthetic
pass. No full-history job starts automatically.

`.github/workflows/online-smoke.yml` is manual `workflow_dispatch` only, restricted
to trusted `main`, contents-read permissions, serialized runs and environment
`polygon-smoke`. An administrator must configure its `POLYGON_API_KEY` secret
and any environment protection before use. No local key is copied to GitHub.
The secret is provided only to the live step, after installation. No raw artifacts
are uploaded; logs contain sanitized IDs/counts/statuses. It does not replace the
offline PR suite. Its remote live run remains pending until main/secret setup;
the same script is executed locally with the existing runtime key for acceptance.
