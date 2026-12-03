# HANDOFF — add-bipartite-stack-patterns

Branch `feat/bipartite-stack-patterns` off main 7d00106. Proposal written 2026-12-02; `openspec validate --strict` passes, specs 32/32.

Owner said "Так, починай" 2026-12-02.

Done: 1.1 bipartite (`patterns._bipartite`, `_core`, `_blocks`; selftest section 283; selftest 2379/0 without keys); 1.2 stack (`_block_results` pairs chosen blocks, `_stack`; section 284; selftest 2385/0); 2.1 trace/case/web (section 285; scatter-gathers wholly inside a stack folded into it, design decision 2; docstrings list seven shapes; browser-checked on a fixture server — banner lists the stack with confidence high, middle nodes' tooltips carry `stack`; selftest 2399/0).

3.1 docs done (README table of seven, roadmap line, architecture, ЛОКАЛЬНІ-ЗМІНИ).

Next: 3.2 full checks; one commit per task, selftest in a scratch venv with `.[web,pdf,labels]`.

Open questions for the owner: none blocking. Thresholds (3 × 3, 2 links each, 24 h; stack ≥ 3 middle, ≤ 24 h lag, ≥ half the value) are ours, like those of add-flow-patterns.
