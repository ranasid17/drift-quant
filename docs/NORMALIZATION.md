# D5 offline normalization

D5 turns explicitly selected, hash-verified D4 acquisitions into five typed
Parquet tables and a partial artifact. The command is entirely offline and
never resolves credentials. It succeeds when the artifact is verified and
saved; success does not certify dataset readiness.

```sh
conda activate drift
cd /Users/sidrana/Projects/drift
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .
drift-data normalize --config configs/data_v1.toml \
  --acquisition b7169d1d91a64ad49d7738c908bbbd8c \
  --minute-acquisition a7e184357cc94eac8dcee7e7a8da76cc
```

The example uses private local acquisition IDs; a checkout alone has no market
data. Supply your own saved IDs on another machine. The primary source must
select daily history. Supplemental sources must select minutes, remain within
the primary calendar envelope and agree exactly on frozen session instants.
No new minute data is fetched. Repeat the same command to verify/reproduce the
same artifact; changed code, dependencies or source selection produces a new ID.

## Source and identity boundary

Each selected acquisition's sealed plan/state, published snapshot, page-chain
hashes, endpoint path, first-request query, symbol and envelope are reverified.
Observed normalized rows reference `/results/N`, page number, sanitized-content
hash, snapshot and `fetch` partition. Identity objects reference `/results`.
Incomplete or denied sources cannot become empty successful observations.

Stable pilot instrument IDs are XOM and XLE, bound to verified security type,
USD currency, listing MIC and retained CIK/FIGI identifiers. Contradictory
selected identity records fail the build. Alias intervals are closed, single-day
observations at explicitly queried reference dates. They do not assert historical
symbol continuity back to the reported listing date. Historical delivery and
point-in-time availability remain unknown.

XNYS's frozen core-session calendar is used for XOM/XNYS and XLE/ARCX. NYSE's
[official trading-hours calendar](https://www.nyse.com/trade/hours-calendars)
provides the common core-session and early-close schedule; extended/overnight
sessions are separate. D5 checks 09:30 Eastern opens and 16:00 or 13:00 closes,
ordered real dates and UTC instants, and matching supplemental calendars. It
uses New York rules loaded directly from the pinned `tzdata` package, independently
of the host timezone database. It preserves the original frozen calendar hash
and library version. Neighbor links outside the supplied frozen envelope are null.

## Versioned daily timestamps

[Massive's custom-bars documentation](https://massive.com/docs/rest/stocks/aggregates/custom-bars)
now specifies a daily timestamp transition effective December 7, 2026: subsequent
bars begin at 21:00 Eastern on the preceding evening. Earlier daily bars use
midnight Eastern on the labelled date. `aggregates-day-et-overnight-20261207-v1`
checks both sides explicitly; it rejects other timestamp conventions.

Vendor `source_timestamp` and `interval_start` retain the original instant.
Coverage derives the labelled date through this documented rule; it never
shifts the stored timestamp or fabricates an observation. Vendor daily OHLCV
retains its wider qualifying-session scope. Its values cannot supply D5's
regular-session price references.

New D4 plans freeze this rule in `policy.daily_timestamp_contract`. Plans without
that field retain the original midnight-only diagnostic. Thus old plan/state
identities, diagnostic hashes, quarantines and saved snapshots remain valid and
unchanged. D5 independently revalidates every selected raw partition under its
own versioned contract; its coverage records both original and current dispositions.
No source fingerprint or integrity guard is bypassed.

## Table and validation contracts

Existing v1 table schemas and Arrow types remain authoritative: decimal128(28,12),
date32, UTC timestamp[us], explicit nullable fields, typed source-reference lists
and provider-identifier maps. No float conversion or decimal rounding is allowed.
Values outside 16 integer/12 fractional digits fail or quarantine the source.
Oversized exponents are rejected before decimal text expansion.

- `instruments`: two verified pilot identities with provider identifiers and source refs.
- `aliases`: only explicitly observed, single-day reference aliases.
- `sessions`: every frozen expected session, schedule hash/version and neighbors.
- `vendor_bars`: unadjusted daily and minute rows with original timestamps,
  interval bounds, OHLCV scope, provider status and exact row pointers.
- `session_prices`: exactly one row per instrument/expected session, including
  unavailable observations. Missing values are null, validity false, reasons explicit.

OHLC must be positive/finite, low <= open/close <= high, and volume nonnegative.
Exact duplicate observations within a snapshot merge source references; conflicting
economics quarantine the partition. Competing selected snapshots with conflicting
economics also quarantine affected partitions; no latest/lexical winner is chosen.
Reports retain excluded source IDs and reasons. Corruption or request/identity
binding failure aborts the build instead of treating evidence as a market gap.

`regular-session-method-v2` uses bar starts in [scheduled open, scheduled close).
The first scheduled minute supplies open; the final scheduled minute supplies
close. Missing one boundary invalidates that dependent field independently.
An earlier/later bar cannot substitute. High/low/volume are available only with
complete scheduled minute coverage. Observation intervals remain explicit;
exact print times are null. These are qualifying-trade price references, not
promised fills or certified auction prices.

## Partial storage and reproducibility

Files live under config-relative `data/normalizations/NORMALIZATION_ID/`:

- Five `TABLE.parquet` files.
- `coverage.json`: requested bounds, expected/observed/missing daily sessions,
  valid boundary counts, action query counts, dependency versions, method/daily
  contracts, per-partition original/current dispositions and limitations.
- `selection.json`: explicit acquisition/plan/state/source fingerprints,
  retrieval intervals, task definitions, snapshot IDs and original diagnostics.
- `manifest.json`: packaged `normalization_manifest.schema.json` envelope with
  input-only build descriptor, file hashes, logical hashes and actual row counts.

Input identity binds selected evidence, requested scope, schemas, implementation,
calendar, endpoint/method contracts, transitive runtime dependency versions,
Python version and platform. Output hashes
never feed back into identity. Canonical primary-key ordering and exact typed
round trips produce stable logical hashes. The same build is reread and compared;
existing mismatched content cannot be overwritten.

The storage path uses the existing Store stage, lock, fsync, atomic rename and
SQLite catalog boundary. Every staged table is reread and its physical schema,
keys, counts, hashes and cross-table references verified before rename. The catalog
commits last. A crash after rename leaves an orphan which cannot be read as
published; reconcile reports it without deletion or automatic adoption.

This is an explicitly partial D5 artifact, `dataset_ready=false`, with no D8 audit
or readiness marker. It does not create an audited entry under `data/datasets/`.
D6 action normalization, D7 returns/alignment, D8 acceptance and later Docker
acceptance remain subsequent packets. Licensed artifacts stay private/ignored.

## Failure and checks

The CLI reports allowlisted `normalization_failed` and exit 6 on source, schema,
integrity, contract or storage failure. Invalid market partitions remain explicit
exclusions and expected session rows remain present. Missing cached evidence
never starts a network call. No source or old artifact is automatically deleted.

Run `python scripts/check_offline.py` after installing the package. D5 checks
cover the effective-date timestamp change and unchanged legacy interpretation,
ordinary/DST/holiday/weekend/early-close fixtures, independent missing boundary
fields, extended-hours exclusion, positive prices/volume/extrema, duplicates and
conflicts, exact precision/exponent rejection, original row pointers, 1002-row
spine, shuffled input, offline repeat builds, corrupted evidence/output and a
real child-process exit after rename. GitHub offline/CodeQL checks must pass for
the final PR head before review readiness is claimed.
