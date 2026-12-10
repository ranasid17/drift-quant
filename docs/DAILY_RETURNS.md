# Daily prices and adjacent returns (D7)

D7 is an offline derivative of an explicitly selected, verified D6 artifact.
It performs no provider requests, credential resolution or minute acquisition.
The first daily dataset uses XOM/XLE USD history for 2024-12-09..2026-12-08.
The owner's daily-first decision in D7_SCOPE_AMENDMENT.md supersedes minute coverage
as a prerequisite. The imported original plan and its provenance hash are preserved.

## Price and return conventions

`vendor-daily-unadjusted-close-v1` retains unadjusted provider OHLCV and source
row references. The provider's qualifying-trade daily close is a measurement
reference, not a certified official exchange auction close or executable fill.
OHLC eligibility depends on provider sale-condition rules; timestamp scope alone
does not establish eligible sessions. The versioned daily label contract handles
the December 7 timestamp change. Historical delivery/finality remain unknown;
there is no assumption that the bar was available at 16:00.

References: [custom bars](https://massive.com/docs/rest/stocks/aggregates/custom-bars)
and [daily versus official close](https://massive.com/knowledge-base/article/how-do-i-get-the-official-closing-price-for-a-stock).

For immediately adjacent expected sessions, let P be the prior daily close,
C the current daily close, k the supported D6 new-shares/old-share multiplier,
and d the D6 USD ex-date cash entitlement per prior-session share:

- Price return: `k*C/P - 1`.
- Gross total return: `(k*C+d)/P - 1`.
- A 2-for-1 split, P=100, C=50, d=1 gives price return 0 and total return 0.01.

Inputs remain exact decimal strings; calculation and index compounding use exact
rational arithmetic, then finite float64 outputs. Test tolerances are absolute
1e-12 and relative 1e-10. Cash is on the ex-date; missing pay date alone does not
block this measurement. Indices assume no taxes/costs and promise no reinvestment
fill. Existing minute `session_prices` never substitute for missing daily bars.

## Tables and lineage

All ten tables use typed deterministic Parquet. Decimal values are
`decimal128(28,12)`, dates `date32`, returns/index `float64`. JSON Schemas in
`src/drift_data/contracts/` and `registry.json` define strict fields/nullability.

| New table | Key | Main content |
| --- | --- | --- |
| daily_prices | dataset_id, instrument_id, session_date | Exact nullable OHLCV, USD, price_method, independent open/close flags, reasons, source_refs, unknown historical availability |
| returns | dataset_id, instrument_id, session_date | Previous expected session, current/prior price keys, exact k/d, action keys, price/total returns, validity/reasons, segment ID/index, price_method |
| aligned_pair | dataset_id, session_date | Both leg price/return keys, calendar predecessor/successor, separate leg and pair open/close/return flags, union reasons, price_method |

Every expected session is retained. Existing seven D6 tables are copied into the
new self-contained derivative and rekeyed where they contain dataset_id; original
D5/D6 files and acquisition states are immutable. Selection captures the complete
D6 manifest. Identity includes parent manifest/file hashes, frozen calendar,
source/schema/method/config hashes and dependency/runtime versions. Reads verify
file hashes, logical content, schema, lineage, recomputed daily prices, returns,
pair flags and coverage counts. Existing artifacts must reproduce exactly.

## Missing data, invalid inputs and segments

Never bridge to the previous surviving observation or fill prices. A missing
Wednesday close invalidates Wednesday and Thursday returns; Friday may be valid
against Thursday. An invalid return ends the index segment. A valid current
close may seed a new segment at 100, even after an action-coverage-only gap.
Unknown identity/share continuity blocks seeding until resolved. Segment IDs use
method, instrument and seed date; adding future inputs cannot change earlier
semantic observations or segment IDs (the artifact ID changes).

Missing daily bars, conflicting duplicates, adjusted inputs or invalid OHLCV
produce nullable daily values and explicit reasons. Identical duplicates merge
provenance. D6 action coverage/date uncertainty maps to action_coverage_unknown;
unresolved share continuity to continuity_blocked; unsupported or ambiguous
semantics remain blocked. The initial observation has initial_seed and no return.
Pair flags are ANDs of corresponding leg flags: missing returns do not erase
valid open/close flags. Calendar next_session never skips to a surviving row.

Malformed schemas/keys, wrong parent stage, broken parent hashes, scope mismatch,
inconsistent derived values and unrepresentable finite index outputs abort
publication. No partial success is claimed. Atomic staging/rename and catalog
registration preserve existing artifacts; interrupted renamed orphans remain
unpublished and must not be consumed. `coverage.json` records method contracts,
per-leg counts/reasons/segments and pair counts. The artifact is always
`published_partial`, `dataset_ready=false`; D8 audits remain separate.

## Local reproduction

Use the existing locked Drift environment (Conda is supported):

```sh
cd /Users/sidrana/Projects/drift
conda activate drift
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .
python scripts/check_offline.py
python -m drift_data derive-returns --config configs/data_v1.toml \
  --normalization 7aa70b96d308a8ca03057bd6bff78625492044d67c3f93750c2cd76bc71b2c6a
```

The parent must already exist in the configured store. Results are saved under
`configs/data/normalizations/<normalization_id>/` with private local report data
in `configs/reports/resumption/D7_VERIFICATION.json`. Neither raw data nor these
ignored artifacts are uploaded. Repeating the command verifies and reuses the
same artifact. Success exits 0 even though readiness remains false; safe contract
failure exits 2, integrity/storage failure exits 6, without provider response text.

## Acceptance

Tests cover independent forward/reverse split and dividend oracles, combined
split/cash units, precision, gaps, future-input invariance, identity blockers,
pair flags, deterministic repeated builds, parent integrity, corrupt inputs and
outputs, wrong-stage rejection, offline CLI and interrupted publication. The real
saved-data check must produce 1002 daily rows, 1002 return rows (1000 valid), and
501 pair rows (500 valid return pairs), with one index segment per instrument,
zero requests and unchanged original artifacts/acquisition states.

Mathematical validity does not establish historical identity continuity, vendor
event database completeness or point-in-time delivery. These limitations remain
explicit. D8 quality/readiness reporting is the next packet; no model work is
included in D7.
