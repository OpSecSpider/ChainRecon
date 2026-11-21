# Tasks

## 1. Engine and storage

- [x] 1.1 `store.py`: tables `clusters` and `cluster_members` (design decision 5), load by member, write per read, merge, `stats()` counts, `clear()` deletes them. Verify: selftest — create, reload, merge two clusters (distances recomputed, counts added), clear.
- [x] 1.2 `fetchers/bitcoin.py`: one function giving, for one address, its co-input links per transaction (inputs, wide flag, CoinJoin flag), used by the old one-hop `cluster()` too. Verify: selftest — existing coinjoin-detection cluster checks unchanged.
- [x] 1.3 `src/chainrecon/cluster.py`: breadth-first growth (decision 1), caps and stop reasons (decision 2), services not expanded and the 2,000 stop (decision 3), confidence (decision 4), incremental and `--fresh` (decision 5), `--offline` and rate-limit stop (decision 6). Verify: selftest with stubbed `raw_txs` — two hops; endless supply stops at 25 reads and at `--max-addresses`; exchange member not expanded; 35-input link gives `medium`; ltc `medium`; second run reads only unread members; merge; 429 on the 7th read keeps six; offline makes no request; a 10,000-member cluster stays under the documented memory structure.

## 2. Output

- [x] 2.1 CLI: `cluster` UTXO path with `--max-addresses`, `--max-reads`, `--show`, `--json`, caps above the maximum refused; `store clusters`; `store info` count; `render.cluster_report` (decision 7). Verify: selftest — report text for complete and incomplete clusters, JSON shape, hostile label escaped; EVM `cluster` output unchanged.
- [x] 2.2 Web: `/api/cluster` (stored, grow once with defaults, paging 200, 400 for non-UTXO and invalid address, caps not raisable) and the side panel Overview line with *Find cluster* / *Grow*. Verify: selftest — route JSON and paging; panel template escapes a hostile label; by hand in the web UI offline on a stored cluster.

## 3. Checks and docs

- [x] 3.1 Live check (network, owner's machine): cluster of one known Bitcoin address of a reference case (`dmm-2024`) and of a small personal-wallet-like address; reads, requests, time, size, confidence, stop reason; a second run grows; `--offline` shows it. Verify: numbers in HANDOFF.md.
- [x] 3.2 Docs: `openspec/docs/architecture.md` (cluster module, tables, caps under Resource limits), `README.md` (`cluster`: transitive, caps, confidence, what a cluster claims, PayJoin caveat), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the caps, the stop reasons and that a cluster is never a label.
- [x] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-clustering-engine --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/clustering` into `main` when the owner asks.
- Later: change-address heuristic as a second method; clusters in the step graph panel and case files (4.7); exposure of a cluster to risky members; custodial mixer seeds expanded as clusters (4.14).
