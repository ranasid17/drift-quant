# D6 offline corporate actions

D6 adds `actions.parquet`, `action_coverage.parquet`, and a machine-validated
`coverage.json.action_normalization` report to a **new partial normalization**.
It reads selected, verified saved snapshots; it never fetches data, resolves
credentials, changes D4 journals, or updates an existing D5 artifact.

```sh
conda activate drift
cd /Users/sidrana/Projects/drift
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .
drift-data normalize --config configs/data_v1.toml \
  --acquisition b7169d1d91a64ad49d7738c908bbbd8c \
  --minute-acquisition a7e184357cc94eac8dcee7e7a8da76cc \
  --with-actions
```

These IDs reference private local data. On another machine, explicitly provide
your saved acquisition IDs. Omit `--with-actions` for the existing D5-only path.
The D6 primary acquisition supplies actions; supplemental minute acquisitions
supply reference/minute evidence only, preventing overlapping action selections.

## Contracts and units

The [dividends endpoint](https://massive.com/docs/rest/stocks/corporate-actions/dividends)
uses inclusive ex-dividend-date queries and returns every distribution type.
The [splits endpoint](https://massive.com/docs/rest/stocks/corporate-actions/splits)
uses inclusive execution dates. Forward/reverse share ratios are `split_to /
split_from`, new shares per prior share. Cumulative historical adjustment factors
are retained in raw evidence and never used as event ratios.

[Massive's cash-field explanation](https://massive.com/knowledge-base/article/does-massive-adjust-historic-dividends-for-splits)
distinguishes original event-share `cash_amount` from the current-share restatement
`split_adjusted_cash_amount`. D6 uses original cash only and records
`cash_basis=original_event_share`. Both original raw fields remain accessible
through immutable row pointers. USD recurring ordinary cash distributions are
supported identically for XOM and XLE. Special, supplemental, irregular, unknown
and unrecognized distributions remain classified rows with blocked economics;
there is no recurring-only acquisition filter.

Every row has exact decimal128(28,12) values, nullable dates, a raw-record hash,
provider event ID when supplied, deterministic action key, verification state,
and all retained source references. Dates are preserved without shifting a
non-session action to another date. Values outside representable precision,
nonpositive amounts/ratios and direction inconsistencies block dependent effects.
A 2:1 split is 2, a 1:2 reverse split is 0.5, and 1:3 is blocked because 1/3 cannot
be represented exactly. No rounding or price-return calculation occurs.

The action key is the canonical raw-record hash, scoped by instrument/dataset.
Exact duplicate records merge row pointers. Conflicting records under the same
provider ID block every candidate, including candidates on different dates.
Anonymous competing candidates and equivalent economics under different IDs are
ambiguous and cannot sum. Distinct identified, economically different cash events
may add in verified prior-share units; overflow blocks the aggregate.

Original cash becomes `prior_share_cash` only when its split-date coverage is
complete and its event is supported. Simultaneous split/cash events remain
`ambiguous_action_units`: this provider contract alone does not establish their
relative share basis. Multiple share changes on one date likewise remain
unresolved. There is no ad hoc override accepting unverified ordering. An
independently evidenced resolution mechanism is a follow-up if such data occurs.

Missing or malformed pay metadata changes payment readiness separately from
otherwise-valid ex-date economics. D6 never uses pay/record/declaration dates to
move the event or manufacture missing payment metadata.

## Coverage and failure behavior

`action_coverage` has one row per requested symbol/endpoint/date partition.
Complete validated page chains, including successful empty responses, establish
request completion and endpoint access for that request. They **do not** prove
independent vendor event completeness, historical entitlement boundaries, or
absence of unqueried mergers, spin-offs and ticker changes. Those remain unknown.
`classification_complete` means returned records have recognized classifications;
recognized unsupported classifications can still block economics.

Denied, incomplete or absent queries do not become zero events. Their requested
interval is unavailable; `retrieved_at` is null when no complete page evidence
was selected. D6 widens this previously unused field's v1 nullability explicitly
in both the registry and row schema, so it cannot invent a retrieval timestamp.
`no_events=true` requires a complete empty query. Page-chain hashes bind each
coverage row to the selected task, snapshot, pages and retrieval timestamps.

The action report includes decisions/reasons and one transition record per
instrument/expected session. A transition considers calendar dates after the
previous expected session through the current session; it does not compress gaps.
Unknown coverage invalidates the affected interval. The first transition may
lack coverage before the requested start; no prehistory is inferred. Null cash
and split effects distinguish unknown or blocked economics from verified zero
cash and an identity split factor of 1.

Unsupported or unresolved share changes, unrecognized distribution classifications
and unexpected record fields block continuity from their effective
date onward. An unknown share-change date blocks from the affected query's start.
Unknown cash dates block their entire query interval. Non-session dates remain
unresolved; they never silently become usable on Monday. The report supplies
blockers for D7 to consume later; it does not calculate returns or assert historical
identity continuity. Existing D5 identity limitations continue to apply.

Integrity, symbol/query mismatch, malformed envelopes, missing source pointers,
invalid report/schema, and publication failures abort with safe
`normalization_failed` / exit 6. Recognized missing or unsupported economic data
saves a partial artifact with explicit blockers. Exit 0 means verified partial
publication, never a ready dataset.

## Storage and reproduction

D6 uses the existing private `data_root/normalizations/<input-derived-ID>/` store,
with a separate `d6_normalization` envelope/schema. D5 envelopes remain readable.
Seven typed tables, source selection, report bytes, logical hashes, counts and
cross-table links are checked before rename and again on every read. Catalog
publication follows fsync/atomic rename. A crash after rename leaves an orphan,
not an accepted artifact; no repair silently promotes it. Identical selected
inputs/runtime/code reproduce the same ID and logical hashes. Changed code,
contract, schemas or dependencies produce a new artifact. No D8 audit is forged,
no raw data enters Git/Actions, and `dataset_ready` remains false.

Run the locked installed-package suite with `python scripts/check_offline.py`.
D6 numerical cases and saved-source integration tests are in `tests/test_actions.py`.
Docker parity, D7 returns, D8 quality gates and later reports remain future tasks.
