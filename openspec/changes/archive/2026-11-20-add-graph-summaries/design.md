# Design

## Context

After `add-step-trace-ui` (spec `step-trace`):

- The page keeps a journal `{seed, chain, asset, steps, notes}`. `journalGraph(J)` turns it into `{nodes, edges}`: nodes are the seed and every endpoint of every step row, arrows group rows per `(from, to, symbol)`, levels are breadth-first hops from the seed. An auto-trace graph can be step 0 (`{auto: true, graph}`).
- Caps are page constants `MAX_NODES = 300`, `MAX_TX = 3000`; `capRefusal` refuses an addition whole.
- `/api/trace` runs `trace.build_graph`; per followed address it calls `chains.flows(address, chain, branching, direction, asset)`, which ranks every counterparty by total (ties by address) and returns the first `branching`. The rest is computed and thrown away.
- Case files (`case.py`) are JSON under `~/.chainrecon/cases/NAME.json`: `{chainrecon_case: 1, name, created, updated, addresses, notes, refreshes}`, written atomically. Only the CLI writes them; the web server has no state-changing route (step-trace decision 7 kept it that way).
- The saved investigation file is format 1, checked in the page by `readInvestigation` (whitelisted fields, caps on raw counts first, whole file refused).

## Goals / Non-Goals

**Goals:**
- A step that adds hundreds of counterparties draws a readable graph and does not exhaust the node cap.
- The auto trace says what `branching` left out and lets the investigator reach it with one request.
- Caps can be raised for a large case, within maxima, and are the same in the page, the saved file and the case file.
- A step graph can be kept with its case and reopened from the web UI without a write route.

**Non-Goals:**
- Entities, clusters, risk (4.5, 4.6, 4.8).
- Summaries in exports, the terminal tree or reference-case output.
- A web route that writes case files.

## Decisions

### 1. Summaries are drawn, not stored

The journal stays the truth; summaries are decided in `journalGraph` each time the graph is drawn. For each step `s` (not step 0) and each `(direction, symbol)` of its rows, the counterparties that are **new** in that step (not the seed, not an endpoint of an earlier step or of step 0, not expanded) are ranked by their total value in the step, then by address. If there are more than `fanout`, the first `fanout` are drawn as addresses; the rest become one node

`id = "summary:<step index>:<address>:<direction>:<symbol>"`, type `summary`, label "+N addresses", tooltip "+N addresses · <total> <symbol> · M tx (click to list and expand)",

with one arrow between the step's address and the summary (direction as the money went) labelled "<total> <symbol> ×M". A counterparty already drawn by any means is never put into a summary; a counterparty that later becomes drawn (a later step reaches it, or it is expanded) leaves the summary on the next draw, and a summary that empties disappears.

Ranking by value collapses small counterparties together with the fan-out ("small transfers and fan-outs beyond the cap", Resource limits); no separate value threshold, so there is one knob.

Caps: a summary counts as one address. The transfer cap counts every row in the journal, drawn or summarised. `capRefusal` therefore checks the addresses an addition would **draw**, which needs the same rule: it runs `journalGraph` on the journal with the candidate step appended and compares the node count, instead of adding endpoints to a set.

Alternative: collapse at add time and store the summary in the step. Rejected: undo, expand and a later step reaching a summarised address would each need to rewrite stored summaries; drawing from the journal keeps undo exact for free.

### 2. Expanding

Clicking a summary node opens the panel (no request): its counterparties with count, total, label/type (from the rows' `cp_label`/`cp_type`), ticks, *Expand chosen*, *Expand all*. An expansion is a step `{expand: <summary id>, addresses: [...]}`; `journalGraph` treats every listed address as drawn. It is checked against the node cap like an addition and refused whole. *Undo* pops it. An expand step adds no transfers.

### 3. Auto-trace summaries

`chains.flows` gains `rest=False`; with `rest=True` it returns `(top, others)` where `others = {"count", "value", "tx"}` over the ranked counterparties after `top` (same filters: value > 0, no CoinJoin rows). `trace.build_graph` calls it with `rest=True` and puts `others` on the followed node when `count > 0`. `trace.build` / `build_tree` (CLI tree, reference cases) and exports keep calling `flows` as today, so their output does not change.

The page draws `others` as a summary node `summary:auto:<address>:<direction>` "+N more recipients" (or "senders" for `direction=in`) with an arrow labelled with `value` and `tx`. Clicking it opens the panel with *Load them*: one `/api/transfers?view=counterparty&direction=<out|in>` request (200 groups a page, `pages` as the trace), listing the groups whose counterparty is not on the graph, with the 4.20 ticks and *Add to graph*; adding continues the auto trace as a step (step 0 stays). The summary's count is not reduced by additions (it is the trace's fact about what it left out); its tooltip says "N left out by branching 3".

The listing may show more or fewer counterparties than `count` when the panel hides noise (dust and lookalikes are hidden by default) — the panel says "N left out by the trace; M listed, K hidden as noise".

### 4. Caps set at server start

`chainrecon serve --graph-nodes 300 --graph-transfers 3000 --graph-fanout 20`, ranges 50–1000, 100–10000, 5–100; out of range is a CLI error before the server starts. `webapp.create_app(limits=…)` keeps them; `GET /api/limits` returns `{"nodes", "transfers", "fanout", "max": {"nodes": 1000, "transfers": 10000}}`. The page reads it once on load (falls back to 300/3000/20 if the request fails, and says so in the status line).

Largest structure in the page: the journal, ≤ 10 000 rows (about 4 MB as JS objects at ~400 bytes a row) plus listings opened in the session; vis-network draws at most 1000 nodes. On the server nothing new is held: `others` is three numbers per node.

### 5. Saved file format 2 and checks shared with Python

Format 2 adds `"fanout": <int>` and steps of the form `{"expand": "<summary id>", "addresses": [...]}`. The page writes format 2, opens 1 and 2. Opening checks against the **maximum** caps (1000 / 10000), not the server's current ones, then against the current ones with a message that names the option to start the server with ("this investigation has 450 addresses; start the server with --graph-nodes 450 or more") — a file saved on a server with raised caps opens elsewhere with a clear reason.

A file's `fanout` is used to draw it (so it looks as it was saved); the server's fanout applies to new steps only. Expand steps list addresses, so a different fanout never loses an expansion.

`steptrace.check_investigation(obj, limits=None)` repeats the page's checks in Python for `case add-graph` and `/api/case-graph`: format 1 or 2, known chain (`chains.ALL_CHAINS`, the page's list), non-empty seed and asset, field types, string lengths (1000, notes 2000), fan-out in 5–100, rows ≤ the transfer cap, **drawn** addresses ≤ the address cap (counted with `steptrace.drawn`, the Python form of decision 1, so a file whose summaries keep it within the cap is accepted), notes only for drawn addresses; unknown fields are dropped. It raises `InvestigationError` with the first fault, or returns `{chain, seed, asset, saved, fanout, steps, addresses, transfers, file}` where `file` holds only the accepted fields. The seed is not checked against the chain's address format, as the page does not either: the two checks must agree. Files are capped at 10 MB here (the page's own limit for a file it opens stays 20 MB). The selftest feeds the same good and bad files to both (the page's function runs under node, as section 100 does).

### 6. Graphs in case files

`case.add_graph(name, path, title="")` reads at most 10 MB, `json.loads`, `check_investigation`, and appends `{"n", "title", "added", "chain", "seed", "addresses", "transfers", "steps", "graph": <the file object>}` to `case["graphs"]` (created when absent). At most 20 graphs per case; `n` is one more than the highest so far, so numbers stay stable after a drop. `case.drop_graph(name, n)`. `case show` prints a "Step graphs" table (n, title, chain, seed, addresses, transfers, added). The case format stays 1: `graphs` is a new optional key, and an older ChainRecon loads and saves the case without touching it (`save` writes every key it loaded).

Web, read-only:
- `GET /api/cases` → `[{"name", "updated", "graphs": [{"n", "title", "chain", "seed", "addresses", "transfers", "added"}]}]` for cases in `CASES_DIR` (only files `case.all_cases` lists; unreadable ones skipped).
- `GET /api/case-graph?case=NAME&n=N` → the stored graph object. `case` must match `[\w.-]{1,64}` (a name, never a path: `path_for` also accepts paths, so the route checks the pattern itself and refuses `/`, `..` and `.json`); `n` an integer; 400 with `error` otherwise, 404 when the case or graph does not exist. The stored object is re-checked with `check_investigation` before it is sent (a case file is user-editable), and the page opens it through `readInvestigation` like any file.

Both routes pass the same-origin checks as every API route and are answered under `--offline` (local files only).

Alternative: a POST route that saves the open graph into a case. Rejected for the same reason as in step-trace decision 7: the server stays without state-changing routes; *Save investigation* plus `case add-graph` is two steps but keeps a page in another tab from ever writing to `~/.chainrecon`.

### 7. `--offline` and `--fresh`

Summaries are drawn from the journal: no read. `others` comes from the read `trace` already did, so it follows the trace's offline/fresh behaviour. Expanding an auto-trace summary is an `/api/transfers` request and behaves as that route does (offline: stored rows only, with its note). Case routes read local files in every mode.
