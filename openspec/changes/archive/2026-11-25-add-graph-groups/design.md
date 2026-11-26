# Design

## Context

- The page draws two kinds of graph: the auto trace (`/api/trace`) and the step graph (journal → `journalGraph`/`drawnSet`; `steptrace.drawn` is the same rule in Python). Summary nodes are derived at draw time, never stored (add-graph-summaries decision 1).
- `/api/trace` nodes already carry `entity` `{id, name}`, `risk_categories`, label and type. Step rows carry `cp_type`/`cp_label` only (`STEP_ROW`); `cp_entity` is in `/api/transfers` but not kept in the journal.
- Entities: `labels.entity_of(addr)` (spec entities). Risk: `labels.lookup` + `risk` (spec risk-scoring). Clusters: `store.cluster_id_of(chain, method, address)`, `store.cluster_load(id)` (spec address-clusters), Bitcoin/Litecoin/Dogecoin, method `common-input`.
- Cases: `~/.chainrecon/cases/NAME.json` with `addresses`, `notes`, `graphs` (spec case-graphs); each graph is a checked investigation file (`steptrace.check_investigation`).
- `report.py` already writes an HTML case file for one traced address with a static layered SVG (`_svg`), a CSP and a SHA-256 of the JSON; `evidence.py` writes PDFs through `pdf.py` (fpdf2, plain text, no markup — security.md).
- `export.py` writes GraphML/GEXF/CSV from a `/api/trace`-shaped graph (`nodes`, `edges`, `symbol`).

## Goals / Non-Goals

**Goals:** show who stands behind drawn addresses and which drawn addresses are one wallet, without new reads and without making the journal or saved files depend on this machine's databases; a case file to hand over that contains the step graphs; exports that carry what the web UI shows.

**Non-Goals:** grouping by risk, chain or time; any group written into labels, risk or clusters; growing clusters from the graph; writing cases from the web UI.

## Decisions

### 1. Facts are fetched per address, not stored in the journal

`GET /api/graph-facts?chain=C&addresses=A,B,…` returns `{facts: {addr: {type, label, entity, risk, risk_categories, cluster}}, as_of}` where `cluster` is `{id, size, confidence, complete}` or null. At most 100 addresses (400 "at most 100 addresses a request" before any read); every address is validated for the chain (400 names the first bad one); duplicates are read once. Sources are `labels.lookup`/`entity_of`/`risk` and `store.cluster_id_of` plus a new light `store.cluster_brief(id)` (size, confidence, complete — no member list, so a 10,000-member cluster is one row read). Nothing is fetched, so `--offline` gives the same answer and `--fresh` has nothing to skip.

The page asks for addresses it draws and has no facts for, in batches of 100, and keeps them in a `Map` keyed `chain:address` until reload. *Group by* waits for the pending batches of the current drawing; a failed batch leaves those addresses ungrouped and says so in the status line.

Alternative: put entity and cluster into each journal row at add time. Rejected: a file saved before `update-labels` or before a cluster grew would draw stale groups forever, and files would change format for data that is this machine's, not the chain's.

### 2. Grouping rule (page and `steptrace.group_graph`)

Input: the drawn graph (after summaries), the facts, the mode, the set of ungrouped keys. A key is `entity:<id>` or `cluster:<chain>:<id>`. Members are drawn addresses that are not the seed and not summary nodes. A key with at least two members becomes one group node, unless the user ungrouped it. In entity mode the entity is the one from the shown label's source (spec entities), so a disputed or hidden label never groups. In cluster mode only stored common-input clusters count; the group node has a dashed border and the word "heuristic".

Edges: every drawn arrow with an end in a group is re-pointed at the group node; arrows with the same (from, to, symbol) after re-pointing are joined (sum of value and transfer count, list of transactions kept for the panel); arrows with both ends in the same group are dropped from the drawing and counted as the group's internal transfers.

A group node's label: "Binance · 7 addresses" (entity name, escaped) or "Cluster 12 · common-input, high · 4 of 500 on graph" (incomplete clusters add "incomplete"). Clicking it opens a panel: members with label and per-member totals, internal transfers, *Ungroup* (adds the key to the ungrouped set). Ungrouped keys and the mode are view state: kept until reload, not in the journal or saved file.

Caps are checked as today, on the ungrouped drawing; grouping only ever reduces drawn nodes. Largest structure: the drawn graph (≤ 1000 nodes, ≤ 10,000 transfers) and the facts map for those nodes.

### 3. Case file: `case export`

`chainrecon case export NAME [--out DIR] [--graph N]… [--group none|entity|cluster] [--format html|graphml|gexf|csv]`:

- `html` (default) writes `<NAME>-case.json` (the case, each chosen graph's checked file, the drawn set, groups, facts with `as_of`), `<NAME>-case.html` and, when `pdf.available()` and a font is found, `<NAME>-case.pdf`; else the HTML and terminal say "no PDF: <reason>". No `--graph` means every graph of the case.
- `graphml|gexf|csv` needs exactly one `--graph N` and writes `<NAME>-graph<N>.<ext>` through `export.py` (decision 5).
- An unknown case, graph number or a graph that fails `check_investigation` again stops with the reason; nothing is written.

The HTML follows `report.py`: no script except the inert JSON block, the same CSP, chain text through `esc`, links through the same safe-URL rule, the SHA-256 of the JSON printed. Sections: case header (name, created, updated, note), addresses (role, chain, address, label, entity, risk, last snapshot), case notes, then per graph: title, chain, asset, seed, saved time, counts, the drawing, per-address notes from the file, drawn addresses (label, entity, cluster with confidence and completeness, risk categories), summaries with their members, transfers (time, from, to, value, symbol, tx link) — at most 1000 rows, then "N more transfers in <NAME>-case.json".

Drawing: a layered SVG like `report._svg`, columns by step distance from the seed (seed 0; a step's new counterparties one column right of the step's address; auto-step nodes by their `level`), summaries dashed, groups as in decision 2 when `--group` is set. Labels come from the facts, so the file states "labels, entities and clusters as on this machine on <date>".

PDF: fpdf2 primitives only (rect, line, cell with plain text) — no SVG or HTML markup, per security.md. A graph of at most 150 drawn nodes is drawn on its own landscape page scaled to fit; a larger one is listed as a table with "graph too large to draw in the PDF (N nodes); see the HTML".

No fetch at all: `case export` reads only the case file, the label database and `transfers.sqlite`; `--offline` changes nothing and `--fresh` has nothing to skip. Largest structure: one case with 20 graphs of ≤ 10 MB each, processed one graph at a time.

### 4. Why `case export`, not `report --case`

`report` traces an address live; a case is already-collected data. Keeping it under `case` keeps `report` unchanged and makes "nothing is fetched" a property of the command.

### 5. Export attributes and summary nodes

`export.py` node attributes gain `entity_id`, `entity_name`, `cluster_id`, `cluster_confidence`, `risk` (0–100) and `risk_categories` (comma-joined), empty when unknown. `trace --export` reads entity and risk from the trace nodes it already has, and clusters from the store. A followed node with `others` gains one node `others:<id>:<out|in>` of `kind` `summary`, label "+N recipients" / "+N senders", attributes `count`, `value`, `transfers`, joined by one edge. A step graph is turned into the same shape (`steptrace.to_graph(file, facts)`: drawn nodes, summaries as summary nodes with their members in a `members` attribute, joined edges). CSV appends `from_entity, from_cluster, from_risk, to_entity, to_cluster, to_risk` after the existing columns, so existing imports keep their column positions; every new text cell goes through `csv_safe`.

### 6. Untrusted text

Entity names and labels can come from imported datasets and are treated like chain text: escaped in the page (`esc`), the HTML case file, GraphML/GEXF (`quoteattr`) and neutralised in CSV. Notes from a saved file are escaped the same way. The PDF writes plain text only.

## Risks / Trade-offs

- A group by entity hides how many separate deposit addresses there were → the label says "· 7 addresses" and the panel lists them; *Ungroup* is one click.
- Cluster groups are heuristic → dashed border, "heuristic", confidence and "incomplete" shown on the node itself.
- Facts are this machine's and change after `update-labels` or cluster growth → the case file states the date; saved files never contain them.
- A big case can make a big HTML → transfer tables capped at 1000 rows per graph, the rest in the JSON.
