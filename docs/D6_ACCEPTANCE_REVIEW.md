# D6 acceptance review — 10 December 2026

Issue #8 is implemented on `codex/d6-action-normalization`, PR #34. This is
corporate-action normalization only. Owner approval/merge is still required;
D7 returns and later gates have not run. Details/commands: [ACTIONS.md](ACTIONS.md).

| Issue criterion | Implementation and evidence |
| --- | --- |
| Forward/reverse ratios distinct from cumulative factors | Exact split_to/split_from; numerical oracles 2 and 0.5 deliberately include a different cumulative factor. Nonterminating precision and inconsistent directions block. |
| XLE distributions treated like XOM; no recurring-only filter | Both symbols consume all saved action query pages. Unsupported classifications remain rows with blocked effects. Unit tests exercise XLE and every distribution classification. |
| Missing pay date separate from ex-date economics | Missing pay metadata leaves supported ex-date cash usable while payment_metadata_ready is false; dates remain unchanged. |
| Duplicate conflicts and multiple cash events | Exact duplicates merge pointers; conflicting IDs/dates, anonymous candidates and equivalent economics under different IDs never sum. Distinct identified cash events add exactly after unit checks. |
| Unknown currency/units and simultaneous actions | Non-USD/missing currency, invalid precision, unexpected fields, same-day split/cash and multiple share changes block dependent effects. No unsupported ordering override. |
| Unsupported events and continuity | Share changes and potential identity changes in distribution/unknown fields block from effective date onward. Unknown action dates block query intervals; unknown share-change dates block from query start onward. |
| Query coverage versus independent assurance | Four symbol/endpoint streams retain partition coverage, page-chain hashes and complete/empty/unknown distinctions. vendor_event_completeness and historical_availability remain unverified/unknown. |
| Storage, reproduction and failure behavior | Separate D6 envelope; seven typed tables; strict report schema; cross-table/source links; corruption rejection; deterministic repeated build; crash-after-rename orphan rejected. Original D5 still reads unchanged. |

## Final local evidence

The installed-package suite passes **201 tests** in 56.779 seconds, with inherited
DNS/socket guards and provider credentials removed. D6 adds 24 tests across
numerical, uncertainty, report integrity, source lineage and publication behavior.
The D5 unsupported-table test now rejects the still-unimplemented returns table;
D6 action tables are intentionally available. Dependency inventory, pip consistency
and diff-whitespace checks pass. No dependencies or lock versions were changed.

Final-source real-data acceptance used the original saved acquisition
`b7169d1d91a64ad49d7738c908bbbd8c`, primary plan
`ab1996a155fc369f9461c956032c83afdd95e309944787c49808bced8d9ccbc7`, and preserved
minute acquisition `a7e184357cc94eac8dcee7e7a8da76cc`. The scope remains XOM/XLE USD,
2024-12-09..2026-12-08. **Zero provider requests** were made. Acquisition journals
were byte-identical before/after, and the original D5 artifact remained unchanged
and readable. All real action row pointers were re-read and their raw-record hashes
verified against the saved source.

Two network-blocked builds reproduced artifact
`7aa70b96d308a8ca03057bd6bff78625492044d67c3f93750c2cd76bc71b2c6a`:

| Output | Count |
| --- | ---: |
| Instruments / observed aliases | 2 / 4 |
| Expected sessions / session-price rows | 501 / 1002 |
| Vendor daily and preserved minute bars | 1422 |
| Normalized actions | 17: XOM cash 8, XLE cash 8, XLE forward split 1 |
| Complete action-query coverage rows | 36 |
| Action-only transition records | 1002 |
| Transitions with supported action effects | 1002 |

All 17 returned actions have supported economics under the versioned D6 contract;
there are no unresolved events in these selected responses. This does not prove
independent event completeness or historical identity continuity. Transition
validity describes action inputs only, not a valid return or executable price.
The saved minute sample still supports only one regular-session opening/closing
date per symbol. Daily bars retain their wider vendor scope.

Private evidence: `configs/reports/resumption/D6_VERIFICATION.json` and
`configs/data/normalizations/<ID>/`. These files/data are ignored and are not
uploaded. Cumulative original acquisition attempts stay at 88; original D4 daily
quarantines remain immutable. `dataset_ready=false`, publication is partial, and
no D8 audit has been created. Fresh final-head GitHub checks are recorded on PR34.
Docker/native parity remains a later packet, not an acceptance claim here.
