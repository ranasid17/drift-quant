# D9 acceptance review — 11 December 2026

Issue #11 adds an offline HTML presentation of the selected D8 audit and captured
D7 tables. It does not acquire data, rerun the audit, calculate returns, or waive
any data-readiness gate. D10 is outside this change.

## Acceptance mapping

| Issue criterion | Evidence |
| --- | --- |
| Counts and verdicts match saved JSON/CSV and canonical keys | Integration tests check saved metrics, readiness flags and all action keys. Native saved-data verification independently matches 19 metrics, 15 verdicts, 17 action keys and all 18 findings. Captured table hashes, row counts, logical hashes and trace rows are verified before presentation. |
| Readable offline report and local trace links | Visual review in the local browser covered the overview, expanded XOM coverage ranges, limitations, an XLE cash trace and its previous-price source pointer. Tables scroll within their containers, IDs wrap, and all internal anchors and fixed artifact links resolve. Rendering needs no scripts or remote assets. |
| Untrusted strings cannot inject active HTML or expose credentials | Tests reseal malicious audit text and verify escaping, credential/private-path redaction, script/resource-free output and a restrictive CSP. Renderer links are fixed local artifact names or hash-derived anchors; provider URLs are not active links. |
| Report failure is separate from audit success | CLI returns 0 for a successfully rendered partial-readiness or saved failure audit. Integrity/storage failures return sanitized report_integrity_failed with exit 6. Tests cover corrupted input/output, symlinks, write failure, concurrency and crash recovery. No model, portfolio or profitability metrics appear. |

## Local validation

The final installed source passes all 261 offline tests in 95.400 seconds,
including 17 new reporting tests. Dependency inventory, pip consistency and
whitespace checks pass. Native verification removes provider credentials, blocks
network access and makes audit/return recomputation raise if invoked. Rendering
twice produces identical HTML and leaves all 1,544 original hashed data and audit
files unchanged. No provider requests were made.

The native report displays 501 daily prices and 500 valid returns per ticker,
500 valid pair returns, 17 actions and the original 18 findings: 12 errors,
four warnings and two informational seed findings. Dataset readiness stays false.
Original acquisition-journal and historical-identity blockers remain; minute
coverage is still limited to the existing samples. Numerical daily coverage does
not establish source completeness, finality or historical identity assurance.

## Exact local evidence

- Dataset: `2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f`
- Audit: `c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f`
- Rendering: `4cb20fa3d72298aa552adbebfea10cfa13c369f088037c48cbf1beb9742598cb`
- HTML SHA256: `40c733218fb2882c4c46ee9ea032b49371a69b05d013de4846bdbde877f6481c`

The ignored local verification record is
`configs/reports/resumption/D9_VERIFICATION.json`. HTML and its manifest live in
`configs/reports/<dataset>/renderings/<audit>/<rendering>/`. Raw data, generated
reports and verification records remain local and are not included in this PR.
See HTML_REPORT.md for the CLI and reproduction contract. GitHub checks on the
published final commit must pass before requesting review; their live results
belong in the PR and issue handoff.
