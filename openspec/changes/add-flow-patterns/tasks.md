# Tasks

## 1. Detector

- [x] 1.1 `src/chainrecon/patterns.py`: `detect` with fan-out, fan-in, gather-scatter (decisions 1–2), constants at the top, row filtering (payments, timestamp, symbol, noise via `steptrace`'s classification, decision 6), `is_service` callable (decision 3); `heuristics.METHODS` for the five methods. Verify: selftest section with synthetic rows — fan at 5 and not at 4, 24-hour window edge, similar-size confidence, gather-scatter replacing the two fans, coinjoin/dust rows ignored, a service centre skipped and counted, rows without time counted.
- [x] 1.2 `scatter-gather` and `cycle` with `graph=True`, bounds and `cut` (decisions 2, 9). Verify: selftest — scatter-gather with 3 intermediaries (`high` when exclusive), A→B→C→A in time order found and in wrong order not, two-address dust loop dropped, loop through an exchange dropped, step limit sets `cut`.

## 2. Commands

- [x] 2.1 `profile`, `investigate`, `/api/profile`: pattern lines and JSON from the history already read (decision 4). Verify: selftest with stubbed history — lines and JSON present, request count unchanged, `--offline` same output.
- [x] 2.2 `trace` / `/api/trace` both directions: keep expanded rows, run `detect(graph=True)` once, "Flow patterns" block, findings with `risk = 0`, `patterns` in graph JSON; drawing unchanged (decision 4). Verify: selftest — nodes/edges equal to a run with detection off, findings and JSON present, backward trace, offline.
- [x] 2.3 `case patterns NAME [--graph N]`, `case export` section per graph (JSON/HTML/PDF), `report` case files list pattern findings with description and thresholds; no label, no risk. Verify: selftest — case export of a stored step graph with a cycle, report risk and labels equal to a run without patterns, HTML escapes addresses, no network.
- [x] 2.4 Exports and web: `patterns` node attribute in GraphML/GEXF/CSV (trace and step graph); auto-trace tooltips and info-panel list in `web/index.html` (decision 5). Verify: selftest export attribute and CSV neutralising; page checked in the browser on a stored fixture.

## 3. IBM AML-Data benchmark

Moved out by the owner on 2026-12-02 ("злити зараз"): the change is archived without it; the benchmark becomes its own change once HI-Small is downloaded. Decision 8 stays as the plan for it.

- [-] 3.1 (moved to a follow-up change) Owner downloads `HI-Small` transactions and patterns files from Kaggle (login needed) into a local folder outside the repo; pin the column layout and patterns-file format from the file, record them in design.md decision 8.
- [-] 3.2 (moved to a follow-up change) `tools/aml_patterns_benchmark.py` (decision 8): streamed per day, per-type recall and results outside laundering transactions; numbers recorded in HANDOFF.md; thresholds changed only on the owner's word. Verify: tool runs on HI-Small; a 50-row synthetic file in the IBM format under `tools/fixtures/aml/` (written by us, not IBM data) is parsed by a selftest section.

## 4. Docs and checks

- [x] 4.1 README (flow patterns, what each means, that they are leads; roadmap line for IBM AML-Data updated), `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian.
- [x] 4.2 Full checks: `python3 selftest.py` in a scratch venv with `.[web,pdf,labels]` (0 failed), `openspec validate add-flow-patterns --strict`, specs validate; HANDOFF.md current.

## Workflow follow-up

- Archive the change and sync the spec; merge `feat/flow-patterns` into `main` and push when the owner asks.
