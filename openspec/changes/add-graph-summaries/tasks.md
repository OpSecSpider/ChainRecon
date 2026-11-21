# Tasks

## 1. Server

- [ ] 1.1 `chains.flows(rest=True)` returns `(top, others)`; `trace.build_graph` puts `others` on followed nodes; `build`/`build_tree`/exports unchanged (decision 3). Verify: selftest with stubbed rows — 43 counterparties, branching 3 → `others.count` 40 and totals; reference cases replay unchanged.
- [ ] 1.2 `serve --graph-nodes/--graph-transfers/--graph-fanout` with ranges, `create_app(limits=…)`, `GET /api/limits` (decision 4). Verify: selftest — defaults, raised values, out-of-range CLI error, 403 cross-site.
- [ ] 1.3 `steptrace.check_investigation` for formats 1 and 2 (decision 5). Verify: selftest — good files of both formats, wrong format, unknown chain, bad seed, 20000 transfers, 1001 addresses, long note, note for an address not on the graph.
- [ ] 1.4 `case.add_graph`/`drop_graph`, CLI `case add-graph`/`drop-graph`, graphs in `case show` (decision 6). Verify: selftest — add, numbers after drop, 21st refused, 10 MB refused, bad file leaves the case unchanged, hostile title escaped in `show`.
- [ ] 1.5 `GET /api/cases`, `GET /api/case-graph` (decision 6). Verify: selftest — listing, 400 for path-like names and bad `n`, 404 unknown, 400 for an edited oversize graph, 403 cross-site, works offline.

## 2. Page

- [ ] 2.1 Caps from `/api/limits` with fallback; `capRefusal` counts drawn addresses through `journalGraph` (decisions 1, 4). Verify: selftest runs the page functions under node; by hand with `--graph-nodes 50`.
- [ ] 2.2 Summary nodes in `journalGraph` (ranking, ids, arrow, a summarised address leaving when drawn) (decision 1). Verify: selftest under node — 120 counterparties, fan-out 20 → 20 + 1 summary; already-drawn counterparty not summarised; undo; by hand offline on a stored address with many counterparties.
- [ ] 2.3 Summary panel, *Expand chosen/all* as steps, cap check (decision 2). Verify: selftest under node — expansion step and undo; panel escapes a hostile label; by hand.
- [ ] 2.4 Auto-trace summary nodes and *Load them* (decision 3). Verify: by hand offline on a reference-case seed (one request, groups not on the graph, add continues step 0).
- [ ] 2.5 Saved file format 2 (fan-out, expand steps), opening 1 and 2, max-cap and server-cap messages; *Open* → *From a case…* (decisions 5, 6). Verify: selftest feeds the same good and bad files to the page's and Python's checks; by hand save/open and open from a case with no other request.

## 3. Checks and docs

- [ ] 3.1 `openspec/docs/architecture.md` (Layers: routes and case graphs; Resource limits: 4.7 caps), `README.md` (web UI summaries, `serve` options, `case add-graph`), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the options, ranges, routes and file format 2.
- [ ] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-graph-summaries --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/graph-summaries` into `main` when the owner asks.
- Later for 4.7: entities and clusters in the panel (after 4.5, 4.6); step graphs in the HTML/PDF case file.
