# D12 acceptance checkpoint — 11 December 2026

This packet is ready for engineering review after final-head CI passes. Local
Mac Docker and actual saved-market-data container parity have now passed.
Engineering checks pass; engineering completion awaits human review/merge.
Real-data acceptance remains false. Issue #14 stays open until merge; issue #30
and historical-identity assurance remain unresolved. The reviewed plan explicitly
permits an engineering handoff with blocked empirical capabilities.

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
D12_FOUNDATION_HANDOFF.md. Actual saved-data Docker checks are recorded below separately from synthetic
coverage. No later research component is started.

## Actual local Mac Docker acceptance

After the owner installed/started Docker Desktop, the unchanged runtime at signed
checkpoint `8429f3a4044be5c04f64e59909ef1bac9d2f7b49` passed local native-arm64
`scripts/docker_verify.py --architecture arm64`. This ran the 37 installed D9/D10
container tests, synthetic native/container parity, actual filtered BuildKit-context
and saved-image-layer/config/history/log sentinel scans, non-root/read-only-root
mount checks, offline connection refusal, persisted outputs and synthetic runtime
credential-mount restrictions. No actual provider credential was mounted.

The exact tested production image then replayed the owner's existing saved
XOM/XLE D10 bundle through the offline Compose service, using its image ID in a
private local Compose override. It rebuilt all ten tables and the selected audit,
then rendered HTML inside the container. Logical table hashes, logical quality
hash, saved counts/capabilities and HTML hash/render identity match native.
Original readiness blockers stay unchanged. Docker's Linux environment changes
the reproduction ID; ID equality across native/container OS is not required.

- Host: macOS arm64; Docker Desktop 4.102.0 (247973).
- Engine: 29.10.1, linux/arm64; Compose: 5.8.1.
- Production image: `sha256:83194434cfec69cb2372c0ff26ef0496560ab50aa9fa04c1164fb30693134ce2`.
- Container reproduction: `3b20f518c49f184160b4a0fe0a1b20a3d72748a7e0877bf85321305a701e9a3c`.
- Logical quality: `a381986317d7727dfd5cc09d46282ec7864305218092ac237a5f7ae8829f5bf9`.
- Local persisted workspace: `configs/docker-work/reports/d12-replay-83194434cfec`.
- Source bundle: 459 files, unchanged; mounted read-only copy unchanged.
- All 5,185 pre-existing original data/report evidence files checked remain unchanged.
- Private Docker receipt: `configs/reports/resumption/D12_DOCKER_VERIFICATION.json`; SHA-256 `358393fd664f8a73a41a411a972abd27479ff9d8deaa2299d017a537f691523c`.

Actual full-data containers ran with network_mode none, mapped non-root UID/GID,
read-only root/config/input bundle, no published ports or credential mount, dropped
capabilities and no-new-privileges. Write probes failed for root/config/replay and
succeeded for data/reports/tmp. Host bind-mounted replay/HTML outputs remain after
all one-shot containers are removed. No Drift containers remain running. Zero
provider requests, data uploads or image pushes occurred. Public base/dependency
downloads occurred only during image preparation.

The native receipt is preserved as its earlier native-only checkpoint; its pending
list is not a global current-status claim. The consolidated state is
engineering_checks_passed=true, engineering_complete=false pending human review,
and real_data_accepted=false for the original journal/identity gates. No owner
Docker setup or local parity step remains. This follow-up changes documentation
only; the installed transformation source and tested runtime are unchanged.
