# D2 acceptance review prepared

Issue #5; PR #19; branch `codex/d2-subscription-probes`; baseline
`739facb541b5d5d57f58b9bfc621701cbc4df202`. Owner @ranasid17;
implementer Codex in this originating chat; no delegated agents.

The implementation is ready for review once the final CI checks pass. D2 remains
open until owner review/merge. D4 starts after that handoff. This packet verifies
a sampled source contract, not complete history, normalized actions or dataset
readiness. See D2_ACCEPTANCE_REVIEW.md for criterion-level evidence.

## Evidence collected

- Original probe `68b05398333f4080a6982aaf35f10a8c`: 80/80 planned queries,
  80 reserved HTTP attempts, 50 successful archived acquisitions. Its source
  fingerprint matches commit `4153cd44441e` and the pinned calendar dependencies.
- Follow-up `2ab818ee0c2548789712f06636207176`: 12 completed tasks and 12
  attempts, explicitly stopped at its invocation budget. Its remaining broad
  queue was not run and is not claimed complete. Fingerprint matches
  `e1c70dfee8c0` / documentation-only successor `6ec0fd38b497`.
- The next-day follow-up returned both symbols' early-close session with 210
  expected minute bars and both boundary bars. The original same-day denials
  remain preserved. No claim about the exact evening release time follows.
- Offline assessment `f43eeadf4bed3791219a89135f07a2d1057ad3db8b98253239aacc38d35ed7f5`
  verifies both runs and reinterprets their successful raw responses. It returns
  `candidate_verified` for the versioned minute proxy with all eight
  symbol/session diagnostic checks passing. Summary differences remain visible.

Original states/calendars/snapshots are not rewritten. The offline assessment
retains source-state hashes, captured as-of instants, implementation fingerprints,
all prior outcomes and the exact selected source references. It does not resume
old code. No additional live requests were needed to complete this review.

## Method and availability

Selected: `regular-session-method-v2` /
`unadjusted_scheduled_boundary_minute_proxy`. Opening-minute open and final
scheduled-minute close, clipped by bar start to `[scheduled_open,scheduled_close)`.
Missing/invalid boundary bars block this method. Exact print times, official
auction prices and promised execution prices remain unverified. The daily
summary is a separate diagnostic source; its equality is neither proof nor a
requirement for this proxy. The cause of specific price differences is not
claimed known.

New probes exclude the current New York calendar date, then select completed
exchange sessions. Provider availability is separately observed. The 20:15 ET
changelog and midnight Basic FAQ conflict; no account-tier or evening release
claim is inferred. This conservative policy works with the next-day evidence.

## Remaining uncertainties assigned to later packets

- Exact history cutoffs remain unresolved where 403 evidence is nonspecific.
  Documented plan windows are not account entitlements. Conditional boundary
  refinement remains implemented for explicit entitlement brackets.
- Point samples do not establish contiguous coverage; D4/D8 reconcile history.
- Empty splits are successful queries, not proof of complete event history.
  D4/D6 establish interval action coverage and supported classification/units.
- Identity aliases over full history, action economics, totals/returns, revisions
  and full dataset readiness remain D5-D12. `foundation_ready` stays false.

Private evidence is under `configs/data/probes/PROBE_ID/` and
`configs/reports/probes/PROBE_ID/`. The new review is under
`configs/reports/assessments/ASSESSMENT_ID/`. These ignored directories contain
account-specific reports and are never published to GitHub.
