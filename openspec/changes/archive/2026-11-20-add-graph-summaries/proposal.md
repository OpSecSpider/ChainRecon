# Proposal

## Why

The step-by-step graph (4.20) draws every counterparty the investigator adds. *Add all outgoing* on a distribution wallet adds dozens to hundreds of addresses at once: the graph becomes a fan of small nodes, the transfers that matter are lost among them, and the 300-address cap is reached after one or two such steps. The auto trace has the opposite problem: `branching` keeps the top 3 counterparties per address and says nothing about the rest, so the investigator cannot see that 40 more recipients were left out, or reach them without starting over.

Phase-4 item 4.7 (investigation graph) asks for exactly this, under "Resource limits" in `openspec/docs/architecture.md`: the graph sent to the browser has a node and edge cap; small transfers and fan-outs beyond the cap are collapsed into a summary node the user expands on demand (one more request, not the whole graph up front); the graph is built from `transfers.sqlite` and cases, not from new fetches at render time. The step-trace change left three follow-ups for it: summary nodes, caps above 300, step graphs in case files. Entities and clusters in the panel wait for 4.5 and 4.6.

## What Changes

- **Summary nodes in the step graph.** When one step adds more new counterparties in one direction and symbol than the fan-out limit (default 20), the 20 largest by total value are drawn as addresses and the rest are drawn as one summary node, "+N addresses · <total> <symbol> · M tx", with one arrow. Small counterparties are the ones that collapse, because the ranking is by value. Nothing is dropped: the summarised transfers stay in the step, in the saved file and in the transfer cap.
- **Expanding a summary.** Clicking a summary lists its counterparties in the panel from the journal (no request) with ticks; *Expand chosen* and *Expand all* draw them as ordinary addresses, recorded as one step that *Undo* removes.
- **Summary nodes in the auto trace.** `/api/trace` reports, per followed address, how many counterparties `branching` left out and their total (from the same read, no extra request). The page draws them as a summary node "+N more recipients" (or senders). Clicking it reads that address's counterparty listing with one `/api/transfers` request and offers the left-out groups for *Add to graph*, which continues the graph as a step (4.20 machinery).
- **Caps set when the server starts.** `chainrecon serve --graph-nodes` (default 300, 50–1000), `--graph-transfers` (default 3000, 100–10000), `--graph-fanout` (default 20, 5–100). The page reads them from a new route `GET /api/limits`. Summaries keep the drawn graph within the node cap while the journal holds more transfers.
- **Step graphs in case files.** `chainrecon case add-graph NAME FILE [--title]` checks a saved investigation file (the same shape checks and caps as the page) and stores it in the case; `case drop-graph NAME N` removes one; `case show` lists them. In the web UI, *Open* gains *From a case…*: new read-only routes `GET /api/cases` and `GET /api/case-graph?case=NAME&n=N` serve the stored graphs, and the page opens them through the same checks as a file. The web server still writes nothing.
- **Saved investigation file, format 2.** Adds expand steps and the fan-out the graph was drawn with. Format-1 files still open.

Not in scope: entities and clusters in the panel (4.5, 4.6), risk (4.8), summary nodes in GraphML/GEXF/CSV exports and in the terminal trace tree (they keep listing what they list today), writing case files from the web UI, step graphs in the HTML/PDF/MD case file.

Affected: web page `index.html` (summary nodes, expand, *From a case…*, caps from the server); `/api/trace` JSON gains `others` on followed nodes (exports, the CLI tree and reference-case output unchanged); new routes `GET /api/limits`, `GET /api/cases`, `GET /api/case-graph`; CLI `serve` (three options), `case add-graph`, `case drop-graph`, `case show` (graphs listed). No new network host, API key or dependency. No new file under `~/.chainrecon`: the case file `~/.chainrecon/cases/NAME.json` gains a `graphs` list (format stays 1; older ChainRecon ignores the key).

**Caps** (Resource limits): drawn addresses (summary nodes count as one each) ≤ `--graph-nodes`; transfers in the journal ≤ `--graph-transfers`; counterparties drawn per step, direction and symbol before the rest collapse = `--graph-fanout`. An addition or expansion past a cap is refused whole with the message 4.20 uses ("the graph holds at most N addresses (M now); nothing added"). A case holds at most 20 graphs, each at most 10 MB as JSON; `case add-graph` refuses more with a message naming the limit. A summary's expansion is one `/api/transfers` request (auto trace) or none (step graph). Caching: no new table; `others` comes from the rows `trace` already read from `transfers.sqlite`; case graphs are read from the case file on each request.

## Capabilities

### New Capabilities
- `case-graphs`: step graphs stored in case files — `case add-graph`/`drop-graph`/`show`, `GET /api/cases`, `GET /api/case-graph`, checks and limits.

### Modified Capabilities
- `step-trace`: summary nodes and their expansion; auto-trace summaries; caps set at server start and `GET /api/limits`; saved file format 2.

## Impact

- Code: `chains.py` (`flows` can return the rest), `trace.py` (`others` per node), `steptrace.py` (Python check of an investigation file), `case.py` (graphs), `cli.py` (`serve` options, `case add-graph`, `case drop-graph`, `case show`), `webapp.py` (three routes, limits), `web/index.html`, `selftest.py`.
- Docs: `openspec/docs/architecture.md` (Layers: routes; Resource limits: 4.7 caps), `README.md` (web UI, cases), `ЛОКАЛЬНІ-ЗМІНИ.md`.
