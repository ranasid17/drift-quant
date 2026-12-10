# D8 acceptance review — 10 December 2026

Scope: issue #10, offline audit/readiness only. D7 prerequisite main revision:
20c61c2603b15c2a0936d75c8616bd2e203315f3. No additional provider requests,
minute acquisition, HTML renderer, models, signals, portfolios or backtests.

## Criterion mapping

| Issue acceptance criterion | Implementation and evidence |
| --- | --- |
| Every invalid row/interval and blocker has deterministic identity, severity, reason and evidence | quality/rules.py groups consecutive expected sessions by reason, binds source references or captured query/calendar entity keys, and hashes portable content identities. Source-backed warnings retain raw page pointers. tests/test_quality.py covers gaps, unknown actions, continuity, payment metadata, ordering and location invariance. |
| Expected denominators; distinct requested/observed/action/usable common envelopes | Price denominator 501 per leg, return denominator 500 after one disclosed seed. Report retains requested/declared intervals, observed and numerically usable spans and all internal gaps, per leg and pair. Independent missing-Wednesday and daily/minute tests verify counts. |
| Unknown/unsupported actions and incomplete acquisitions cannot get ready flags; payment independent | Five per-leg/aggregate gates carry blocker IDs. Real source journal incompleteness and unverified historical continuity remain blocked. Tests cover complete synthetic gates, incomplete acquisition, unsupported continuity, minute-only gaps, and missing pay metadata without invalidating supported cash returns. |
| Exit 5 on failed selected gate, preserving failure evidence | audit without a required gate exits 0 for a completed audit; --require-ready defaults to aligned_pair_ready and returns 5 after saving JSON/CSV. Explicit gates are tested. Source/artifact corruption saves safe failure reports and exits 6 when storage supports it. Disk failure/interruption never reports publication success. |
| Offline deterministic output after identity/location normalization | Repeated real audits match bytes, gate selection reuses the same sidecar, and moved store/report fixtures preserve identity/results. Logical findings normalize source locations to content/pointer identities. Network guards cover installed tests/subprocesses; source verification never resolves credentials. |

## Final local verification

244 installed-package offline tests passed in 73.453 seconds, including 24 new D8
tests. Dependency inventory, pip consistency and whitespace checks pass. Tests also
cover resealed fabricated alias intervals, raw page corruption, report contract/
count/verdict tampering, concurrent publication, disk failure, an uncataloged
post-rename orphan and preservation of prior artifacts/reports.

Real D7 input:
2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f.
Final audit:
c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f.
Private verification: configs/reports/resumption/D8_VERIFICATION.json.

| Count | XOM | XLE | Pair |
| --- | ---: | ---: | ---: |
| Expected daily prices | 501 | 501 | 501 |
| Valid daily closes | 501 | 501 | 501 |
| Expected/valid daily returns | 500/500 | 500/500 | 500/500 |
| Supported action transitions in return interval | 500 | 500 | — |
| Payment-supported transitions in requested price interval | 501 | 501 | — |
| Valid minute-session closes | 1 | 1 | — |
| Cash distributions / share changes | 8/0 | 8/1 | — |

Fifty price partitions are included, with zero remaining domain quarantines or
unavailable partitions and zero exact duplicates. Two original legacy quarantines
were revalidated by the existing normalization contract; the captured primary raw
acquisition status remains incomplete. Repeated report bytes match; selected-gate
CLI returns 5 and reuses the same audit. With networking blocked and provider
credentials removed, zero requests were made and all 1,498 original hashed raw,
normalization and acquisition files remained unchanged. Real source traces include
an ordinary return, a cash event and the disclosed initial seed.

## Readiness disposition and review boundary

The real report contains 18 grouped findings: 12 errors, four warnings and two
initial-seed informational findings. Errors cover incomplete acquisition,
unverified historical identity and missing minute-session references. Minute gaps
only block the minute capability. Historical delivery/finality and independent
vendor event completeness remain disclosed warnings/unknown assurance.

Daily numerical coverage is complete; all five aggregate readiness verdicts are
partial because unresolved source completion affects each, with additional
historical identity blockers on returns/alignment. Dataset readiness remains false.
D8 does not rewrite the journal, fabricate continuity evidence or waive gates.
Resolving these blockers needs explicit versioned evidence, not another download
of the same already complete daily rows.

Fresh final-head GitHub PR/push offline and CodeQL checks must pass before requesting
human review. Live status/check links belong on the PR and issue. After human
merge, D9 renders HTML from these saved findings; it must preserve the blockers.
