# Handoff — add-trace-dead-ends

Phase-4 item 4.17 of the archived change `2026-11-19-add-open-attribution-sources`. Branch `feat/trace-dead-ends` (off `main` 6265904), not merged. `main` has moved on since (b5ff163, docs/resource-limits): merge, not fast-forward.

## State (2026-11-19)

All tasks done, one commit per step: proposal 7a2fc1d; 1.1 8a09f44; 1.2 9d15d8f; 2.1 e8c6f47; 2.2 21b8f71; 3.1 8ec8b2e; 3.2 94c71ae; 4.1 c3ecde7; 4.2 in the commit that adds this file. `openspec validate add-trace-dead-ends --strict` passes; selftest **574 passed, 0 failed** (scratch venv with `.[web,pdf,labels]`; the project `.venv` lacks PyYAML).

- Detector: `deadend.detect(address, txs)` (pure, sources in the module docstring: BOLT 3 funding/commitment, eigenwallet `swap-core/src/bitcoin.rs`), `deadend.of(address, chain, direction)`, `deadend.line`, `TITLES`, `REASONS`.
- Fetcher: `bitcoin.dead_end`, `bitcoin.lightning_channels` (mempool.space `/api/v1/lightning/channels/txids`, ≤150 txids, skipped offline, failure → `bitcoin.WARNINGS`).
- Store: `user_version` 9, table `deadends(chain, address, method, confidence)` — per address, not row columns (design.md decision 6: the row A→X is shared by A and X).
- Trace/graph: `trace.deadend_finding`; graph node keeps its address id with `terminal`, `deadend`, `confidence`, `kind: heuristic`, `txids`; export and web colours per method.
- Case files: section "Where the trail leaves the chain" (MD/HTML), JSON findings; `investigate` headline.

## Not done / next

- The `xmr-swap` fixture is synthetic: no BTC→XMR swap txid could be confirmed from a public source (design.md decision 7). Worth replacing with a real lock spend if one turns up.
- Not recognised by design: private (unannounced) open channels, Taproot channels, Litecoin/Dogecoin, swaps through instant-exchange services.
- Not run against a real `~/.chainrecon` store or live mempool.space Lightning index beyond fixture fetching.
- Archived 2026-11-19 at the owner's request: `openspec/specs/trace-dead-ends/spec.md` created (5 requirements); merged into `main` the same day.
