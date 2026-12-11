# D11 acceptance review — 11 December 2026

D11 packages the existing installed data CLI. It introduces no provider requests,
raw-data uploads, financial transformations or readiness waiver. The owner Mac
has no installed Docker runtime; no installation was performed.

## Evidence checkpoint

Actual non-emulated Linux arm64 acceptance ran first, then amd64, on implementation
commit `786056680639988c52a39251102114982602dc14`. Both completed successfully in
[Docker CI run 48795043282](https://github.com/ranasid17/drift-quant/actions/runs/48795043282).
Fresh checks on the final documentation commit remain required before review;
the final head/results are recorded in issue #13 and PR #39.

| Criterion | Evidence |
| --- | --- |
| Native/container logical parity and CLI semantics | Each architecture builds real production/verification images and runs 37 installed D9/D10 tests with networking disabled. A socket-guarded native synthetic XOM/XLE bundle replays through the production offline Compose service; all ten logical table hashes and quality content match. Help/config success and integrity exit 6 are checked. |
| Persistent outputs; non-root writes; immutable inputs | Actual mapped non-root UID writes data/reports/tmp. Root/config/replay writes fail. Read-only replay bundle hashes stay unchanged. Output files and replay artifacts are verified on the host after containers are removed. |
| Sentinel secrecy | An isolated tracked checkout receives fake secrets, keys, Git/QUSA/data/report files and an unapproved binary. The actual BuildKit-filtered context rejects them. Saved image layers, gzip/zstd blobs, image config/history and command logs pass streaming sentinel scans. No key/build-secret arguments exist. |
| Offline default; explicit online mode | Actual offline service has network_mode none; a connection attempt fails, no key is present and no ports are published. Separate online file/profile uses a read-only synthetic credential mount, checked without making a provider request. |
| Actual architecture/base evidence and pending claims | Actual image architecture and non-root image default are inspected. Pinned base index/platform digests, Docker/Compose/C++ versions and image IDs are recorded below. Local macOS Docker Desktop/full saved-data container parity remain pending. |

## Tested image/tool identities

Base: `python:3.15.2-slim-bookworm` with multi-platform index
`sha256:498829c717b1e59fc42f0e7865eafe4e04ca0f70a3769d4ae70ba218df54507c`.
Platform manifests are recorded in docker/base.json. Both builds verify installed
libstdc++6 `12.2.0-14+deb12u1` and use the existing hash-locked Python dependencies.

| Architecture | Docker Engine | Compose | Tested production image ID |
| --- | --- | --- | --- |
| arm64 | 28.0.4 | 2.38.2 | `sha256:a633cb9d3c6a0548de6aed62a0fb5427963b926fef35866f69d14e013200e256` |
| amd64 | 28.0.4 | 2.38.2 | `sha256:cb89fbb2cc7a5a9348d0241ecbae7bd237456ecf56fbe1b5cc36cb9d3219e429` |

These are checkpoint image IDs, not published tags or a promise of identical image
bytes across rebuilds. Final-head job logs emit their own D11_VERIFIED records.
No image was pushed. The public CI input is entirely synthetic; the owner's
existing subscription data remains local.

## Native checks and reproducible commands

The installed native offline suite passes 287 tests in 128.289 seconds, including
six new workspace/policy/scanner tests. Focused tests, dependency inventory, pip
consistency and Compose/workflow YAML parsing pass. The standalone native Docker
fixture also produces ten logical hashes and its quality baseline with sockets
blocked. Actual Docker commands are automated in scripts/docker_verify.py;
operating commands and mount/failure contracts are in DOCKER_DELIVERY.md.

Commands used: `python scripts/check_offline.py`,
`python scripts/check_dependency_inventory.py --installed`, `python -m pip check`,
`python scripts/docker_verify.py --architecture arm64`, then the same command
with `--architecture amd64`. CI bootstraps hash-locked dependencies and installs
the package with index/dependency resolution disabled before verification.

## Scope and remaining acceptance

Linux CI success does not claim local Docker Desktop execution or full-market-data
container acceptance on the owner's Mac. D12 must retain that pending evidence
until actually run. The existing acquisition-journal, historical identity,
minute-coverage and vendor assurance limitations remain unchanged. Neither Docker
packaging nor successful replay makes the dataset ready. No D12 implementation,
new acquisition, model, signal, portfolio or backtest is included.
