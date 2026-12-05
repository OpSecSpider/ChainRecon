# Handoff — add-flow-patterns

Branch `feat/flow-patterns` off main 34ce07c, not pushed. One commit per task.

Done: 1.1, 1.2, 2.1, 2.2, 2.3, 2.4, 4.1, 4.2. selftest 2365/0 (sections 277–282), validate --strict.

- `patterns.py`: pure `detect`, `of_address` (profile), `of_graph` (trace), `line`/`notes`/`as_json`/`by_address`/`finding`.
- Trace gets rows through `chains.recording()` (context variable filled by `chains.flows`): no extra read.
- Reference cases re-accepted: bybit-2025, dmm-2024, ronin-2022 gained pattern lines and findings.
- Browser check 2026-12-02 on DMM 1B6rJRfj… (btc, depth 2): banner, status count, tooltips; saved file has no patterns; no console errors.

3.1 and 3.2 (IBM AML-Data benchmark) moved out by the owner on 2026-12-02: archived and merged without them. Follow-up change: owner downloads HI-Small from Kaggle (login), then pin the format from the file (design decision 8) and write `tools/aml_patterns_benchmark.py`; no parser against a guess.
