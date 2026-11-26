# Tasks

## 1. Facts and grouping rule

- [x] 1.1 `store.cluster_brief(id)` (size, confidence, complete; no member list) and a `graph_facts(chain, addresses)` helper (label, type, entity, risk, categories, cluster) reading only local databases (decision 1). Verify: selftest — exchange address, stored cluster member, unknown address, a 10,000-member cluster answered from one row; no fetcher is called (stubs raise).
- [x] 1.2 `GET /api/graph-facts`: 100-address cap, chain and address validation before any read, duplicates read once, `as_of`, same answer under `--offline`, 403 cross-site like other routes. Verify: selftest — JSON shape, 101 addresses → 400, bad address → 400 naming it, offline answer equals online answer with fetchers stubbed to fail.
- [x] 1.3 `steptrace.group_graph(graph, facts, mode, ungrouped)` (decision 2): members exclude seed and summaries, ≥ 2 members, entity only from the shown label's source, cluster keys per chain, joined edges with sums and transaction lists, internal transfers counted. Verify: selftest — seven Binance addresses → one group and one joined arrow; one member → no group; seed in a cluster stays alone; ungrouped key drawn separately; cluster label with "incomplete".

## 2. Web page

- [x] 2.1 Facts in the page: batches of 100 for drawn addresses without facts, `Map` cache until reload, tooltips with entity and cluster in the auto trace and the step graph, failure said in the status line. Verify: selftest section runs the tooltip template under node with a hostile entity name; by hand offline on a stored step graph.
- [x] 2.2 *Group by* control, group nodes and joined arrows from the same rule as 1.3, group panel (members, internal transfers, *Ungroup*), caps counted ungrouped, *Undo* recomputes. Verify: selftest — the page's grouping function and `steptrace.group_graph` give the same groups on shared fixtures (as for summaries); saved file unchanged (format 2, same fields); by hand offline: group, ungroup, undo, save/open.

## 3. Exports

- [x] 3.1 `export.py`: node attributes `entity_id`, `entity_name`, `cluster_id`, `cluster_confidence`, `risk`, `risk_categories`; summary nodes from `others`; CSV columns appended (decision 5). Verify: selftest — GraphML/GEXF attributes, "+17 recipients" summary node, CSV header order (first 16 columns unchanged), formula in an entity name neutralised, hostile name escaped in XML.
- [x] 3.2 `steptrace.to_graph(file, facts, group)`: a checked step graph turned into the export shape (drawn nodes, summaries with members, joined edges, groups when asked). Verify: selftest — shapes for a format 1 and a format 2 file, with and without grouping.

## 4. Case file

- [x] 4.1 `case export` CLI and the JSON + HTML writer (decisions 3, 4, 6): sections, layered SVG drawing, 1000-row transfer cap with "N more", CSP, inert JSON, SHA-256, date of the facts, `--graph`, `--group`, errors write nothing, no network (fetchers stubbed to raise). Verify: selftest — a case with two graphs; hostile note, label and memo escaped; 2500-transfer graph capped; unknown graph → error, no file; `--offline` same output.
- [ ] 4.2 PDF through `pdf.py`: plain text and shapes only, graph drawn up to 150 nodes else node table with the note, "no PDF: …" when fpdf2 or a font is missing. Verify: selftest — PDF written when fpdf2 is present (skipped with a note otherwise), 400-node graph listed not drawn, missing extra reported.
- [ ] 4.3 `case export --format graphml|gexf|csv` with exactly one `--graph`. Verify: selftest — file per format, two graphs refused.

## 5. Checks and docs

- [ ] 5.1 By hand (owner's machine, offline): a stored step graph with exchange counterparties grouped by entity in the web UI; a case with that graph exported to HTML and PDF and opened; GraphML opened in Gephi if available. Verify: notes in HANDOFF.md.
- [ ] 5.2 Docs: `openspec/docs/architecture.md` (route, `case export`, Resource limits: facts batch, transfer cap, PDF node cap), `openspec/docs/security.md` (output table: case HTML/PDF), `README.md` (Group by, case export, export attributes), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the caps and that groups and facts are never stored.
- [ ] 5.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-graph-groups --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/graph-groups` into `main` when the owner asks.
- Later: cluster risk exposure as a score; grouping by risk or time; a web download of the case file.
