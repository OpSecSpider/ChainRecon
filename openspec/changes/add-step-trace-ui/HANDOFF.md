# Handoff — add-step-trace-ui

Phase-4 item 4.20: step-by-step tracing in the web UI. The graph starts with one wallet; clicking an address opens its transfers in the side panel; the transfers the analyst ticks grow the graph, one undoable step at a time. Branch `feat/step-trace-ui` (off `main` a5340d3), main checkout, no worktree, not pushed, not merged.

## State (2026-11-20)

All tasks done, one commit per step (find them by message: "propose add-step-trace-ui", "(add-step-trace-ui 1.1)" … "(add-step-trace-ui 3.1)"; 3.2 is the commit that adds this file; "free-drag layout" sits between 2.1 and 2.2). `openspec validate add-step-trace-ui --strict` and `openspec validate --specs --strict` pass; selftest **849 passed, 0 failed** (offline, no API keys, `PYTHONPATH=src .venv/bin/python3 selftest.py`; baseline on `main` 766/0).

- Backend: `steptrace.py` — transfer keys (CoinJoin `coinjoin:<hash>:<n>`), `classify()` with noise reasons `fake_token` / `lookalike` / `dust` and `hidden` counts (weak resemblance only for zero/dust rows; paid counterparties never lookalike), `annotate()` normalizes from/to. Route `GET /api/transfers` in `webapp.py` (parameter checks, `pages_cap`, `history_cut`, `view`, `note`, offline empty listing; `labels.enrich` only for the page's counterparties and not offline).
- Page (`index.html`): `#mode` select; journal (`journal`, `journalGraph`, `addStep`, `undoStep`, `startSteps`), an auto-trace graph as step 0; free drag after first layout; panel tabs Overview / Transfers (filters, paging, hidden noise counts, cut note, `heavyNode()` gates Load transfers, `transfersHtml()` pure); ticks, groups, Add all outgoing/incoming, caps 300 addresses / 3000 transfers refused whole (`capRefusal`); arrows per `(from, to, symbol)` labelled "<total> <symbol> ×N" — one transaction opens the explorer, several list in the panel (auto-trace arrows read from the lighter end); notes per address; Save investigation / Open (`readInvestigation` whitelists fields, caps checked first, no request on open); unload warning while dirty.
- Selftest: new sections 96–103.
- Docs: `openspec/docs/architecture.md` (layers, "Step graphs" resource limits), `README.md` web UI "Step by step", `ЛОКАЛЬНІ-ЗМІНИ.md`.
- Checked by hand offline (`.venv/bin/chainrecon --offline serve`, config in `../.claude/launch.json`, port 8765) on stored Tron `TEySEZLJf6rs2mCujGpDEsgoMVWKLAk9mT`.

## Merging into `main`

`main` has not moved since the branch point; `--no-ff` to match earlier changes; no conflicts expected.

## Not done / next

- Not checked against live APIs; by hand only offline on stored data.
- Archive the change and sync the specs; merge into `main` when the owner asks.
- Follow-ups for 4.7: collapsed summary nodes and caps above 300, step graphs in case files, entities and clusters in the panel.
- Still pending from earlier: widen the Bybit reference-case window past 2025-02-22.
