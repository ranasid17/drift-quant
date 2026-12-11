# Offline reproduction and revision comparison (D10)

D10 verifies that saved raw snapshots still produce the selected D7 data and D8
quality content. It never fetches missing inputs, resolves provider credentials,
refreshes jobs, changes the calendar or marks a dataset ready. XOM/XLE in USD
remain the complete scope. D11 Docker delivery is a separate packet.

## Commands

Activate the existing locked Conda environment and install this checkout before
running these commands. No new environment is required:

```sh
cd /Users/sidrana/Projects/drift
conda activate drift
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .

python -m drift_data reproduce --config configs/data_v1.toml \
  --dataset 2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f \
  --audit c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f

python -m drift_data diff --config configs/data_v1.toml --old OLD_D7_ID --new NEW_D7_ID

python -m drift_data export --config configs/data_v1.toml \
  --dataset 2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f \
  --audit c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f \
  --source-root . --output configs/reports/exports/my-dataset

python -m drift_data replay --bundle configs/reports/exports/my-dataset \
  --output configs/reports/replays/my-dataset
```

`--audit` explicitly selects the saved audit to compare. Without it, `reproduce`
compares fresh evaluations of the saved and rebuilt tables at threshold `0.25`;
`saved_audit_compared` is false. It does not imply an arbitrary saved audit was
reproduced. With it, saved JSON/CSV, catalog, parent manifest and audit contracts
must verify, and the audit's exact jump threshold is reused.

`reproduce` exit 0 means logical reproduction succeeded, even if quality gates
remain blocked. Exit 6 means missing/tampered/unsupported inputs, incompatible
contracts, storage failure, or logical mismatch. A computed mismatch retains its
comparison evidence with `matched=false`; an unreadable input cannot produce a
successful replay record. CLI errors are allowlisted and do not expose exception
paths or credential values. Config errors remain exit 2. There is no online flag
or credential/network fallback. `diff` exit 0 means a comparison completed, not
that the revisions are equal. Inspect its changed counts and saved detail.

## Frozen inputs and independent rebuild

The D7 manifest and its embedded D6 manifest, captured acquisition plans/states,
selected raw snapshot manifests/pages and frozen session calendar remain the
source of truth. Mutable acquisition jobs and today's exchange calendar are not
consulted. Hashes, catalog records, endpoint/query/page bindings, table schemas,
exact decimals, primary keys and source-to-table evidence are verified first.
Unavailable partitions remain unavailable and quarantined legacy evidence keeps
its captured status. Reproduction cannot improve subscription coverage or
historical identity assurance.

D10 then rebuilds identities, aliases, expected sessions, vendor bars, minute
boundary references, corporate actions and their coverage, daily prices, returns
and aligned pairs from the verified raw pages. It round-trips the existing
explicit Arrow types, evaluates the existing D8 rules and compares table,
coverage and quality content. No alternate economic formula, tolerance, gap
filling or regular-session interpretation is introduced.

The result records the original build descriptor and active source fingerprint,
Python/OS/architecture/dependencies, threshold and raw snapshot-to-manifest hash
mapping. The original descriptors also retain schema/config/calendar/endpoint
hashes, contracts and acquisition source fingerprints. The current source may
differ from the original D7 implementation; `source_matches_original` discloses
that fact. A successful comparison establishes compatible logical reproduction,
not identical historical code. Replay bundles freeze the source actually used
for the accepted replay, not an invented reconstruction of old source files.

## Logical and physical contracts

`d10-replay-v1` uses canonical JSON, exact schema-normalized decimal strings and
ordered logical rows. It compares all ten D7 tables. Dataset/audit/acquisition/
snapshot/partition IDs, retrieval clocks and location-dependent page-chain hashes
are excluded from logical projection. Raw source references retain content hash,
page index and JSON pointer, deduplicated and sorted. Market timestamps, session
dates, action dates, prices, original cash/share units, reasons and validity flags
remain significant. Original provenance is retained in the captured manifests,
raw archives, rebuilt tables and snapshot hash mapping.

Logical hashes and physical Parquet byte equality are reported independently.
A changed compression/metadata encoding alone can pass logical reproduction.
Quality comparison excludes incidental audit/finding IDs while retaining finding
content, source content references, counts, envelopes, remediation and gate
meaning. Finding IDs remain present in rebuilt quality evidence.

`diff` verifies both versions and uses the same exact projections. It records
added/removed/modified table records, provenance-only changes, before/after
coverage and quality content, and physical file changes. Actions use a unique
provider event ID when available so a changed dividend is a modification;
conflicting/repeated IDs retain separate canonical action keys. Events without
stable IDs can appear as removal/addition. Raw bars with identical economics from
multiple snapshots combine their source references for revision matching. No
old snapshot/dataset is edited or automatically deleted. Provider refresh remains
the existing explicitly authorized acquisition operation, outside these commands.

## Storage and failure behavior

Replays are verification sidecars, not new D7 datasets or readiness markers:

```
reports/<dataset>/reproductions/<reproduction_id>/
  manifest.json, result.json, rebuilt_quality.json, rebuilt_coverage.json
  <ten rebuilt tables>.parquet
reports/revisions/<diff_id>/manifest.json, result.json
```

The packaged replay_evidence schema freezes the envelope and input descriptors.
IDs hash original input manifest(s), selected audit identity/hash and active
implementation/environment, excluding replay outputs, paths and clocks. Output
hashes belong to the separate sealed manifest. Neither a parent dataset nor its
audit manifest is rewritten. The store lock serializes publication; private
staging files, fsync and atomic rename publish the complete record. Existing
records must match exactly and are never overwritten. Interrupted staging is not
success. A completed renamed record is verified/reused on retry.

## Portable local bundle

`export` requires an explicit matching source checkout (default current folder).
Its installed source must match that checkout and installed package versions must
match requirements.lock. The private directory includes only the selected D7
artifact, selected published raw pages/manifests, optional selected D8 audit,
relative config, frozen package source, pyproject, README, license and the hashed
dependency lock. Embedded plans/states supply source selection and calendar;
separate mutable jobs, unrelated datasets, the user's SQLite database, secrets,
Git configuration and application keys are not copied. No upload or redistribution
is performed. Keep exports under ignored local reports or another private path.

The packaged replay_bundle schema seals an input-only bundle identity and exact
file hashes. Replay rejects unknown/extra/missing files, traversal, symlinks and
corruption. Standard macOS `/var`, `/tmp` and `/etc` aliases are recognized only
when they resolve to their normal `/private` locations; data links are rejected.

Copy the bundle directory to another location or machine. Use the same frozen
package source in an already provisioned locked environment. The source folder
supports `PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .`
when run from that folder with the locked build/runtime packages installed.
Dependencies/wheels and a Python interpreter are not bundled; preparing a new
machine requires those separately. No automatic package install or exported code
execution occurs. The installed source must exactly match the bundle fingerprint;
other dependency/platform versions are recorded and must demonstrate logical
parity rather than claiming byte identity.

`replay` validates the complete bundle before copying into a new private staging
workspace, reconstructs only the selected catalog records, runs the full replay
and atomically publishes the workspace only after logical success. Output must
be a new separate directory outside any existing artifact manifest directory. Existing exports/workspaces are not overwritten;
after an interruption following successful workspace rename, use that workspace's
config with `reproduce` to verify it. Failed staging remains explicit and can be
inspected; there is no destructive automatic cleanup/retention policy.
