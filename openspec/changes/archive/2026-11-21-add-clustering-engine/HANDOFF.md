# HANDOFF — add-clustering-engine (phase-4 item 4.6)

Branch `feat/clustering` off main 8ff82d7. One commit per task (find them by message, "add-clustering-engine N.N"). Not archived, not merged, not pushed.

## State

- `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys): 1224 passed, 0 failed (main baseline 1162; new sections 138–142; existing CoinJoin cluster checks in section 64 unchanged and passing on the new engine).
- `openspec validate add-clustering-engine --strict`: valid; `openspec validate --specs --strict`: 16 passed.
- New spec `address-clusters`; modified `coinjoin-detection` (CoinJoins skipped in every member's history, count for the whole cluster).
- Owner approved the proposal's defaults on 2026-11-21 ("Так, починай").

## What was built

- `store.py`: tables `clusters`, `cluster_members`; `cluster_id_of`, `cluster_load`, `cluster_create`, `cluster_write`, `cluster_absorb` (merge, distances along the path through the join — an upper bound), `cluster_delete`, `cluster_list`; `stats()` counts, `clear()` deletes.
- `fetchers/bitcoin.py`: `co_inputs(address, chain, max_txs)` → links per transaction with `wide` (≥ 20 distinct inputs), `coinjoin` (Bitcoin only), `cut`; `CLUSTER_DEPTH` 500 / doge 200; the old one-hop `cluster()` uses it.
- `cluster.py`: `check_caps`, `grow` (breadth-first, closest then most links; service members and the seed rule; 2,000 probable-service stop; merge on meet; rate-limit/explorer error stop keeps what was read; a new cluster whose seed cannot be read is deleted), `_status` (stop codes and text, `complete`), `_confidence`, `stored`, `result`, `with_labels`.
- CLI: `cluster` UTXO path (`--max-addresses`, `--max-reads`, `--show`, `--json`), `store clusters`, `store info` line; `render.cluster_report`.
- Web: `/api/cluster` (grow=0 stored / grow=1 one run of at most 5 reads; members paged 200; `offline`, `can_grow`, `labelled`); Overview card `clusterHtml` / `bindCluster`.

## Deviations from the proposal (in the specs and design now)

- Web growth reads at most 5 histories a request, not the CLI default 25: live, a busy member's 500-transaction history took ~77 s from mempool.space (20 pages), so 25 reads would hold a request for half an hour.
- The CLI does not validate the address itself (as before; the explorer rejects it, and nothing is stored); `/api/cluster` validates and answers 400.
- `store clusters`, not `cluster list` (a `cluster` argument would read "list" as an address).
- Merged distances are the length of the path through the join, not recomputed shortest paths (links between members are not stored).

## Checked by hand (live, 2026-11-21, network: mempool.space only)

- DMM seed 1B6rJRfj… and two of its split addresses: no co-spends — clusters of one, complete, ~11 s each.
- A short-history address 3Q1ZPP3G…: 6 addresses, 6 reads, 55 s, `high`, complete.
- A busy address bc1prgca5m…: 4 reads in 3 min → "stopped at 500 addresses", 3 histories cut. Second run `--max-addresses 2000 --max-reads 5`: 872 addresses, 9 read (5 this run, none of the first 4 again), 388 s. `--offline cluster` on another member (bc1pcd82…) showed the same stored cluster with "offline — stored cluster only".
- Web side panel (offline server, port 8765): the stored 500-address cluster shows size, `high`, "incomplete: stopped at 500 addresses; …", as-of time, and no grow button offline.

## Known limits / later

- Speed is the explorer's: 25 default reads on busy members can take ~30 min in the CLI (progress line; Ctrl-C keeps what was read).
- Links and CoinJoin counts can be slightly over-counted across runs (a transaction seen from two members in different runs counts twice); membership is unaffected.
- Not in this change: change-address heuristic, clusters in step graph / case files / exports (4.7), cluster risk exposure, custodial mixer seeds (4.14).
