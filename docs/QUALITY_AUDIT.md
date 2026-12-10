# Offline quality audit (D8)

`audit` reads an explicitly selected D7 artifact and its captured source selection.
It verifies saved snapshots offline, produces immutable JSON/CSV findings, and
evaluates five independent capability gates. It performs no provider requests,
credential discovery, downloads, fills, clipping, models or HTML rendering.
The original D7 artifact remains a partial artifact with dataset_ready=false.

## Commands and exits

Use the existing locked environment; the owner prefers Conda:

```sh
cd /Users/sidrana/Projects/drift
conda activate drift
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .
python scripts/check_offline.py
python -m drift_data audit --config configs/data_v1.toml \
  --dataset 2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f
# The default required capability is aligned_pair_ready:
python -m drift_data audit --config configs/data_v1.toml \
  --dataset 2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f \
  --require-ready
# Or select another gate explicitly:
python -m drift_data audit --config configs/data_v1.toml \
  --dataset 2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f \
  --require-ready payment_metadata_ready
```

Successful audit generation exits 0 even when capabilities are blocked. An unmet
selected gate exits 5 **after preserving the report**. Invalid thresholds/config
exit 2; corrupt/missing artifacts or source integrity failure exit 6. When a valid
artifact ID and writable report/catalog permit a safe failure report, exit 6 also
preserves that report with all gates blocked. Failure reports contain allowlisted
error codes, no raw exception strings, credentials or unverified market values.
A disk/catalog failure may prevent report publication; it must not claim success.

## Verification and evidence

Validation proceeds from the D7 manifest/catalog, schemas, hashes and primary keys
to frozen calendar/session adjacency and source bindings. The captured acquisition
plan/state/partition inventories must agree. Every selected published raw snapshot
is reverified, including endpoint/query binding and page hashes. D8 compares
identities, observed aliases, vendor bars, minute-session prices, action rows,
coverage, decisions and transitions against transformations of those saved pages.
The D7 reader recomputes daily prices, returns and aligned rows. Thus resealing an
altered alias interval does not make its fabricated history pass the audit.
D8 is a verification gate; portable rebuild/revision-diff commands remain D10.

The report records the input manifest/table hashes, source acquisition/plan/state
IDs and hashes, original statuses, as-of/retrieval intervals, partition dates,
observed bounds/counts where recorded, successful saved-response evidence, domain
normalization outcomes, raw snapshot hashes, method contracts, source fingerprint,
dependency/runtime versions and frozen jump threshold. A successful sparse action
query does not establish independent event-database completeness or an oldest
entitled date. No advertised subscription tier is inferred.

Each finding has a deterministic issue ID, rule/version, severity, instrument and
interval, entity key, expected/actual evidence, affected capabilities, open
resolution state and source references where available. For unavailable data, the
entity/interval links to captured query/calendar evidence rather than fabricating
a raw row. Findings compress consecutive expected sessions with the same reason;
weekends/holidays do not split an otherwise contiguous session span. They never
remove expected sessions from the report.

## Counts and capabilities

Price counts use every expected session. Return counts use every expected session
after the sole initial seed; the requested price envelope and declared return
envelope are shown separately. Internal gaps and excluded tails stay visible.
Reports distinguish requested, observed, usable-price, action-supported-return and
numerically usable return spans, for each ticker and the common pair. They include
per-leg/pair open/close/return counts, action counts/classifications, return reasons,
index segments/longest segment, duplicate counts and legacy revalidation counts.
Bounds alone never imply contiguous coverage; explicit spans/gaps accompany them.

| Gate | Required evidence over the complete declared scope |
| --- | --- |
| raw_prices_ready | Observed identity, complete source acquisition, valid unadjusted daily references on every expected session |
| regular_session_prices_ready | Observed identity, complete source acquisition and valid minute-session references/coverage, under the existing minute method |
| total_returns_ready | Valid adjacent daily returns, supported action-query coverage/units, complete source acquisition and established historical identity/share continuity |
| aligned_pair_ready | Both instruments satisfy the daily-return gate, with every aligned expected session retained |
| payment_metadata_ready | Complete source/query evidence, supported action semantics and valid payment metadata, independently of price gaps |

An error blocks only its affected capabilities; warnings/info do not. Verdicts
include ready boolean, ready/partial/blocked status and exact blocker issue IDs,
per instrument and in aggregate. Partial means some usable observations exist but
requirements across the whole declared scope fail; blocked means none are usable.
The audit does not change the input artifact's lifecycle/readiness marker.

Minute gaps affect the minute capability, not the daily capability. Unsupported
or unknown actions block dependent returns/payment metadata; missing pay dates
alone do not block supported ex-date returns. Unknown identity/share continuity
blocks return/alignment readiness. Historical delivery/finality stay unknown and
are unsuitable for a consumer requiring point-in-time availability. Independent
vendor event completeness stays unverified and is disclosed as a warning, not
misrepresented as verified by a complete query. No override flag grants assurance.

Zero volume and absolute total-return jumps strictly greater than 25% are warnings
with lineage. Exactly 25% is not flagged. `--jump-threshold 0.20` freezes a different
threshold into a new audit identity; accepted values are exact decimals in (0,1].
Warnings never delete, clip, adjust or replace market observations.

## Current pilot limitations

The saved XOM/XLE daily measurements cover all 501 expected price sessions and
500 return sessions per instrument. Existing minute samples cover only one session
per instrument. The original primary acquisition is still marked incomplete due
to two legacy timestamp quarantines, even though D5/D7 independently revalidated
those daily partitions under the versioned timestamp contract. D8 records both
facts and does not rewrite the raw journal or silently grant ready flags.
Historical aliases are observed on individual reference dates; they do not prove
identity/share continuity across the full two-year interval. These are explicit
readiness blockers, separate from complete numerical daily coverage.

## Storage, reproducibility and failure behavior

Outputs are local and ignored by Git:

```
configs/reports/<dataset_id>/<audit_id>/
  manifest.json
  quality.json
  issues.csv
  coverage.csv
```

The two new packaged JSON Schemas define strict report/envelope contracts;
quality_issues uses the existing row schema. JSON is authoritative. CSV preserves
its findings/counts, uses deterministic ordering/newlines and JSON cells for lists,
and prefixes formula-like spreadsheet cells with an apostrophe. The local report
also carries ordinary, cash-event (when available), and seed/invalid trace examples
with price/action keys and raw page pointers. No provider text is rendered as code.

Audit IDs hash declared input/rule/source/schema/environment descriptors, excluding
report outputs, gates selected at invocation, local paths and wall-clock run IDs.
Finding IDs normalize source locations to content hashes/pointers; the report also
stores a portable logical-findings hash without audit/dataset/location identities.
Repeating an audit in the same environment reuses identical bytes; moving the saved
store/reports does not change findings. A changed rule/threshold or corrupt-input
fingerprint produces a new sidecar. Prior reports and parent market data remain.

Writes use private staged directories/files, fsync, an audit lock, atomic rename
and a separate SQLite quality_audits relation keyed by dataset_id/audit_id. The
existing D3 audit primitive and immutable dataset manifests are unchanged. Readers
verify schema, identities, issue bindings, verdicts, JSON/CSV parity, file hashes
and catalog registration. A crash after rename leaves an uncataloged orphan;
readers refuse it and reruns fail closed. Staging/orphan recovery requires explicit
inspection rather than overwrite. Concurrent workers publish one identical audit.

D9 renders HTML from these saved findings; it must not refetch or recompute them.
D10/D11/D12 cover portable reproduction, Docker and final acceptance separately.
