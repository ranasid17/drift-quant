# Drift acquisition and D5 resumption plan

Status: approved by the owner on 9 December 2026; executed for acquisition and D5.
Results and remaining scope: RESUMPTION_HANDOFF.md and D5_ACCEPTANCE_REVIEW.md.
Prepared 9 December 2026. Approval authorizes this bounded run in this chat;
it does not reactivate or extend the expired overnight heartbeat.

## Starting evidence

- Repository /Users/sidrana/Projects/drift; branch codex/d5-normalization;
  draft PR31, head 24e670d. Retain draft status until D5 acceptance is met.
- Original acquisition b7169d1d91a64ad49d7738c908bbbd8c;
  plan ab1996a155fc369f9461c956032c83afdd95e309944787c49808bced8d9ccbc7.
- Last inspected: 84 reserved HTTP attempts; 82 complete partitions,
  2 quarantined, 1 incomplete, 1 pending. Reinspect before execution.
  The saved acquisition status says running, although the worker was stopped.
- Quarantined: XOM/XLE daily partitions p000025/p000049,
  2026-11-22..2026-12-08. Two observed timestamps per symbol were
  2026-12-06T21:00:00-05:00 and 2026-12-07T21:00:00-05:00;
  diagnostics report unexpected session/timestamp and missing December 8.
  Cause is unverified; do not relabel timestamps to make coverage pass.
- Unfinished: XLE p000084 dividends and p000085 splits,
  both 2026-11-29..2026-12-08.
- D5 currently has an initial typed Parquet adapter and frozen-calendar
  normalization. Local installed-package offline suite: 159 passing tests.
  This is partial implementation, not D5 acceptance or dataset readiness.

## 1. Verify the checkpoint offline

Confirm no acquisition/doctor worker is active, retain the shared invocation lock
and dispatch ledger, and verify sufficient disk space (stop below 5 GiB).
Verify hashes, bindings and diagnostics for all completed/quarantined sources;
inspect the incomplete partition for a fully saved page chain recoverable without
network. Inspect actual installed source/dependency fingerprints, not just paths.
Use the preserved acquisition runtime and source archive unchanged. Use the
separate D5 environment for development; never modify the live worker's package.
Record current attempt counts, source revisions, and actual child PID accurately.

If integrity/fingerprint verification fails, stop live work and report the cause;
continue independent offline D5 work. Do not waive the fingerprint check, rewrite
original manifests/state by hand, patch the frozen runtime, or redownload all
completed partitions under a new plan.

## 2. Prove the intended resume behavior before going online

Use isolated synthetic fixtures to verify that completed partitions cause no
network dispatch; a durable completed chain is recovered; quarantined partitions
receive a new immutable attempt; old snapshots remain referenced; and budget,
interruption, lock and rate-ledger behavior is retained. Run relevant acquisition
checks and dependency/source checks in the frozen environment.

The current resume implementation retries non-complete partitions, including
quarantined ones. For this run, approve that behavior deliberately: one bounded
resume invocation, with one task traversal, including the two quarantined daily
partitions. A repeated anomaly remains quarantined and ends investigation at
that evidence; do not automatically call resume again. This avoids introducing
a source migration or bypass merely to finish two pending queries.

## 3. Download the remaining bounded work

Use explicit online resume of the original acquisition under its original
frozen source and dependencies. Keep scope XOM/XLE, USD, daily bars and all
returned actions, 2024-12-09..2026-12-08, existing subscription only. No new minute
requests; retain existing minute evidence.

At the observed checkpoint the expected task traversal is at most four tasks:
two explicitly approved daily retries and the unfinished XLE action queries.
Recovery may remove an action request if its page chain is already durable.
Pagination and transport retries count toward the same budget.

- One worker, same data root, durable minimum 12-second dispatch spacing,
  maximum five requests/minute. No concurrent doctor or alternate-root workaround.
- New invocation cap: min(20, 200 minus all prior requests for this acquisition).
  At 84 prior reservations, at most 20 additional attempts and 104 cumulative.
- New live invocation deadline: 15 minutes from actual dispatch-run start.
- No automatic second invocation, refresh loop, paid upgrade or alternate provider.
- Stop live work on authentication failure, storage/integrity failure, budget or
  deadline. Preserve denied outcomes; do not infer subscription limits from an
  unexplained 403. Existing transport retry limits still apply.
- Preserve sanitized raw pages, source lineage and every original snapshot.
  Keep licensed raw data/reports private and ignored; never log credentials.

After dispatch ends, reopen sources offline and write a private report of
requested/observed coverage, action query completion, gaps, quarantine, exact
attempt counts and source IDs. Do not equate an empty successful action query
with independently verified event completeness. No dataset-ready claim.

## 4. Investigate the daily timestamp anomaly

Compare stored numeric timestamps, endpoint contract, requested bounds,
timezone conversions and frozen sessions against current official provider
documentation. Compare any new retry evidence with the original immutable pages.
Treat a provider issue, a documented timestamp convention, and a local validation
bug as separate hypotheses until evidence distinguishes them.

Do not silently shift dates, fill December 8, trim requested bounds or admit
quarantined rows. If a code correction is supported, implement it with independent
fixtures and explicit transform/contract versioning in a reviewable change;
retain the original diagnostics and report before/after interpretation. If the
cause remains unresolved, leave affected rows unavailable and continue D5 with
explicit gaps. No repeated live experiments in this run.

## 5. Complete D5 in PR31

Proceed sequentially with bounded commits, recording limitations and tests:

1. Verified-source adapter: consume selected D4 plans/snapshots, bind host,
   endpoint, ticker, adjustment, dates, calendar, page hashes and row pointers.
   Reject corrupt/foreign evidence. Preserve quarantined evidence as exclusions.
2. Instruments, conservative evidenced aliases and vendor bars: exact decimals,
   positive finite OHLC, coherent ranges, nonnegative volume, deterministic
   duplicate handling with conflicts excluded and all provenance retained.
3. Expected session-price spine: 501 sessions x 2 instruments = 1002 rows for
   these bounds, including unavailable rows. Use regular-session-method-v2 only
   with verified minute evidence, [open, close), scheduled first/final minute
   boundaries, null exact print times and explicit validity/reasons. Keep vendor
   daily OHLCV independent; it cannot silently supply regular-session proxies.
4. Deterministic typed Parquet and partial normalization manifest: stable logical
   hashes, source selection/transform identity, cross-table keys and counts,
   atomic staging and verified rereads. Add an explicit partial-artifact storage
   boundary if needed; do not fabricate a D8 audit to reuse dataset publication.
5. Rebuild offline from cached real sources, preserving the original early-close
   sample and proving logical equality. Keep complete provenance and gap counts.

Required validation includes DST/holiday/weekend/early-close fixtures, missing
boundary minutes, outside-session bars, decimal precision/overflow, duplicates
and conflicts, malformed/corrupted provenance, deterministic shuffled input,
full expected spine, and failure during publication preserving previous output.
Run focused tests followed by the installed-package offline suite, dependency
checks, GitHub Actions and CodeQL for the final PR head. Local historical output
is acceptance evidence, not an uploaded public CI artifact.

## 6. Tracker and handoff

Update issue30 acquisition progress and issue7/PR31 metadata and Project3 status
with accurate completion, limitations and links. Preserve historical records;
append current status instead of presenting the expired run as still active.
Use the scoped GitHub App for PR/issue writes, retain ranasid17 as reviewer,
and verify the Development link. Keep PR31 draft if any D5 acceptance work
remains; do not merge, approve, or close implementation issues automatically.

Leave a concise handoff containing revisions, exact passing/failing checks,
private artifact paths, source IDs, request totals, unresolved gaps and next steps.
Stop after this acquisition/D5 packet. D6 and later, models, signals, portfolios
and backtesting are outside this run. Leave the old heartbeat paused; this plan
does not create a recurring schedule or promise unattended execution after the
active chat/process ends.

## Acceptance for this run

- Completed historical sources are verified and retained without bulk refetch.
- The approved bounded resume either finishes eligible pending work or leaves
  explicit durable failures; no unrecorded dispatch or retry loop.
- Every daily anomaly has preserved evidence and an explicit disposition.
- PR31 is either backed by all D5 acceptance evidence and ready for owner review,
  or remains an accurate draft with specific outstanding work.
- Reports/tracker agree with stored evidence; no false data readiness claim.
