# Handoff — add-graph-summaries

Phase-4 item 4.7, part 1, on top of `add-step-trace-ui`: summary nodes in the step graph and the auto trace, graph caps set when the server starts, step graphs kept in case files. Branch `feat/graph-summaries` (off `main` c6b2955), main checkout, no worktree, not pushed, not merged.

## State (2026-11-20)

All tasks done, one commit per server task and one for the page (find them by message: "propose add-graph-summaries", "(add-graph-summaries 1.1)" … "(add-graph-summaries 1.5)", "(add-graph-summaries 2.1-2.5)", "(add-graph-summaries 3.1)"; 3.2 is the commit that adds this file). `openspec validate add-graph-summaries --strict` and `openspec validate --specs --strict` pass; selftest **927 passed, 0 failed** (offline, no API keys, `PYTHONPATH=src .venv/bin/python3 selftest.py`; baseline on `main` 870/0).

- Server: `chains.flows(rest=True)` → `(top, others)`; `trace.build_graph` puts `others` on followed nodes (tree, exports, reference cases unchanged; section 107). `serve --graph-nodes/--graph-transfers/--graph-fanout`, `steptrace.limits`, `GET /api/limits` (section 108). `steptrace.check_investigation` + `steptrace.drawn` (section 109). `case.add_graph/drop_graph/graphs/graph`, CLI `case add-graph`, `case drop-graph`, graphs in `case show` (section 110). `GET /api/cases`, `GET /api/case-graph` (section 111).
- Page (`web/index.html`): `drawnSet`, `autoSummaries`, `withAutoSummaries`, `txCount`, `journalGraph` with summaries; `LIMITS` from `/api/limits`; `capRefusal(J, step, nTx)` counts what would be drawn; `expandStep`; `summaryHtml`, `autoSummaryHtml`, `inspectSummary`, `loadLeftOut`; `caseGraphsHtml`, `listCaseGraphs`; file format 2. Section 112 runs the page functions under node and feeds the same good and bad files to the page and to Python (same accept/refuse and counts). Sections 99–103 updated for the new dependencies and format 2.
- Checked by hand offline (`chainrecon --offline serve`, port 8765) on tron TEySEZLJf6rs2mCujGpDEsgoMVWKLAk9mT: *Add all incoming* with noise shown → 22 addresses (1 summary "+130 addresses"), 510 transfers; *Expand chosen* 2 → 24, *Undo* → 22; auto trace `in` depth 2 → "+147 more senders", *Load them* = exactly one `/api/transfers` request, adding one sender continues step 0 and the left-out arrow is not counted (298 transfers); *From a case…* with no case graphs shows the hint. No console errors.
- Not checked by hand: opening a graph from a case in the browser (no case with a graph in the real `~/.chainrecon`; the route and `openInvestigation` are covered by sections 111 and 112).
- Design decision 5 was refined while implementing: the Python check counts **drawn** addresses with `steptrace.drawn` (not all endpoints) and does not validate the seed's address format, so it agrees with the page.

## Merging into `main`

`main` (= `origin/main`, c6b2955) has not moved since the branch point; `--no-ff` to match earlier changes; no conflicts expected.

## Not done / next

- Archive the change and sync the specs (`step-trace` modified, new `case-graphs`); merge into `main` and push when the owner asks.
- Later for 4.7: entities and clusters in the panel (after 4.5, 4.6); step graphs in the HTML/PDF/MD case file; summaries in exports.
- A summary's fan-out is the journal's: changing it redraws every step's summaries (by design — summaries are drawn, not stored).
