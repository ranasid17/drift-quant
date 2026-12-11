# D12 acceptance checkpoint — 11 December 2026

This is a partial D12 packet. It must remain a draft while local Mac Docker and
actual saved-market-data container parity are pending. Neither foundation
engineering completion nor real-data acceptance is asserted. Issue #14 remains
open; issue #30 and historical-identity assurance remain unresolved.

## Fresh native saved-data verification

`scripts/foundation_verify.py` ran against the existing locked installed package
with credential resolution, DNS and socket connections blocked. No download,
refresh, credential access or data upload occurred. The run repeated the full
raw-to-table reproduction twice, compared the selected saved audit, rendered the
same immutable HTML twice and replayed the sealed bundle in another temporary
workspace. All ten logical and physical table comparisons pass. The portable
workspace is disposable; existing immutable source evidence is unchanged.

- Dataset: `2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f`
- Audit: `c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f`
- Acquisitions: `b7169d1d91a64ad49d7738c908bbbd8c`, `a7e184357cc94eac8dcee7e7a8da76cc`
- Reproduction: `f4cb45f9151f10f3c0a0dd36052ae70700a3b685154a71c1133e4b600605cc4d`
- Bundle: `070948e4e90d22cb12e277a1fba851c0a084b9fee0de2582d816332a33f202e0`
- HTML render: `4cb20fa3d72298aa552adbebfea10cfa13c369f088037c48cbf1beb9742598cb`
- Active package source: `3f945f875706cd9ef33dcafc31c11869fb5c77bc19373e6e300cde35dfd3b838`
- Existing files preserved: 5,184 (all pre-existing data/report files, excluding mutable catalog/lock internals).
- Private receipt: `configs/reports/resumption/D12_VERIFICATION.json`; SHA-256 `a173aee3999baf08f335172f43f415a22314c32f258d739cfd669045bd610c3f`.

This D12 packet adds an operational verifier/tests/docs; it does not change the
installed transformation source. Matching D10 replay identities are expected:
the same frozen inputs, implementation and environment reproduce the same result.
Fresh execution still rebuilds from raw pages before identical sidecars are reused.
The source differs from original D7 source, disclosed as source_matches_original=false.

Counts remain 501 daily prices and 500 valid returns per ticker, 501 retained pair
sessions with 500 valid pair returns, 17 actions, 36 action-query intervals and one
preserved minute session per ticker. The saved audit retains 12 errors, four
warnings and two informational findings. The original journal's legacy timestamp
quarantines were revalidated under D5 but are not silently erased. Historical
identity continuity remains unverified. Neither replay nor complete daily counts
waive these gates. Minute coverage and vendor assurance limits stay explicit.

## Verification and publication

The new tests exercise the full synthetic acquisition/normalize/derive/audit/export
fixture through the native verifier, preserving blocked verdicts despite successful
replay. They reject a mismatched bundle before reproduction, block network attempts
and reject changed existing evidence. Existing tests cover independent split/cash
examples, corruption, path safety and interrupted publication across D0–D11.
Full-suite/final-head CI results are recorded in STATUS.md and the draft PR.

No real subscription data, run receipt, bundle or image is uploaded. Linux CI uses
synthetic fixtures; the owner's native check uses actual saved subscription data.
The D12 pass/fail/pending matrix and continuation commands are in
D12_FOUNDATION_HANDOFF.md. Pending Docker checks cannot be replaced with synthetic
results or an assumed architecture pass. No later research component is started.
