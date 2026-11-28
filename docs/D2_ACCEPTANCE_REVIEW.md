# D2 acceptance review — 28 November 2026

Issue #5 / PR #19. Review disposition: implementation and sampled minute method
ready for owner review, conditional on final CI. The issue remains open until
review/merge. Source-method acceptance is narrower than full foundation readiness.

## Criteria and evidence

| Issue #5 criterion | Disposition | Evidence / limits |
| --- | --- | --- |
| Both identities, endpoint ranges and unresolved boundaries have sanitized evidence | Pass for sampled probes | Both identities verified; schema-validated capabilities for daily, summary, minute and current action routes. Original and follow-up raw acquisitions are verified offline. Exact cutoffs remain explicitly unresolved for unknown 403s. |
| Empty sparse actions do not invent oldest entitlement; pagination is not vendor completeness | Pass | Empty split/dividend success remains separate from denial. Boundaries use nonempty observations and only explicit entitlement brackets. Regression tests retain these distinctions. Full interval coverage is D4/D6. |
| Recent, DST and early-close diagnostics support the selected method; ambiguities block | Pass for minute proxy v2 | Eight symbol/session checks pass across ordinary, both DST sides and early close. The follow-up supplies verified early-close boundaries. The method explicitly defines a bar-window proxy, keeps summary discrepancies, and blocks missing/invalid/adjusted/incompatible evidence. Exact auction and daily-summary equivalence remain unverified. |
| Existing subscription only; no fabricated timestamps; inaccessible checks pending | Pass within recorded scope | Two prior bounded live runs, no live request during completion. No provider/host switch, upgrade, bulk download or alternate credential/cache. Unknown denials remain unknown; exact print times and causal availability remain null/unknown. |

## Source choice rationale

The reviewed foundation plan section 4 permits a minute fallback if daily source
semantics cannot be established. The provider's custom-bars docs define
qualifying-trade prices and interval-start timestamps. Daily-summary docs do not
establish an exact execution timestamp or closing-auction equivalence. Therefore
D2 selects the opening-minute open and final scheduled-minute close as a named,
unadjusted proxy. It does not assert that daily and minute sources have identical
semantics or that their numerical differences are errors. The exact cause of
observed differences is unresolved; those differences stay in the report.

This corrects the former automatic equality gate. Method-specific invariants
remain strict: compatible identity and frozen session, allowed complete response,
unadjusted envelope, positive prices, unique grid-aligned in-session timestamps,
and both scheduled boundaries. D5/D8 still check full economic consistency and
coverage. Interior missing minutes are visible and do not silently shift the
opening or closing observation.

Contract: `regular-session-method-v2`. Changing the source or boundary convention
requires a different version and new evidence. No official auction price,
executable fill, or historical next-open availability is certified.

## Reproducible evidence

Commands from the Drift root after installing the current package:

```sh
drift-data review-probes --config configs/data_v1.toml \
  --probe 68b05398333f4080a6982aaf35f10a8c \
  --probe 2ab818ee0c2548789712f06636207176
```

Assessment ID:
`f43eeadf4bed3791219a89135f07a2d1057ad3db8b98253239aacc38d35ed7f5`.
Method `candidate_verified`, eight passing boundary checks, zero network
requests, original states unchanged, `foundation_ready=false`. All eight summary
comparisons differ and remain in diagnostics with signed deltas and source refs.
The early-close samples contain 210/210 minute bars for each symbol.

Both captured implementation fingerprints were independently recomputed using
source from local Git commits plus the pinned installed dependency versions:
original `4153cd44441e`; follow-up `e1c70dfee8c0` (same implementation as
`6ec0fd38b497`). Offline review retains those fingerprints and reparses raw data
under its own new fingerprint. Checksums provide integrity, not cryptographic
provider authenticity. The partial follow-up's queue remains partial; only its
completed outcomes are used. Latest captured as-of selects repeated intervals,
without implying the newer result was available during the original run.

## Availability and unresolved capabilities

The November 13 changelog says stock end-of-day data release at 20:15 ET;
the Basic FAQ still says midnight. New probes use the prior Eastern calendar day
and validate actual response availability. The next-day follow-up succeeds;
the same-day request was before either documented release time. An exact evening
release time or account tier is not certified. Provider corrections/finality and
historical causal availability remain unknown.

Current action endpoints and their observed fields are recorded. Empty splits
cannot prove event completeness. Unknown access failures do not establish the
oldest entitled session. No paid trade feed is required to accept the explicitly
limited minute proxy. Continuous price/action acquisition and quality gates
remain D4 onward; they must not silently assume absent actions mean zero.

## Verification and handoff

Final commands/results are recorded in STATUS.md. Regression coverage includes
summary differences, strict boundary/adjustment/timestamp checks, Eastern-date
selection, cross-run follow-up evidence, newer denial precedence, raw corruption,
wrong acquisition bindings, incompatible hosts/calendars and offline CLI behavior.
Network/DNS are disabled for tests and the final offline assessment.

After review and merge: close #5, mark PR/issue Done, sync main and begin #6 (D4).
Before merge: keep #5 open and use status:in-review. The existing board has only
Todo / In Progress / Done, so its items remain In Progress during review.

## Public contract references

Reviewed 28 November 2026:

- https://massive.com/docs/rest/stocks/aggregates/custom-bars
- https://massive.com/docs/rest/stocks/aggregates/daily-ticker-summary
- https://massive.com/changelog (13 November end-of-day release change)
- https://massive.com/knowledge-base/article/on-the-free-basic-plan-when-can-i-pull-the-previous-trading-days-data
