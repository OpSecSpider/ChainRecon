# Tasks

## 1. Detector

- [x] 1.1 `patterns.py`: `bipartite` with `graph=True` — 24-hour windows, services removed and counted, (2,2)-core pruning, components with ≥ 3 per side, both-side addresses dropped, overlap dedupe, confidence, step budget (design decisions 1, 3, 4); `RULES`, `line`, `heuristics.METHODS`. Verify: selftest section — 3 × 3 complete block found `medium`; 4 × 4 with two missing edges found `low`; fan-out next to fan-in not a block; scatter-gather not a block; block spread over 30 hours not found; block through a labelled exchange not found and counted; symbols not mixed; step limit sets `cut`.
- [x] 1.2 `stack` (decisions 2, 5): two blocks through ≥ 3 shared middle addresses within 24 hours and ≥ half the value, reported instead of the two bipartites; `high` when the middle is exclusive. Verify: selftest — stack found and its two bipartites not listed; second layer 30 hours late gives two bipartites; second layer moving a third of the value gives two bipartites; exclusive middle gives `high`.

## 2. Where it shows

- [x] 2.1 Trace, case and web text: `trace` / `/api/trace` (both directions) and `case patterns` / `case export` / `report` show the new shapes through the existing helpers; docstrings and help text that list five shapes list seven; `patterns` export attribute and web tooltips checked. Verify: selftest — trace over stubbed rows with a block among drawn addresses lists it, drawing and risk unchanged, offline makes no request; case export of a stored step graph with a stack; GraphML attribute `bipartite`/`stack`; page checked in the browser on a stored fixture.

## 3. Docs and checks

- [x] 3.1 README (pattern table with seven rows, roadmap line: bipartite and stack done, `random` not planned), `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian.
- [x] 3.2 Full checks: `python3 selftest.py` in a scratch venv with `.[web,pdf,labels]` (0 failed), `openspec validate add-bipartite-stack-patterns --strict`, specs validate; HANDOFF.md current.

## Workflow follow-up

- Archive the change and sync the spec; write the spec Purpose with seven shapes; merge `feat/bipartite-stack-patterns` into `main` and push when the owner asks.
