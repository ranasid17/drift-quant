# Implementation decisions

## D0.1 — Strict TOML foundation configuration

Use Python 3.12's standard-library TOML parser for the initial configuration,
instead of adding YAML parsing to the skeleton. D0's data scope is fixed to
XOM/XLE in USD. Online transport and its explicit credential-file handling
are deferred to D1. Config parsing never resolves credentials.

## D0.2 — JSON contracts before Parquet adapters

Use packaged JSON Schema 2020-12 contracts plus a table registry for keys,
physical types and foreign-key declarations. Exact decimals use canonical
strings in interchange; later writers map them to decimal128(28,12). This
lets D0 enforce missing/null/boolean distinctions without prematurely adding
pandas/PyArrow ingestion. Cross-table/economic checks remain D5-D8.

## D0.3 — Bootstrap networking and offline checks

Dependency installation is explicitly networked and hash locked. Project
installation disables index access and build isolation. Runtime tests install
a Python network guard into subprocesses; D11 supplies OS/container network
isolation. The guard is not advertised as a system firewall.

## D0.4 — Input-only dataset identities

Build identity hashes only declared source-content/schema/config/calendar/
endpoint/source-tree inputs and transform version. It rejects circular output
fields. Audit/manifest integrity hashes and publication semantics remain D3.

## D0.5 — Python 3.15 and Conda

The project owner requested the latest stable Python and prefers Conda. On
26 November 2026 the latest documented stable release is Python 3.15.2.
Target the 3.15 series in package metadata and CI and pin 3.15.2 in the Conda
setup example. Runtime/build dependencies remain hash locked. The originally
approved plan is retained unchanged; this decision supersedes its 3.12 default.
Verify native installation and CI for 3.15 before claiming support.


## D1.1 — Explicit standard-library HTTPS transport

Use Bearer headers rather than credential query parameters. The provider's
[official REST quickstart](https://massive.com/docs/rest/quickstart?auth=signup)
documents Bearer authentication. Keep the default host `api.polygon.io`;
`api.massive.com` requires explicit policy selection, with no automatic
fallback or cursor host switching. Use verified TLS and disable redirects.
No new networking dependency is needed for the bounded GET-only scope.

## D1.2 — Safe page evidence before persistence

Retain source-body SHA-256 plus sanitized-body SHA-256. Sanitized JSON preserves
numeric lexemes exactly, but removes credential-bearing values/URL fields;
it is explicitly not byte-identical to the wire body. Page errors retain only
allowlisted codes, HTTP status, attempts, source hash when available and
previously completed sanitized pages. D3 must archive these as incomplete
evidence, never publish a partial chain as a complete snapshot. Raw failed
response text is deliberately not retained. D2 verifies real endpoint contracts
after D3; mocked acceptance does not establish subscription access or history.


## D7.1 — Daily vendor references for the first aligned dataset

On 10 December 2026 the owner prioritized daily history and removed official
exchange-close acquisition from scope. Keep original unadjusted provider daily
prices separate from minute-session references. Derive exact split/cash gross
returns only across adjacent expected sessions, with explicit method IDs and
provenance. Validity describes mathematical inputs under that convention; it does
not certify exchange auction prices, fills, delivery times or dataset readiness.
Do not infer extended-hours OHLC eligibility from the daily timestamp window.
This supersedes the original minute prerequisite for daily returns. D8 must assess
capabilities separately by price method. See DAILY_RETURNS.md for the contract.

## D8.1 — Capability gates preserve unresolved source/identity evidence

D8 reports daily numerical completeness separately from readiness. A captured
incomplete acquisition cannot silently become ready because its normalized daily
rows are usable, and observed single-date aliases cannot establish historical
identity/share continuity. Preserve both as explicit scoped blockers; do not
rewrite D4/D7 artifacts or add an assurance waiver. Missing minute history affects
only the minute-session capability. Independently judge payment metadata, retain
vendor event-database and historical delivery limitations, and publish immutable
JSON/CSV audit sidecars before returning a failed selected gate. See QUALITY_AUDIT.md.

## D9.1 — HTML is a separate immutable presentation of a saved audit

Do not add index.html to D8's hash-bound exact file inventory. Publish it under
reports/<dataset>/renderings/<audit>/<render>/ with a separate strict manifest,
source/audit bindings and atomic completion record. Read saved JSON/CSV and
canonical table bytes, checking hashes/keys/counts without a new audit or return
calculation. Keep readiness and unavailable failure evidence unchanged. Use local,
script-free HTML with escaped/redacted text and only controlled relative links.
See HTML_REPORT.md. No source acquisition or model work is added.

## D10.1 — Frozen-input replay is a verification sidecar

Rebuild from embedded source selection/calendar and saved raw pages, independent
of mutable acquisition jobs. Preserve original dataset/audit identities and write
separate input-identified replay evidence. Compare exact portable logical content
separately from Parquet bytes; record original and active implementation context.
Portable local bundles include selected evidence, matching source and dependency
lock, reconstruct a minimal catalog, and never execute exported code or fetch
missing inputs. Existing source artifacts and readiness gates remain unchanged.

## D11.1 — Offline containers consume read-only bundles and writable workspaces

Keep Store's mutable catalog/locks in explicit writable mounts. Replay a read-only
portable bundle into a separate persistent workspace; do not pretend an active
Store can operate on a read-only data root. Map Compose to the non-root host owner
for private bind mounts, keep the default service networkless/credential-free,
and separate explicit online configuration. Verify actual arm64 before amd64;
missing local Docker remains pending and is not replaced with a configuration-only
claim. No user runtime installation or provider requests are part of D11.

## Pilot acceptance: explicit documentary continuity and journal dispositions

After D12 the owner authorized resolving the two daily acceptance topics. Preserve
original source/audit states and publish a separate, input-bound resolution
candidate. The only legacy exception is the two known December timestamp
quarantines revalidated against complete expected sessions. Historical continuity
uses a reviewed finite pilot policy: XOM's actual documented one-for-one successor
bridge, captured boundary references and XLE same-fund evidence. It is not inferred
from ticker equality and does not claim an exhaustive daily security master.
Provider identifier/list-date discrepancies remain explicit. No generic override
or new financial adjustment is introduced. Owner PR review is required before
acceptance; down-stream consumers select the exact reviewed candidate ID and policy
revision. See PILOT_ACCEPTANCE_RESOLUTION.md.
