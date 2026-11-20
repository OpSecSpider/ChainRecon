# Tasks

## 1. Listing on the server

- [x] 1.1 `src/chainrecon/steptrace.py`: transfer keys (decision 1), direction and counterparty per row, chronology pages and counterparty groups (decision 2). Verify: selftest — two moves in one transaction give `:0`/`:1`; a transfer listed from both ends has one key; groups never add different symbols; UTXO and CoinJoin rows from stubbed fetchers get keys.
- [x] 1.2 Noise reasons `fake_token`, `lookalike`, `dust` and `hidden` counts (decision 4). Verify: selftest with stubbed rows — dust received hidden, dust sent kept, lookalike of a paid counterparty hidden, fake token hidden, `noise=show` returns them with reasons.
- [x] 1.3 Route `GET /api/transfers` in `webapp.py` with parameter checks, `pages_cap`, `history_cut`, offline note (decisions 2, 8). Verify: selftest with the Flask test client — 400 on bad address, `pages`, `per_page`; 403 cross-site; page sizes and `pages_total`; offline empty listing.

## 2. Page

- [x] 2.1 Mode switch and the journal: step mode starts with the seed alone; `steps`, redraw from seed and steps, levels from the seed, *Undo*; an auto-trace graph as step 0 (decision 3). Verify: selftest checks the page source for the mode switch and that step mode does not call `/api/trace`; by hand in the browser on a stored address.
- [x] 2.2 Panel tabs *Overview* / *Transfers*: views, filters, paging, hidden counts, cut note, heavy-address *Load transfers* (decision 5); all chain text through `esc`/`safeUrl`. Verify: by hand on a reference-case address offline; selftest that the tab escapes a hostile symbol (as existing page checks do).
- [x] 2.3 Adding transfers: ticks, groups, *Add all outgoing/incoming*, no duplicates, caps 300 addresses / 3000 transfers refused whole (decision 3). Verify: by hand; the cap message.
- [ ] 2.4 Arrows per `(from, to, symbol)` with total and count; an arrow of one transaction opens the explorer as today, an arrow of several lists them in the panel (decision 6). Verify: by hand on a case with repeated payments and on an auto-trace graph.
- [ ] 2.5 Notes per address; *Save investigation* / *Open* with shape checks and caps; unload warning (decision 7). Verify: save, open in a new page with no requests; a tampered file is refused.

## 3. Checks and docs

- [ ] 3.1 `openspec/docs/architecture.md` (Layers: `/api/transfers`, `steptrace.py`; Resource limits: step graph caps), `README.md` (web UI: step-by-step tracing), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the route, the caps and the saved file format.
- [ ] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-step-trace-ui --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/step-trace-ui` into `main` when the owner asks.
- Follow-ups for 4.7: collapsed summary nodes and caps above 300, step graphs in case files, entities and clusters in the panel.
