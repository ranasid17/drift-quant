# D4 — daily-first acquisition in progress

Owner @ranasid17; implementer Codex in this chat; no delegated agents.
Issue #6; branch `codex/d4-daily-first-acquisition`; baseline merged D2
`6965c5b459caaeb4dfc375f3f8042627e36892a6`.

Implement offline acquisition planning and explicit-online fetch for XOM/XLE.
Daily OHLCV plus references and corporate actions have priority. Minute history
uses independent resumable acquisition plans; `all` processes daily first.
Use existing-subscription requests, five/minute, durable D3 snapshots, frozen
bounds, cache verification, resume/refresh lineage and honest coverage reports.

Verification will include offline failure/integration tests, a manually triggered
bounded online-smoke workflow, and an explicitly online small local slice. No
full continuous historical run starts automatically. D5 onward retain normalized
tables, action economics, total returns, dataset readiness, report UI and Docker.
