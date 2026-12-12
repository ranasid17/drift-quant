# Implementation status

## D0 — merged and done

**Python-version update:** The owner requested Python 3.15 and Conda after
the original 3.12 testing. The project and CI now target Python 3.15; the
3.12 results below are historical evidence, not 3.15 verification. The
locked dependencies have Python 3.15 macOS arm64 wheels. Python 3.15 CI and native macOS arm64 Conda verification both passed.
See the native verification below and D0.5 in DECISIONS.md.
PR #15 merged on 27 November 2026; issue #2 is closed and marked done.

Date: 26 November 2026 (America/Chicago). Human owner: @ranasid17.
Implementer: Codex in the originating quant chat; no delegated agents.
Issue: https://github.com/ranasid17/drift-quant/issues/2
Tracker: https://github.com/ranasid17/drift-quant/issues/1
Branch: `codex/d0-data-foundation`.
Verified baseline: `bbaf2e48af0c39bfd7bd1848d8319628bc02b58f`.
Remote: `git@github.com:ranasid17/drift-quant.git`.
Current checkout: `/Users/sidrana/Projects/drift`, beside QUSA.

### Delivered

- Installable `src/drift_data` package and offline `drift-data` CLI.
- Strict TOML config with XOM/XLE/USD scope, schema version 1, safe errors and
  relative storage paths. Validation creates no output directories.
- Packaged machine-readable table registry and 13 JSON Schema row contracts,
  including aliases, typed lineage, nullability, compound keys and declared
  relationships. Cross-table integrity/economic validation remains D5-D8.
- Shared capability/lifecycle/reason/exit enums and input-only build identity.
- Hash-locked runtime/build dependencies; no statistical/model packages.
- Exact approved-plan import and provenance hash; README, contract notes,
  ignore rules, credential-name-only example, pinned offline CI workflow.
- Network-guarded tests covering installed CLI/imports, config failures,
  packaged contracts, strict missing/zero/boolean semantics, finite numbers,
  build identity exclusions, secret-safe errors, provenance and ignore rules.

### Verification evidence

Tested host: macOS arm64, Python **3.12.14** from the bundled runtime, fresh
venv `/private/tmp/drift-d0-build`. Commands executed from the Drift root:

```sh
/private/tmp/drift-d0-build/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
PIP_NO_INDEX=1 /private/tmp/drift-d0-build/bin/python -m pip install --no-deps --no-build-isolation .
/private/tmp/drift-d0-build/bin/python scripts/check_offline.py
/private/tmp/drift-d0-build/bin/python -m pip check
/private/tmp/drift-d0-build/bin/drift-data --help
/private/tmp/drift-d0-build/bin/drift-data validate-config --config configs/data_v1.toml
git diff --check
shasum -a 256 docs/DRIFT_DATA_FOUNDATION_PLAN.md
```

Results: **16 tests passed**; no broken dependency requirements; CLI help exits
0; valid config exits 0; invalid CLI configuration exits 2 without submitted
values/private paths. Tests launch from outside the source root and exercise
the installed package and packaged schema resources. Socket connections and
DNS are disabled in test Python processes and subprocesses. Dependency
bootstrap used PyPI; project installation used `PIP_NO_INDEX=1` and no build
isolation/dependency resolution.

Plan SHA-256:
`b85f66c1c336f794d882a69025256da200e0978a22a3462ad5247b1344d0d4e8`.

### Merge and remaining phase gates

Merged PR: https://github.com/ranasid17/drift-quant/pull/15.
Merge commit: `ffb09235e959db4f6b7fbd24a2b040df9ac12a9e`.
D0 issue #2 and PR #15 carry `status:done`; their board items are Done. The first
remote run failed workflow parsing before any jobs because a colon-bearing
command was a YAML plain scalar; changed it to a block scalar and validated
the YAML locally. Replacement push and pull-request CI both passed on Linux
for code commit `1b4503c` (16 tests). Evidence:
https://github.com/ranasid17/drift-quant/actions/runs/45946797305 .
This handoff-only update does not change runtime or test code; consult the PR
for the latest workflow status.
Linux/amd64 and Docker have not been exercised locally; container acceptance
belongs to D11. Provider/identity/session/action semantics and subscription
entitlements remain unverified, as expected before D2. No real-data acceptance
or financial return computation is claimed.

Next: **D1 / issue #3 — safe provider transport**, mocked tests only; then
**D3 / issue #4 — immutable store**, before **D2 / issue #5 — live probes**.

## Current native Conda verification — 27 November 2026

Installed checksum-verified Miniforge 26.9.4-2 / Conda 26.9.4 alongside the old
Anaconda installation, without shell initialization. Created the native
`~/miniforge3/envs/drift` environment using conda-forge with Python 3.15.2.
The old base and seven named environment specifications were exported to a
private backup outside this repository; these are recovery specifications,
not full copies of installed package files. Original conda-meta histories and
shell startup/configuration hashes were checked unchanged afterward.

Executed from this repository:

```sh
~/miniforge3/envs/drift/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
PIP_NO_INDEX=1 ~/miniforge3/envs/drift/bin/python -m pip install --no-deps --no-build-isolation .
~/miniforge3/envs/drift/bin/python -m pip check
~/miniforge3/envs/drift/bin/python scripts/check_offline.py
~/miniforge3/envs/drift/bin/drift-data validate-config --config configs/data_v1.toml
```

Results: Python **3.15.2**, **arm64**; all **16 tests passed**; no broken
dependencies; configuration valid. Activation through Miniforge's conda.sh
was also verified in an isolated zsh session. Linux Python 3.15 CI previously
passed at commit `8b3deb2`. Docker remains D11 scope.


## D1 — merged

Date: 27 November 2026 (America/Chicago). Human owner: @ranasid17.
Active implementer: Codex in this originating quant chat; no delegated agents.
Issue: https://github.com/ranasid17/drift-quant/issues/3
Branch: `codex/d1-provider-transport`.
Draft PR: https://github.com/ranasid17/drift-quant/pull/16 .
Baseline: merged D0 `ffb09235e959db4f6b7fbd24a2b040df9ac12a9e`.
PR #16 merged in commit `fbd11488c37ecaa0f1c22196a11ce290edf5b15c`;
issue #3 and PR #16 are marked done on the project board.

Delivered `src/drift_data/provider/{auth,errors,http,sanitize,transport}.py`:
runtime credentials, stdlib verified HTTPS, exact XOM/XLE endpoint allowlist,
explicit online opt-in, sequential rate limiting, bounded retries/deadlines,
secure same-host pagination, versioned response envelopes, redacted page
evidence, source/storage hashes and observed coverage. No new dependencies.
Changed `tests/test_transport.py`, the offline import test, README and decision
documentation; the approved plan and D0 schemas remain unchanged.

Verification on installed package, Python 3.15.2 macOS arm64, from repo root:

```sh
PIP_NO_INDEX=1 ~/miniforge3/envs/drift/bin/python -m pip install --no-deps --no-build-isolation .
~/miniforge3/envs/drift/bin/python scripts/check_offline.py
~/miniforge3/envs/drift/bin/python -m pip check
git diff --check
```

Result: **54 tests passed** (16 foundation + 38 credential/transport/adapter
tests), including synthetic TLS-adapter dispatch, truncation, caps, retries,
credential redaction and adversarial pagination. No real API credentials,
market-data requests, subscription probes or downloads were used. Provider
authentication documentation was read publicly; endpoint compatibility,
entitlements and historical coverage are not live-verified. The transport is
library-only; there is no fetching command or persistence yet. Exact behavior,
failure codes and D3 integration constraints are in PROVIDER_TRANSPORT.md.

Next packet after review/merge: **D3 / issue #4 — immutable raw store**.
D2 / issue #5 may use live provider probes only after D3 can preserve evidence.
Docker remains D11; no model, signal, portfolio or backtest work is included.

Packaging verification: initial Linux CI caught the global `credentials*`
ignore rule excluding the source module. Renamed it to tracked `auth.py`
without weakening private-file ignores. Installed a clean `git archive HEAD`
tree and reran all 54 tests successfully against that installed package.
Review uses `status:in-review`; project issue/PR remain In Progress because
the current board has Todo / In Progress / Done. Do not mark Done before merge.


## D3 — initial delivery merged; completed by PR #18

Human owner: @ranasid17. Implementer: Codex in this chat; no delegated agents.
Issue: https://github.com/ranasid17/drift-quant/issues/4
Branch: `codex/d3-raw-store`; baseline `fbd11488c37ecaa0f1c22196a11ce290edf5b15c`.

Implemented local raw attempt archives, lineage and checksums, resume,
incomplete-attempt evidence, verified JSON pointers, dataset storage envelopes,
audit sidecars, bounded writer locks, catalog-last publication and discrepancy
reporting. API/format and explicit limitations: `docs/STORAGE.md`.
Changed `src/drift_data/storage/`, `tests/test_storage.py`, `docs/STORAGE.md`,
and this status file. Offline synthetic data only.

Native macOS arm64 / Conda Python 3.15.2 verification:

```sh
PIP_NO_INDEX=1 ~/miniforge3/envs/drift/bin/python -m pip install --no-deps --no-build-isolation .
~/miniforge3/envs/drift/bin/python scripts/check_offline.py
~/miniforge3/envs/drift/bin/python -m pip check
git diff --check
```

67 tests pass, including mocked replay, corruption, failed-chain restart,
locks, and failures before/after publication. These simulate filesystem errors;
they do not verify actual power loss, remote filesystems or Windows. The storage envelope now includes a D0-schema-validated dataset manifest, and
page metadata includes a D0-schema-validated raw request row. The audit is not
a semantic readiness verdict; all capabilities remain blocked until D8 owns
quality enforcement. Caller-supplied source links and row counts need downstream
validation before production use.
D2 live capability probes remain next after D3 review/merge. No live credentials
or provider calls were used.


## D3 follow-up — merged and accepted

Issue #4 is closed after PR #18 merged; PR #17 is the initial delivery. Active implementer: Codex in this
chat; owner @ranasid17; no delegated agents. Branch `codex/d3-durable-pages`,
baseline `405f4dfec1f6aa2bd33fafe11a2f405c2d968e62`.

Review disposition and criterion-level evidence: D3_ACCEPTANCE_REVIEW.md.
Added a synchronous transport page callback, storage-integrated acquisition
and verified incomplete journals. Added storage_process_worker.py and
test_storage_interruptions.py for real child exits, restart and competing
publishers. Updated STORAGE.md and PROVIDER_TRANSPORT.md with the mandatory
D2/D4 acquisition boundary. No live requests or real keys used.

Installed-package macOS arm64 / Conda Python 3.15.2 checks:

```sh
PIP_NO_INDEX=1 ~/miniforge3/envs/drift/bin/python -m pip install --no-deps --no-build-isolation .
~/miniforge3/envs/drift/bin/python scripts/check_offline.py
~/miniforge3/envs/drift/bin/python -m pip check
git diff --check
```

Result: 74 tests passed, including child-process termination at four dataset
publication points, in-flight pagination interruption, two-process publication
contention, journal corruption, config mismatch and disk-write failure.
Capabilities remain blocked. After follow-up review/merge, close D3 and start
D2; source relationship/row-count semantics remain later consumer/quality work.
Process interruption evidence does not imply hardware power-loss support.


## D2 — implementation ready for review

Owner @ranasid17; implementer Codex in this originating chat; no delegated agents.
Issue #5 / PR #19; branch `codex/d2-subscription-probes`; baseline
`739facb541b5d5d57f58b9bfc621701cbc4df202`. Issue remains open pending review/merge.
Full acceptance rationale: D2_ACCEPTANCE_REVIEW.md. Evidence/progress: D2_PROGRESS.md.

Delivered explicit-online bounded doctor with durable D3 acquisition, pinned
frozen schedules, conservative next-day availability, per-endpoint observations,
unknown-denial handling, conditional refinement, private reports and the
`regular-session-method-v2` minute proxy. Added offline `review-probes` to
verify compatible historical runs and recompute diagnostics from raw snapshots
without changing old states, credentials or network access.

The original 80-query run and 12-query early-close follow-up are both retained.
Their implementation fingerprints match Git source; the combined offline
assessment passes all eight ordinary/DST/early-close minute-boundary checks.
Daily-summary differences remain diagnostic. Exact auction prices, print times,
evening release time, history cutoff and full continuous/action coverage remain
unverified; `foundation_ready=false`. No additional live requests were made
while completing this PR. D4 follows review/merge and owns bounded acquisition.

Verification on native macOS arm64 / Conda Python 3.15.2:

```sh
PIP_NO_INDEX=1 ~/miniforge3/envs/drift/bin/python -m pip install --no-deps --no-build-isolation .
~/miniforge3/envs/drift/bin/python scripts/check_offline.py
~/miniforge3/envs/drift/bin/python -m pip check
git diff --check
PYTHONPATH=tests/offline_guard ~/miniforge3/envs/drift/bin/drift-data review-probes --config configs/data_v1.toml --probe 68b05398333f4080a6982aaf35f10a8c --probe 2ab818ee0c2548789712f06636207176
```

All **110 offline tests passed** (46.252 seconds) against the installed package
with socket/DNS guards enabled, including subprocess checks. GitHub CI validates the pushed revision; see PR #19 for current checks. Offline review
exit 0; assessment `f43eeadf4bed3791219a89135f07a2d1057ad3db8b98253239aacc38d35ed7f5`;
method `candidate_verified`; zero HTTP requests. Dependency check and diff check
pass. The installed Conda package has been updated to the completion implementation.
The runtime raw data and account-specific reports remain ignored, outside Git.
Docker verification remains D11.


## D2 merged; D4 in progress — 28 November 2026

PR #19 merged at `6965c5b459caaeb4dfc375f3f8042627e36892a6`; issue #5 is
closed/Done. Earlier D2 review wording above is the pre-merge verification record.
D4 / issue #6 is now in progress on `codex/d4-daily-first-acquisition`.
Owner @ranasid17; implementer Codex in this chat; no delegated agents.
D4 progress and final acceptance evidence: D4_PROGRESS.md.


## D4 acceptance prepared — PR #20

Owner @ranasid17; implementer Codex in this chat; no delegated agents.
Branch `codex/d4-daily-first-acquisition`; issue #6. Implementation details and
live provenance: D4_PROGRESS.md / D4_ACCEPTANCE_REVIEW.md. CLI contract:
ACQUISITION.md. The user requested daily-first history with independent minute
retention. No full-history job has been started.

Implemented versioned offline planning, explicit-online bounded acquisition,
complete D3 pagination/journaling, per-source progress and coverage, cache/resume,
immutable refresh lineage, private control schemas and manual online smoke.
Doctor/fetch share one root-level rate ledger and invocation lock. Plan and state
contain package/dependency fingerprints and frozen request/calendar contracts.
Dataset readiness remains false; normalization/returns are later packets.

Final native installed-package result: **138 offline tests passed** in 27.818
seconds on macOS arm64 / Conda Python 3.15.2, including subprocess DNS/socket
guards and installed-source equality. Dependency and diff checks pass. Both
final cache reads exit 0 with networking blocked. Reverified all 20 primary
raw acquisitions and their source fingerprint against 51c886f. Scanned 1,119
runtime files (including decompressed pages): zero literal credential occurrences.
Runtime roots are 0700. Final-head GitHub CI is checked on PR #20. Local live
smoke uses the existing subscription and runtime credential only. Two capped
20-attempt runs (40 total) are retained; the clean-package acceptance is daily
`1686535503994e51aab17f8f1671957a` and minute
`a7e184357cc94eac8dcee7e7a8da76cc`, source revision 51c886f. Remote online workflow
requires trusted main and a separately configured secret; no credential was
transferred. D4 remains open until owner review/merge, then D5 is next.

## Overnight data-foundation run — 9 December 2026

PR20/D4 and subsequent GitHub hardening, dependency repairs and bot setup are
merged through main 7fb06bb. This five-hour run is authorized until 07:03:47 AM
Eastern. Scope: XOM/XLE daily history/actions for 2024-12-09..2026-12-08, preserving
existing minute samples; no new minute requests, model work or automatic merges.

The frozen daily acquisition is running under issue #30; plan
ab1996a155fc369f9461c956032c83afdd95e309944787c49808bced8d9ccbc7,
acquisition b7169d1d91a64ad49d7738c908bbbd8c. Preview is 86 minimum requests and
501 expected sessions per ticker. Coverage and completion are not yet claimed.
Private run/acquisition checkpoints are under configs/reports/overnight/.

D5 issue #7 is active on codex/d5-normalization / draft PR31. Initial commits
record the execution plan only; D5 implementation/tests remain pending. The
bounded tasks, acceptance gates and conditional D6 stretch are in
OVERNIGHT_DATA_FOUNDATION_PLAN.md. A 15-minute thread continuation schedule is
active only within this window. Morning evidence belongs in OVERNIGHT_HANDOFF.md.


## Approved resumption and D5 acceptance — 9 December 2026

This supersedes the overnight running/planning-only checkpoint above. The owner
paused that run, then approved docs/RESUMPTION_PLAN.md. Four additional provider
requests completed the bounded resume: 88 total attempts, 36 complete action
queries. Two daily partitions retain original legacy quarantines; D5 revalidates
them under the documented December 7 timestamp change, without rewriting raw
states. Both symbols have 501 daily observations in the requested interval.

D5 implementation is complete for review in PR31 / issue7: verified source/row
provenance, typed identities and observed aliases, 501 frozen sessions, 1422
vendor bars, 1002 expected session-price rows, explicit gaps, deterministic
Parquet, partial atomic publication and offline reproduction. Preserved minute
samples support one regular-session opening/closing date per symbol. Daily
wider-scope values never substitute. Dataset readiness remains false.

Native installed-package acceptance: 177 offline tests passed in 44.381 seconds;
dependency inventory, pip consistency and diff checks pass. The PR remains draft
until fresh final-head offline/CodeQL checks pass; its live review status is
recorded on GitHub. No owner approval/merge is performed by the agent. Project3
has Todo/In Progress/Done; status:in-review labels indicate prepared review while
items stay In Progress until human merge. The overnight heartbeat is paused.

Artifact: 6be19ef4274ea00171b02bf0b366391d77574c3d49e3c070f4ce9ed9947e7520.
Schema/commands: NORMALIZATION.md. Acceptance mapping: D5_ACCEPTANCE_REVIEW.md.
Evidence/next steps: RESUMPTION_HANDOFF.md. No D6 or later implementation started.

## D6 implementation — 10 December 2026

Owner merged PR31; main prerequisite revision is
5e0b391b93eb4a231369bcf6736ded9c70b7b024. Issue #8 is active on
codex/d6-action-normalization, implemented in this chat without subagents.
D6 adds offline action rows, explicit request coverage and conservative per-session
effects/blockers through `normalize --with-actions`; no D7 returns are implemented.
Contracts, scope, failure behavior and local commands are in ACTIONS.md.

Initial D6 verification passed 22 focused tests. Initial saved-source acceptance
reproduced 17 supported actions and 36 complete query coverage rows, with 1002
transition records, zero network requests and unchanged acquisition journals.
The final revision's installed suite, saved-data rebuild and fresh CI are pending;
those results will supersede this checkpoint before review readiness is claimed.
No new provider requests, minute acquisition, model work, approval or merge.

### D6 final local acceptance — PR34

This supersedes D6's initial pending checkpoint above. The installed offline suite
passes 201 tests in 56.779 seconds. Final-source saved-data builds reproduced
7aa70b96d308a8ca03057bd6bff78625492044d67c3f93750c2cd76bc71b2c6a, with 17 supported
actions, 36 complete query intervals and 1002 action-only transition records.
All source row pointers, unchanged acquisition journals and unchanged original D5
artifact were verified with network blocked; no provider requests were made.
Dependency inventory, pip consistency and whitespace checks pass. Full acceptance
mapping is D6_ACCEPTANCE_REVIEW.md. Fresh final-head offline/CodeQL results belong
on PR34 before it leaves draft. Issue #8 remains open pending human review/merge;
Project3 stays In Progress with status:in-review once checks pass. No D7 started.


## D7 daily-first implementation — 10 December 2026

Owner merged D6 PR34 and dependency PRs #32/#33; D7 starts from main `65c5d02`.
Issue #9 is In Progress on codex/d7-daily-returns. The owner prioritized daily
history and removed official exchange-close acquisition as a prerequisite.
Offline derive-returns adds daily_prices, returns and aligned_pair to a verified
D6 parent; minute session_prices retain their meaning. See DAILY_RETURNS.md and
D7_SCOPE_AMENDMENT.md. D8 readiness audits,
models and further acquisition are not part of this change. Final acceptance and
GitHub check evidence will be recorded on the PR before requesting review.


### D7 final local acceptance

Installed-package offline suite: 220 tests pass in 55.904 seconds (19 new D7 tests).
Dependency inventory, pip consistency and whitespace checks pass. Saved-history
acceptance rebuilt `2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f`
identically twice from D6 `7aa70b96d308a8ca03057bd6bff78625492044d67c3f93750c2cd76bc71b2c6a`:
1002 daily prices, 1002 returns (1000 valid), 501 pair sessions (500 valid return
pairs), one index segment per ticker. Networking was blocked, provider credentials
removed, and all acquisition state files plus original D5/D6 artifacts were
unchanged. Private evidence: configs/reports/resumption/D7_VERIFICATION.json.
Dataset readiness remains false; historical identity/event/delivery assurance is
not established by valid numerical returns. Fresh PR/push offline and CodeQL checks
are required before requesting human review. No D8 implementation started.

## D8 quality audit implementation — 10 December 2026

Owner merged D7 PR35 at main 20c61c2603b15c2a0936d75c8616bd2e203315f3.
Issue #9 is Done; issue #10 is In Progress on codex/d8-quality-audit.
D8 verifies captured source lineage offline and writes immutable quality.json,
issues.csv and coverage.csv sidecars with separate capability gates and safe
failure reports. Contracts/local commands: QUALITY_AUDIT.md. No D9 HTML, further
acquisition, models, signals, portfolios or backtests are included. The initial
real audit confirms complete daily measurements but retains incomplete-acquisition
and historical-identity blockers; final local/CI acceptance is pending.

### D8 final local acceptance

The final installed suite passes 244 tests in 73.453 seconds (24 new D8 tests).
Dependency inventory, pip consistency and whitespace checks pass. Final-source
saved-data audit c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f
reproduces report bytes exactly for D7 2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f.
It confirms 501 prices and 500 valid returns per leg, 500 valid pair returns,
complete supported action transitions, and 18 grouped findings (12 errors,
four warnings, two seed info). The default required gate returns exit 5 while
preserving the report. All 1,498 original hashed files are unchanged, with network
blocked, credentials removed and zero requests. Dataset readiness remains false
for the documented source/identity blockers. Full mapping: D8_ACCEPTANCE_REVIEW.md.
Fresh final-head GitHub offline/CodeQL checks are required before human review;
D9 has not started and no approval/merge is performed by the agent.

## D9 HTML report — 10 December 2026

D8 PR36 is merged at main 456c552be94a1264e584d05eb2e14351afd2d850.
Issue #11 is In Progress on codex/d9-html-report. D9 renders saved audit findings
and verified canonical tables as a separate immutable, script-free HTML artifact.
Counts, readiness blockers, missing spans, action units and trace/source links stay
bound to the selected audit; no acquisition, audit or return recomputation occurs.
Contracts/commands: HTML_REPORT.md. Local acceptance passes 261 installed offline
tests in 95.400 seconds (17 new D9 tests), dependency inventory, pip consistency
and whitespace checks. Real saved-audit verification reproduces HTML bytes and
preserves all original data/audit bytes; final evidence and visual-review mapping
will be recorded before requesting human review. D10 has not started.

### D9 final local acceptance — 11 December 2026

D9_ACCEPTANCE_REVIEW.md maps all four issue criteria to tests and actual local
visual review. Rendering 4cb20fa3d72298aa552adbebfea10cfa13c369f088037c48cbf1beb9742598cb
has HTML SHA256 40c733218fb2882c4c46ee9ea032b49371a69b05d013de4846bdbde877f6481c.
Native verification matches 19 metrics, 15 verdicts, all 17 action keys and 18
saved findings; all local links resolve. All 1,544 original hashed files remain
unchanged. Repeated HTML is identical with provider credentials removed and
network/audit/return recomputation blocked. Dataset readiness remains false.
Final installed offline suite: 261 tests pass. Fresh final-head GitHub checks and
human review remain the publication gates; D10 has not started.

## D10 offline reproduction — 11 December 2026

D9 PR37 is merged at f0c2caf4412c779cdc6478097544ce4c8d4de34e; issue #11
and its Project3/PR metadata are Done. Issue #12 is In Progress on
codex/d10-offline-reproduction. D10 implements frozen raw-to-quality rebuild,
exact revision comparison and a private local portable export/replay workflow.
Original artifacts and readiness blockers are preserved. No acquisition or D11
work is included. Contracts and local commands: OFFLINE_REPRODUCTION.md.
Final local/full-suite/native acceptance and fresh CI evidence are pending.

### D10 final local acceptance

Final installed offline suite: 281 tests pass in 132.026 seconds (20 new D10
tests). Dependency inventory, pip consistency and whitespace checks pass. Native
saved-data reproduction f4cb45f9151f10f3c0a0dd36052ae70700a3b685154a71c1133e4b600605cc4d
matches all ten logical tables, physical table bytes and selected D8 quality
content. The 458-file bundle 070948e4e90d22cb12e277a1fba851c0a084b9fee0de2582d816332a33f202e0
replays successfully under another root with the same reproduction identity.
All 1,502 checked original data/selected-audit files are unchanged, with provider
credentials removed and socket access blocked; zero requests. Full criterion
mapping/identities: D10_ACCEPTANCE_REVIEW.md. Active code differs from historical
D7 code and is explicitly recorded; logical compatibility is demonstrated rather
than historical-source identity claimed. Existing readiness blockers remain.
Fresh final-head GitHub offline/CodeQL checks and human review are the remaining
publication gates. No approval/merge or D11 work is performed by the agent.

## D11 Docker delivery — 11 December 2026

D10 PR38 is merged at 583390479ac011ea3b884d865d3715b6e7597a7d; issue #12
and its Project3/PR metadata are Done. Issue #13 is In Progress on
codex/d11-docker-delivery. D11 adds a digest-pinned image, non-root private mounts,
networkless default Compose service, explicit online runtime-only secret mount,
and actual arm64-first/amd64 verification jobs. Commands: DOCKER_DELIVERY.md.
Six focused native policy/setup/scanner tests pass; YAML parses. No Docker engine
or CLI is installed on this Mac, so native macOS container acceptance is pending.
Actual CI build/parity/security results and final installed-suite evidence remain
pending. No provider request, data upload, Docker installation or D12 work occurs.

### D11 native and architecture acceptance checkpoint

Implementation 786056680639988c52a39251102114982602dc14 passes actual Linux
arm64-first then amd64 Docker acceptance in run 48795043282. Each architecture
builds the pinned image, runs 37 installed container tests with networking
removed, matches ten native/container logical table hashes and quality content,
verifies persistent non-root writes/read-only inputs and runtime-only credentials,
and passes actual context/layer/config/history/log sentinel scans. Zero provider
requests or raw data uploads. D11_ACCEPTANCE_REVIEW.md records image/base/tool
identities and criterion mapping. Local macOS Docker/full saved-data parity remain
pending: this Mac has no Docker installed and no installation was performed.

Final native installed suite passes 287 tests in 128.289 seconds (six new D11
tests); focused tests, dependency inventory, pip consistency and YAML syntax pass.
PR39 is bot-authored with ranasid17 assigned/requested reviewer and Development
link to #13. Final documentation-head offline/CodeQL/Docker checks must pass
before human review. D12 has not started; no approval/merge is performed.

## D11 merged / D12 active — 11 December 2026

Owner merged PR39 at `2c6176042c99a7fe932a42ce9417a4a4e00df979`.
D11 issue/PR and Project3 are Done. The active Codex chat claimed D12 issue #14
on branch `codex/d12-foundation-acceptance` from clean synced main. Changes are
`scripts/foundation_verify.py`, its integration/failure tests and D12 acceptance/
handoff documentation; no financial transformation or provider acquisition changes.

Fresh native saved-data acceptance succeeds: ten logical/physical tables match,
the selected audit and repeated HTML reconcile, portable relocation passes and
5,184 pre-existing evidence files retain their hashes. Zero provider requests;
network/credential guards are active. Source, dataset, audit, reproduction, bundle,
render and private receipt identities are recorded in D12_ACCEPTANCE_REVIEW.md.

D12 remains partial and draft: local Mac Docker and full saved-data container parity
are pending because no local Docker runtime is installed. Engineering_complete
and real_data_accepted are both false; original acquisition-journal and historical-
identity blockers remain explicit. No Docker installation, new download, model,
signal, portfolio or backtest is included. Issue #14 stays open/In Progress;
issue #30 remains open. Next action after independent checks is owner runtime
setup and the exact pending verification in D12_FOUNDATION_HANDOFF.md, followed
by reviewed blocker disposition and human acceptance. No automatic continuation.

D12 native checks: all 290 installed offline tests passed in 135.072 seconds,
including three new acceptance integration/failure tests. Installed dependency
inventory, pip consistency and whitespace checks pass. Fresh PR/push offline,
CodeQL and both Docker architecture checks remain required on the published head;
publication/check URLs are maintained in the draft PR and issue #14.

## D12 local Docker proof completed — 11 December 2026

This supersedes the pending-Docker descriptions above. The owner installed and
started Docker Desktop. Local arm64 acceptance passes 37 installed container tests,
synthetic parity, context/image secret scans and security/persistence probes.
The same exact production image then passes actual saved XOM/XLE replay, all ten
logical tables, saved audit/gates/counts and HTML identity/hash against native.
All 5,185 existing evidence files and both 459-file bundle copies remain unchanged;
outputs persist privately under configs/docker-work/reports/. No running Drift
containers remain. Zero provider requests, market-data uploads or image pushes.

Docker Desktop 4.102.0, Engine 29.10.1, Compose 5.8.1; exact image/reproduction IDs
and private receipt SHA are in D12_ACCEPTANCE_REVIEW.md. The prior native receipt
is retained unchanged. This follow-up is documentation-only; native's 290 passing
tests and tested runtime source remain valid. Fresh final-head offline/CodeQL and
Docker arm64/amd64 CI are required and recorded on PR40/#14.

D12 is eligible for engineering review after CI: engineering_checks_passed=true,
engineering_complete=false pending human review/merge, real_data_accepted=false.
The plan permits engineering handoff with blocked empirical capabilities; #30
original acquisition-journal disposition and historical identity continuity remain
unresolved. Accepting this engineering handoff does not waive those gates or
authorize models. No further owner installation or local parity step is needed.

## Pilot acceptance findings — implementation after D12

Owner authorized resolving journal disposition and historical continuity before
roadmapping the next phase. Active branch codex/data-acceptance-resolution,
issue #41 (with acquisition #30). Original D7/D8/acquisition artifacts remain
immutable. Seven bounded historical reference requests succeeded on the existing
subscription; no price/minute requests or QUSA access. XOM's actual July 2026
successor exchange is documented by its issuer-hosted SEC filing; XLE's same-fund
identity and provider metadata differences remain explicit. Raw responses and
primary documents remain local; only hashes and reviewed facts enter Git.

resolve-pilot produces an input-bound owner-review candidate with precise
superseding resolutions, unchanged counts/envelopes and remaining findings, plus
JSON/proofs/escaped HTML. It does not mark itself owner-accepted or rewrite old
readiness flags. The public manifest schema and curated policy pin exact sources.
Full contracts, source URLs, limitations and next handoff:
PILOT_ACCEPTANCE_RESOLUTION.md. All 295 installed offline tests pass in 161.748s;
installed dependency inventory, pip check and whitespace checks pass. Native/Docker
saved-data parity and final-head CI are required before review readiness.

Actual saved-data acceptance passes twice natively and in networkless Docker.
Candidate `52b8f2bd0f75ed048708f1e974145afdfbe2e9cdd9b97115be71f7feb34af97a`
resolves four original finding IDs; raw daily prices, total returns and aligned
pair gates are ready in its effective verdicts, while minute readiness remains
partial. Fourteen original findings remain: eight minute errors, four assurance
warnings and two initial-seed informational records. The candidate itself remains
unaccepted pending owner review of this finite documentary policy.

All 5,258 pre-existing evidence files checked retain their hashes. Fresh source-
matched bundle `38bcfa3e87688e2e882dc7870be8eccc57d18e36cb81182662a83b6444984b73`
replays in a separate private Docker workspace. Candidate JSON/proofs/HTML and
sealed manifest match byte-for-byte between native and Docker; mounted inputs
remain unchanged. Active source `6f12c81ac2de4d0ad56a14ac63ad4e95ca4adc22a7471fb516b7e447ffa32bbf`;
image `sha256:c59a5c7d6f5a745a517344fc64c01c538e3ecdfe45798e8c762b169762c45426`.
Private receipt: configs/reports/resumption/PILOT_ACCEPTANCE_VERIFICATION.json.
Verification makes zero provider requests; seven separate reference requests
preceded it, with no price/minute requests. No raw data/images/credentials uploaded.
