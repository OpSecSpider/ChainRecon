# HANDOFF — add-graph-groups (phase-4 item 4.7, part 2)

Branch `feat/graph-groups` off main 705a5be. One commit per task (find them by message, "add-graph-groups N.N"). Not archived, not merged, not pushed.

## State

- `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys): 1293 passed, 0 failed (main baseline 1224; new sections 143–151; sections 99, 107, 112 and 121 updated where they asserted the old behaviour: note in renderGraph's tooltip, exports without `others` or `entity`, double-click on a group).
- `openspec validate add-graph-groups --strict`: valid; `openspec validate --specs --strict`: 17 passed.
- New spec `graph-groups`; `case-graphs` gains case export requirements; `csv-export` "Graph edge list" modified (columns appended).
- Owner approved the proposal as is on 2026-11-25 ("Так, починай").

## What was built

- `store.cluster_brief(id)`: size, confidence, complete from one row and one count.
- `graphfacts.py`: `facts(chain, addresses)` → label, type, entity, risk, categories, stored cluster; `as_of()` (newest dataset import date). Local databases only.
- `GET /api/graph-facts` (≤ 100 addresses, all validated before reading; 400 names the bad address).
- `steptrace.group_graph` (the grouping rule) and `steptrace.to_graph` (a checked step graph in the exporters' shape — `journalGraph` in Python, compared with the page in section 148). Note: `steptrace.groups` already existed (counterparty groups of `/api/transfers`), hence the name.
- Page: `#groupBy`, `FACTS` map, `showGraph` / `loadFacts` / `groupGraph` / `groupHtml` / `inspectGroup` / `nodeTitle`; `lastGraph` stays the ungrouped graph (every lookup by address and the caps), `drawnGraph` is what vis draws.
- `export.prepare`: facts per node and `others` as `summary` nodes; new node attributes (`entity_id`, `entity_name`, `cluster_id`, `cluster_confidence`, `risk`, `risk_categories`, `count`, `value`, `transfers`, `members`); CSV columns appended.
- `casefile.py` + `chainrecon case export NAME [--out] [--graph N]… [--group] [--format html|graphml|gexf|csv]`: JSON + HTML (CSP, inert JSON, SHA-256, ≤ 1000 transfers per graph) + PDF (fpdf2 text/rect/line; Courier text forced to Latin-1; graph drawn up to 150 nodes).

## Deviations / decisions made while building

- A summary's CSV label is written `'+17 recipients` (the leading `+` is neutralised like every text cell); spec sentence says so.
- Addresses without a local label keep the label the saved rows carried (what the page showed), marked `label_from: "the saved graph"` in the JSON.
- Entity records missing on this machine still group (id used as the name), as `labels.entity_of` gives them.

## Checked by hand (2026-11-25, offline server on port 8765)

- Tron auto trace TEySEZ… (`direction=in`): 4 facts in one request; two nodes given a test entity `<b>Test</b> Exchange` in the page's memory grouped into one node with joined arrows, the name shown as text in node, tooltip and panel; *Ungroup* and back to *No groups*; no console errors.
- Stored cluster 3Q1ZPP3G… (6 addresses, `high`): tooltip "cluster 5 (heuristic: common-input) · 6 addresses · high". No stored BTC transfers on this machine, so grouping by a real cluster could not be drawn offline (covered by selftest 145/146).
- `case export` of a temporary case with 200 incoming transfers of TEySEZ… (built through `/api/transfers` offline): HTML 360 KB, JSON 271 KB, PDF 8 pages, 0.7 s; HTX and Poloniex labels drawn; GraphML of the graph 11 KB. The temporary case was deleted afterwards.
- Gephi not available here: GraphML/GEXF checked by selftest only.

## Later

- Grouping by risk or time; cluster risk exposure; a web download of the case file; FtM export.
