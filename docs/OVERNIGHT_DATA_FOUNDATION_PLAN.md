# Five-hour data-foundation execution plan

## Authorization and fixed window

Owner: ranasid17. Execution: this Codex chat, sequential work, no subagents.
The owner requested autonomous work for five hours and chose daily history/actions
with existing minute samples retained. No further approval is needed for the
bounded implementation and acquisition below; human PR approvals/merges remain
reserved for the owner.

Start UTC: 2026-12-09T07:03:47.000Z. Hard stop UTC: 2026-12-09T12:03:47.000Z.
At the deadline, dispatch no new provider calls, persist incomplete work and write
the morning handoff. Do not extend the run, consume reset credits, buy usage, or
create a replacement schedule without the owner. Usage limits and automatic
approval review can still interrupt work; preserve progress and report blockers.

Baseline: merged PR29, main 7fb06bb. PR24 security fixes are merged; main tests,
CodeQL and inventory submission passed and zero Dependabot alerts were open at
verification. The bot helper is configured as rana-codex-agent[bot].

## What remains after acquisition

D5 (#7): identities/aliases, frozen sessions, vendor bars and evidenced session
price references. D6 (#8): split/distribution normalization and action coverage.
D7 (#9): adjacent-session total returns and aligned pair. D8 (#10): quality audit
and readiness gates. D9 (#11): offline HTML report. D10 (#12): reproduction and
revision comparison. D11 (#13): Docker/native parity. D12 (#14): final acceptance.
Tonight prioritizes acquisition and D5; D6 is conditional stretch. D7-D12 are
subsequent work, not promised overnight. No models/signals/portfolios/backtests.

## Frozen data scope and operational limits

- XOM/XLE, USD, existing subscription only. Request 2024-12-09..2026-12-08,
  daily bars, all returned dividends/distributions and splits, and identities.
- Preserve every existing raw snapshot and minute sample. Do not run new minute
  acquisitions or silently substitute daily bars for the accepted minute method.
- Read-only preview: 86 minimum requests, 501 expected sessions per symbol,
  approximately 17 minutes at five requests/minute without failures/pagination.
  This is a request estimate, not proof of entitlement or complete coverage.
- One live worker. Respect the shared D2/D4 lock and durable 12-second dispatch
  spacing. No separate-root/host rate-limit workaround and no simultaneous doctor.
- Total overnight provider ceiling: 200 attempted HTTP requests including pages,
  retries and resumes; one bounded acquisition invocation initially. Set a
  45-minute acquisition deadline and never exceed the overall hard stop.
- 401/authentication failure: stop live work. Unknown 403 is recorded as denied,
  not a measured subscription boundary. No tight-loop resume of denied tasks.
  Empty successful actions mean no returned events, not assured vendor completeness.
- Preserve gaps and requested bounds, including unavailable latest data. No fill,
  gap compression, silent trimming, alternate credential/provider or paid upgrade.
- Preflight verified >100 GiB free; stop writes safely if free space falls below
  5 GiB. Do not delete old datasets, snapshots, environments or user files to proceed.
- Runtime provider credential is available; never print it, copy it into GitHub,
  or search QUSA for other credentials. Keep raw data/reports ignored and private.

## Phase A: preflight, frozen acquisition and bookkeeping (first 45 minutes)

1. Finish PR29/#28 merged labels/project status and D4/#6/PR20 tracker drift.
   Preserve historic evidence; append current status rather than rewrite history.
2. Capture baseline Git SHA, lock hash, installed package/source fingerprint,
   platform, start/deadline and approved dates in a private overnight state file.
3. Create a dedicated temporary Conda acquisition environment and install a clean
   archive of merged baseline with binary/hash-required dependencies. Never update
   that environment while acquisition is running. Use a separate environment for
   D5 development so changing source fingerprints cannot strand an acquisition.
4. Freeze an offline daily plan, record plan ID/estimate, then run explicit-online
   fetch against configs/data_v1.toml with max-attempts 200 and deadline 2700s.
   Checkpoint acquisition ID, counts, latest errors and remaining request budget.
5. Reopen completed artifacts offline and verify manifest/page hashes, identities,
   row counts and every requested session/partition. Produce acquisition summary
   even when incomplete. Acquisition completeness never means dataset_ready=true.
6. On provider/storage blockers, preserve evidence and continue offline D5 work
   using cached real samples and explicit synthetic edge fixtures. Never relabel
   synthetic results as live evidence or upload licensed data to public artifacts.

## Phase B: D5 implementation (#7, approximately hours 1-4)

Use codex/d5-normalization, a bot-authored PR linked to #7 in Development, owner
review requested, milestone/priority/area/role labels, Project 3 In Progress.
Keep one packet active; no merge or approval as owner/bot.

Bounded tasks:
- D5a: choose and hash-lock one Parquet writer (prefer PyArrow 26.0.1 after
  validating official CPython 3.15 macOS arm64 and Linux amd64 wheels). Keep
  requirements.lock, requirements.txt, project pins and installed checks aligned.
  No Python downgrade or source compilation. If binary support fails, report the
  blocker and complete pure transforms/tests without claiming Parquet acceptance.
- D5b: consume D4-selected manifests and hash-verified raw pages. Validate endpoint,
  ticker, date, adjustment, frozen calendar and JSON-pointer/page provenance.
  Normalize instrument records, conservative aliases, sessions and vendor bars
  into explicit schema/Arrow types; canonical ordering and exact decimal rules.
  No inferred historical aliases or historical causal availability.
- D5c: generate two rows per expected calendar session, including invalid/missing
  rows. Preserve vendor daily OHLCV scope independently from regular-session
  prices. Use regular-session-method-v2 only where minute evidence exists:
  [open,close), first scheduled minute open and final scheduled minute close.
  Missing minute coverage leaves session proxies unavailable. Exact print times
  remain null. Do not invent a daily execution-price contract for daily history.
- D5d: stage deterministic Parquet plus a D5-specific manifest/coverage summary,
  verify files and cross-table keys/counts, and publish atomically through the
  existing storage boundary. A D5 artifact is partial: no D8 audit/ready marker
  or audit stub claiming full readiness. Source selection and transform version
  determine identity; preserve old acquisitions and normalization artifacts.

Required meaningful checks: ordinary/holiday/weekend/DST/early-close timestamps;
independent schedule fixtures; outside-session bars; absent first/final minute;
positive finite prices and coherent OHLC/volume; duplicate retention/conflict
quarantine; exact decimal overflow/precision failure; all 1002 expected rows for
the full requested two-symbol spine; source-pointer integrity; corrupted input
failure; shuffled-input determinism; offline rebuild/logical hash equality; atomic
failure leaves prior outputs intact; original real early-close sample retains
210 minute boundaries. Tests must not require networking or credentials.

Gate: focused tests plus full installed-package offline suite, dependency checks,
fresh PR CI and CodeQL pass. Record code hash, commands, results, limitations,
source IDs and data evidence. Mark In review only when accurate; never close #7
or mark Done before human review/merge. If unfinished, keep a clean draft PR with
precise remaining tasks; do not sacrifice validation to claim completion.

## Phase C: optional D6 (#8, only after D5 checks pass and time remains)

Begin a separate stacked draft branch/PR based on D5; declare the unmerged D5
PR dependency explicitly. No main merge. Keep D5's tested deliverable isolated.
Use exact original cash units and split ratios, preserve all action classes and
raw provenance, distinguish duplicate identity from conflicting economics,
retain unknown currency/unit/order as blockers and never sum conflicts. Cover
ordinary/special USD cash, 2:1 and 1:2 splits, missing pay dates, simultaneous
cash/splits, unsupported distributions and identity-changing continuity blocks.
Query-complete action coverage is distinct from independent vendor completeness.
Do not implement return calculations, D7, signals or a backtest tonight.
If time is short, leave documented fixtures/contracts and a draft, not rushed code.

## Morning handoff (reserve final 20-30 minutes)

Write docs/OVERNIGHT_HANDOFF.md and a private run record under
configs/reports/overnight/. Include acquisition IDs/plan/source revisions, bounds,
requested/observed rows per ticker and endpoint, gaps/denials, total reserved
attempts, paths to private reports, PR links/review order, exact passing/failing
checks, commit hashes, unverified claims and next commands. The handoff must be
useful even if the run stops early for credentials, permissions, quota or sleep.

No guaranteed promise to finish all phases. Preserve a reviewable morning result
and stop on time. No new recurring work beyond this five-hour authorization.

## Continuation mechanism

Use a thread heartbeat every 15 minutes within the fixed window; no new chat,
no replacement cron job, no subagents. Read this plan and the checkpoint before
continuing. Resume only the recorded active packet/operation; avoid duplicate
fetches, PRs or processes. If a job is already running, inspect it and do independent
offline work rather than starting another. At deadline write the final handoff,
stop safely, and disable this heartbeat. Stay quiet while there is no actionable
change; report a meaningful blocker/completion or the final result.
