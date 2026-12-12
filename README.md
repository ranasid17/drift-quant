# Drift data foundation

An auditable local XOM/XLE data foundation using the existing Polygon subscription.
D0, D1 and D3 are merged. Current packet: D2, bounded subscription and session-method probes. See the
[approved plan](docs/DRIFT_DATA_FOUNDATION_PLAN.md), [status](docs/STATUS.md),
[contracts](docs/CONTRACTS.md), and [delivery tracker](https://github.com/ranasid17/drift-quant/issues/1).

Requires Python 3.15. On macOS, create an isolated Conda environment from the
repository root:

```sh
conda create -n drift -c conda-forge python=3.15.2 pip
conda activate drift
python -m pip install --only-binary=:all: --require-hashes -r requirements.lock
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .
drift-data --help
drift-data validate-config --config configs/data_v1.toml
python scripts/check_offline.py
```

On Sid's Mac, the verified native environment is already installed separately
from the older Anaconda installation. In a terminal, activate it with:

```sh
source ~/miniforge3/etc/profile.d/conda.sh
conda activate ~/miniforge3/envs/drift
```

This switches Conda for the current terminal only; the shell startup files are
unchanged. The existing Anaconda environments remain under `~/opt/anaconda3`.

Dependency bootstrap above uses the package index. Installation of this project
and the test suite are offline. No API key is required for offline commands or
tests. The explicit `doctor --online` command uses the existing subscription. The test harness rejects socket connections and DNS in Python, including
subprocesses. It is a regression guard, not an OS-level firewall; Docker network
isolation is tested in D11.

Configuration is strict v1 TOML. It supports exactly XOM/XLE in USD. Storage
paths are relative to the config file; validation creates no directories and
prints no private path or configuration values. `--help` and `--version` are
offline. The [D1 transport library](docs/PROVIDER_TRANSPORT.md) requires an
explicit online opt-in. [Doctor](docs/DOCTOR.md) performs bounded live feasibility
probes through durable raw storage; bulk fetching, normalization, returns, the
data-quality report and Docker are later packets. CLI errors use exit 2 for invalid contracts/config.

The lock includes runtime and build dependencies, pinned with hashes covering
release wheels for supported platforms. Refresh it deliberately by resolving
the pinned top-level requirements with `pip install --dry-run --ignore-installed
--report resolution.json setuptools==80.9.0 wheel==0.45.1 jsonschema==4.25.1 exchange-calendars==4.13.3`,
reviewing transitive versions, and recording the release wheel SHA-256 values
from PyPI. CI uses the checked-in lock rather than resolving afresh. Platform
verification is listed in STATUS; a lock alone does not verify a platform.

Human owner: @ranasid17. A Codex agent claims one ready ticket and records its
branch and evidence. Start with the repository issue's acceptance criteria.
Do not start models, signals, portfolios or backtests in this phase.


D2 evidence can be reassessed offline with `drift-data review-probes --config
configs/data_v1.toml --probe PROBE_ID [--probe FOLLOWUP_ID]`. See
[the doctor contract](docs/DOCTOR.md) and [D2 acceptance review](docs/D2_ACCEPTANCE_REVIEW.md).
The selected source is a scheduled minute-bar boundary proxy; official auction
prices and full dataset readiness are not established by sampled diagnostics.


D4 supports offline `plan-fetch` and explicit-online `fetch`, daily-first with
independent minute plans. See [acquisition commands and failure behavior](docs/ACQUISITION.md).
`fetch --plan PLAN_ID` is an offline cache read unless `--online` is supplied;
resume and refresh are explicit. No normalized/return-ready dataset is claimed.


## Offline normalization (D5)

`drift-data normalize --config configs/data_v1.toml --acquisition ACQUISITION_ID`
builds a partial Parquet artifact from verified local D4 evidence. Add explicit
`--minute-acquisition ID` options to use preserved minute samples. It makes no
provider requests and keeps unavailable regular-session prices explicit.
See [NORMALIZATION.md](docs/NORMALIZATION.md) for schemas, timestamp conventions,
reproduction and failure behavior, and [D5 acceptance](docs/D5_ACCEPTANCE_REVIEW.md)
for the real XOM/XLE coverage and limitations. Actions/returns/readiness remain
later packets; `dataset_ready` stays false.


Daily-return derivation is offline: use `drift-data derive-returns --config
configs/data_v1.toml --normalization D6_NORMALIZATION_ID`. It creates separate
daily price, adjacent total-return and aligned XOM/XLE tables from saved D6 data.
See [DAILY_RETURNS.md](docs/DAILY_RETURNS.md) for formulas, gaps, lineage and local
commands. These partial artifacts retain `dataset_ready=false` pending D8 audits.

Audit saved D7 data with `drift-data audit --config configs/data_v1.toml --dataset
D7_DATASET_ID`. Add `--require-ready` to fail with exit 5 when aligned daily-return
readiness is blocked, or select a named capability. JSON/CSV reports remain local
under `configs/reports/<dataset_id>/<audit_id>/`. See [QUALITY_AUDIT.md](docs/QUALITY_AUDIT.md)
for evidence, separate daily/minute gates and current pilot blockers.

Render a saved audit with `drift-data report --config configs/data_v1.toml
--dataset D7_DATASET_ID --audit AUDIT_ID`. Open its printed `index_path` in a browser;
all styling and evidence navigation work locally. The HTML preserves readiness
blockers and does not rerun the audit or calculate returns. See
[HTML_REPORT.md](docs/HTML_REPORT.md) for storage, safety and reproduction commands.

D10 adds offline `reproduce`, revision `diff`, private local `export` and portable
`replay` commands. See [offline reproduction](docs/OFFLINE_REPRODUCTION.md) for
commands, exact logical/physical comparison contracts and failure behavior.

D11 container commands and offline/online boundaries are documented in
[Docker delivery](docs/DOCKER_DELIVERY.md). Actual architecture verification is
required; an image definition alone does not establish Docker acceptance.

D12's current acceptance matrix, native verifier and pending checks are documented
in [the foundation handoff](docs/D12_FOUNDATION_HANDOFF.md). A successful replay
does not by itself declare the real-data foundation accepted.

The pilot's evidence-backed journal/identity resolution is an explicit review
candidate: see [pilot acceptance resolution](docs/PILOT_ACCEPTANCE_RESOLUTION.md)
for its scope, proof requirements, command and owner-acceptance boundary.
