# Tasks

## 1. Server

- [x] 1.1 `exposure.indirect`: walk, time windows, pro-rata shares, bounds and unresolved reasons (decisions 2–6). Verify: selftest on fixed histories — a 2-hop path to an exchange gets its share; values plus unresolved equal the unlabelled base; busy, loop, small, hops, reads and offline reasons each appear; a labelled counterparty ends the path.
- [x] 1.2 `indirect`/`hops` on `/api/exposure` (decisions 1, 5). Verify: selftest — `hops=4` and `hops=x` give 400 before any request; without `indirect` the answer is unchanged; offline uses the store only.
- [x] 1.3 `chainrecon exposure` command (decision 8). Verify: selftest on its table and `--json`; offline run on rhnu1 (xrp) gives the direct numbers of the archived change (in bridge 103.41 / unknown 100.00).

## 2. Page

- [x] 2.1 Button, inner ring, path list (decision 7). Verify: `ringSvg` with an inner ring on fixed data gives the expected arcs; a label with markup in a path shows as text; in the browser pane on rhnu1 the inner ring appears and a path opens an intermediary's Overview.

## 3. Checks and docs

- [x] 3.1 Live check on rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk (xrp), 0x16A4E49030E2D07D1D58590533651b761841f316 (xrplevm) and one BTC address; then `--offline`. Numbers and reads used in HANDOFF.md.
- [x] 3.2 Docs: `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-indirect-exposure --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
