# Offline HTML quality report (D9)

`report` presents a selected saved D8 audit. It reads that audit's JSON/CSV and
hash-bound canonical tables; it never fetches provider data, reruns the audit,
recalculates returns or changes readiness. The report includes coverage/gaps,
per-leg/aggregate gates and blockers, actions/share units, trace examples, source
and endpoint evidence, identities, frozen contracts and reproduction instructions.

## Local commands

Use the existing locked environment (the owner prefers Conda):

```sh
cd /Users/sidrana/Projects/drift
conda activate drift
PIP_NO_INDEX=1 python -m pip install --no-deps --no-build-isolation .
python -m drift_data report --config configs/data_v1.toml \
  --dataset 2e54d3190717fd8c1f9b33bebf2bc45d61a2550c01c069005024e88f1a5dc34f \
  --audit c955cbc4ee1eee6610494431931be1e96d40c9720bbf4b54035c0f588291549f
```

The command prints the local `index_path`, IDs and HTML hash. Open that index.html
in a browser. It is a self-contained file with inline CSS, system fonts and native
HTML disclosures; there is no web server, JavaScript, remote asset or build step
required to view it. A loopback-only temporary server may be used for visual QA.
The saved audit and canonical table files must already exist in the configured
store. Repeating the command with the same renderer reuses byte-identical output.

`audit --require-ready` evaluates quality gates and may return 5. `report` is a
separate operation: exit 0 means HTML was successfully published, even when the
saved audit reports partial/blocked readiness. A saved failure audit can also be
presented, with explicit unavailable counts/tables and all gates blocked. Corrupt
JSON/CSV, mismatched table hashes/trace keys, output corruption, unsafe IDs,
symlinks or storage failures exit 6 with the allowlisted `report_integrity_failed`;
config errors exit 2. Audit success never substitutes for rendering success.
No ready marker is written by the renderer.

## Verification and fidelity

D8's reader verifies its manifest/catalog, strict schema, hashes, issue bindings,
verdicts and JSON/CSV parity. D9 verifies every table file against the **captured
input manifest**, including logical hashes and row counts, without calling a
normalizer or reading raw pages. Displayed validity counts must match the stored
canonical flags; trace price/return/action objects must match their canonical
keys. Action rows carry their canonical keys in HTML. Findings/verdicts and range
spans are copied, not reassessed. A changed source table prevents a new report
from claiming successful verified presentation; prior HTML remains intact.

The first price remains a disclosed seed outside the declared return interval.
Expected-session denominators and internal gaps stay visible. Daily and minute
reference methods remain separate. The current daily pilot has 501 prices and
500 valid returns per instrument, 500 aligned pairs, 17 actions and 18 saved
findings. Acquisition completion and historical continuity remain unresolved;
HTML presentation does not waive those gates. Historical delivery/finality and
independent event-database assurance retain their unknown/unverified labels.

Examples show an ordinary return, a cash event when available, and an explicitly
labeled invalid observation/seed. They retain original price/action units and
keys. Trace links lead to local raw-pointer records containing snapshot ID,
partition, page, JSON pointer and content hash, then to captured endpoint binding.
They are identifiers for saved evidence, not live provider URLs or raw-page
fetches. When no cash trace exists, the report says so rather than inventing one.
The complete audited action table remains visible separately.

## Immutable presentation artifacts

D8's published audit inventory is immutable and rejects extra files. D9 therefore
uses a separate sibling namespace rather than inserting index.html into that
existing audit directory:

```
configs/reports/<dataset_id>/<audit_id>/{manifest.json,quality.json,issues.csv,coverage.csv}
configs/reports/<dataset_id>/renderings/<audit_id>/<render_id>/{manifest.json,index.html}
```

The packaged html_report_manifest schema freezes IDs, input bindings and file
inventory. Render IDs hash the saved audit manifest/file hashes, captured input
manifest hash, renderer source fingerprint and manifest schema hash, excluding
paths, wall-clock fields and output hashes. The manifest separately hashes HTML.
Moving the store/reports preserves render ID and bytes; a renderer change creates
another immutable presentation. No SQLite schema/table is added for HTML.

Writes use an existing store lock, private stage files/directories, fsync and an
atomic directory rename. The verified manifest is the render completion record.
Failure before rename leaves only staging; after rename the complete output can
be verified/reused on retry even if acknowledgement was interrupted. Existing
outputs are verified and never overwritten. Concurrent workers publish one
identical artifact. Source audit/data files remain unchanged and ignored by Git.

## Browser safety and visual acceptance

All dynamic content is HTML-escaped. Only fixed relative artifact paths and
hash-derived in-page anchors become links; provider URLs/text never become active
links, scripts or HTML. Credential-like labeled values, authorization strings,
private-key blocks and private paths are redacted defensively without resolving
credentials or scanning the user's private files. Canonical local JSON remains
authoritative; the HTML notes this redaction policy.

A restrictive CSP permits only the exact inline stylesheet hash; default sources,
scripts, base URLs and form submissions are disabled. There are no remote fonts,
stylesheets, images, script dependencies or model/trading/portfolio charts.
Readiness uses text plus color, controls are native keyboard-accessible details,
headings and tables are semantic, wide tables scroll inside their containers, and
long IDs/pointers wrap. Print styling is local.

Tests cover JSON/CSV/HTML parity, canonical action/trace keys, local anchors/files,
unsafe provider strings, redaction, failure audits, corrupt inputs/outputs,
symlinks, interrupted/disk-failed publication, concurrent workers and relocation.
Visual acceptance reviews the actual local report, expanded range/gap sections,
a cash trace and raw-pointer navigation. D10 portable rebuild/revision comparison,
D11 Docker and D12 final acceptance remain separate packets.
