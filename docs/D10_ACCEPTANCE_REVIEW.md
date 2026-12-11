# D10 acceptance review — 11 December 2026

Issue #12 adds offline raw-to-quality reproduction, immutable revision comparison
and private local portable replay. Original data/audit identities and readiness
blockers remain unchanged. D11 Docker delivery is outside this PR.

## Acceptance mapping

| Criterion | Evidence |
| --- | --- |
| Two offline builds reproduce logical market/quality content; no fallback | Repeated raw-to-quality rebuilds compare all ten tables, coverage and quality gates/findings. With an explicit audit, saved D8 JSON/CSV and its threshold are also verified. Credential/HTTP calls are patched to fail and inherited socket guards block network. The actual XOM/XLE dataset passes twice and after relocation. |
| Tampering/missing files fail closed with exit 6 | Tests cover missing/corrupt raw pages, normalized tables, saved audit, bundle files and replay output; symlinked data/catalog/output, resealed traversal, source/lock mismatches and safe CLI failures. No automatic provider/credential fallback exists. |
| Refresh exposes changed price/action/coverage and preserves old replay | A synthetic refresh changes closes and dividends and removes a session. Diff records modified daily/action rows, downstream returns, coverage and quality content; both old and new versions still reproduce. Conflicting action IDs remain separate; provenance-only changes have their own records. |
| Portable replay from another root; bytes separate from logical comparison | A bundle containing selected raw/data/audit evidence, source and lock reconstructs a minimal catalog under another root and passes the complete replay. A separate test changes Parquet compression and still passes logical comparison while physical_equal is false. Actual native replay matches physical bytes too. No Python interpreter or dependency wheels are bundled. |
| Non-circular immutable identities | Replay IDs contain original input manifest/audit bindings and active source/environment, excluding replay output hashes/paths/clocks. The sealed manifest separately hashes outputs. Parent dataset/audit manifests are untouched. Tests verify input-only identity, repeated output, no overwrite, interrupted publication and rejection of nested immutable destinations. |

## Native saved-data evidence

Provider credentials were removed; network access was blocked. The final source
rebuilds 501 session dates, 1,002 daily price rows, 1,002 return-spine rows,
501 aligned-pair rows and all 17 action rows. All ten tables match logically and
byte-for-byte in the existing native locked Python 3.15.2 environment. The
selected D8 audit's counts, coverage, findings and gate meaning reproduce.
The same dataset self-diff has zero record, coverage or quality changes.

All 1,502 checked original raw/normalization/acquisition/plan and selected-audit
files retain their hashes. The portable workspace has no mutable acquisition
jobs, separate D6 artifact, unrelated catalog entries or credentials; embedded
source selection and the self-contained D7 artifact supply replay inputs.

- Dataset: `2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f`
- Audit: `c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f`
- Reproduction: `f4cb45f9151f10f3c0a0dd36052ae70700a3b685154a71c1133e4b600605cc4d`
- Active source fingerprint: `3f945f875706cd9ef33dcafc31c11869fb5c77bc19373e6e300cde35dfd3b838`
- Logical quality hash: `a381986317d7727dfd5cc09d46282ec7864305218092ac237a5f7ae8829f5bf9`
- Bundle: `070948e4e90d22cb12e277a1fba851c0a084b9fee0de2582d816332a33f202e0` (458 files)

Actual local paths and the full evidence are recorded in the ignored
`configs/reports/resumption/D10_VERIFICATION.json`. Generated bundles, original
raw data and reproduction tables remain local and are not uploaded to GitHub.
Full-data native parity does not claim full-data execution on another architecture;
Linux CI exercises the portable synthetic integration fixtures.

The active source differs from the original D7 source, disclosed as
source_matches_original=false. This proves compatible reproduction from frozen
inputs with the current recorded implementation; it does not invent an archive
of the historical implementation. Export freezes the source used for this replay.
Dataset readiness remains false: original acquisition-journal and historical
identity blockers are preserved, alongside minute coverage and vendor assurance
limitations. No further downloads or models are introduced.

Commands and strict artifact/failure contracts: OFFLINE_REPRODUCTION.md. Final
installed-suite and publication evidence are recorded in STATUS.md and the PR.
