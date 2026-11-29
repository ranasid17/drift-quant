# D4 acceptance review

Issue #6 / PR #20. Review disposition: implementation and bounded local live
acceptance prepared for owner review, conditional on final offline/CI checks.
Keep #6 open until merge. Full-history execution is a separate explicit action.

| Issue criterion | Evidence | Limits |
| --- | --- | --- |
| All partitions have complete chains or explicit incomplete states; reject silent base truncation | Daily chunks <=31 calendar days, minute chunks exactly one session, explicit limit 5000; full pagination/page journals; truncation, missing-row, duplicate and range tests; both final live acquisitions complete | A provider-omitted bar without a limit signal remains a reported gap, not proof of why it is absent. Missing data never imply transport loss automatically. |
| Missing/denied action queries cannot mean zero actions | Denied actions retain typed failure with null diagnostic; successful empty queries separately record empty_no_events; no classification filter | Query completeness is not independent vendor completeness or supported action economics. D6 classifies/validates units. |
| Resume and refresh retain lineage and retrieval interval | Verified partition cache, root lock, shared dispatch reservations; incomplete chains restart page one; refresh allocates new acquisition/snapshot IDs and retains parent; actual process exit recovery test | Source/dependency/configuration changes prevent online resume; explicit new plan required. Retrieval spans retries/continuations, not a transactional vendor vintage. |
| Small integration explicitly online; mocks without secrets; incomplete acquisition cannot publish ready | Capped local smoke runs plus network-guarded suite. Raw publication requires every partition complete; dataset_ready is always false. Manual online workflow added with trusted-main/secret boundaries | Remote online workflow not run before merge/secret setup. No full-history download, normalized tables, total returns, model, backtest or Docker acceptance claimed. |

## Live acceptance and provenance

The final daily acquisition covers 60 scheduled sessions for both symbols, in
six daily partitions, plus two references and four corporate-action partitions:
12 requests. The independent early-close minute acquisition contains 210 bars
for each symbol, two references and four same-day action queries: 8 requests.
Both final runs use unadjusted data and existing-subscription access. One observed
dividend per symbol exercises a nonempty action path; split queries succeed empty.

Final IDs and local artifact paths are in D4_PROGRESS.md. The final local script
returned accepted with 20 reserved attempts across the two plans. The source
fingerprint is independently recomputed from commit 51c886f and pinned installed
dependencies. The initial capped smoke also succeeded; its earlier package
included an unused stale generated module. Its fingerprint is preserved and
accounted for, the build was cleaned, and the clean smoke replaced it as primary
acceptance evidence. Total real attempts across both invocations: 40.

Subsequent owner-only data/report-root permissions and sanitized SQLite error
handling are offline-tested final hardening. Cache verification under the final
package reparses all successful saved pages, binds exact host/path/query/config,
and compares coverage diagnostics. No additional downloads are needed for those
filesystem/error-only changes. Original states/raw evidence are unchanged.

## Focused failure coverage

- Multi-session daily batching, independent minute start, extended action bounds,
  deterministic plan identity, explicit end/as-of rejection and offline planning.
- Cache miss without credentials or network; corrupted raw page, wrong snapshot,
  and wrong latest-index binding fail closed.
- Budget/deadline stop, Ctrl-C, durable pagination prefix and page-one restart.
- Real child-process exit after raw publication, then recovery without refetch.
- Denied actions versus successful empty responses; identity gating per symbol.
- Duplicate/out-of-range bars, missing sessions/boundaries, oversized base counts.
- Independent refresh snapshots and parent lineage; code mismatch blocks online resume.
- Shared root-wide doctor/fetch lock and restored five/minute dispatch reservations.
- Installed Python/JSON sources match checkout; private runtime roots retain
  parent-directory permissions; CLI and smoke errors suppress sensitive text.

## Reproduce the local acceptance without network

After installing the package, run:

```sh
drift-data fetch --config configs/data_v1.toml --resume 1686535503994e51aab17f8f1671957a
drift-data fetch --config configs/data_v1.toml --resume a7e184357cc94eac8dcee7e7a8da76cc
```

Expected: status complete; requested source groups have coverage_complete=true;
dataset_ready=false. Neither command resolves credentials or contacts Polygon.
Full numerical normalization, supported corporate-action units, aligned total
returns and publication quality gates remain D5 onward. The full historical
run still needs explicit reviewed date bounds and an online invocation.
