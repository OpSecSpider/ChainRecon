# Tasks

## 1. Reading block events

- [x] 1.1 `config.py` RPC host; `ibc.py`: `block_search` by recipient and sender (desc, 100 per page, 5 pages), `block_results` for new heights (cap 100, 2 req/s), parse of end-block `transfer` events into rows with kind by module account, row ids and `block:<height>` hashes (decisions 1–3). Verify: selftest with recorded answers — block 8796368 gives a 1000 XRP `gov-deposit` row from the governance module to 0x1552…bf39; block 3611758 gives no row (`poa`); a failing `block_results` gives no row and is not stored.
- [x] 1.2 `store.py` v28: `cosmos_blocks`, `cosmos_block_reads`; full search each run, `block_results` only for heights not stored, `--offline` from the store (decision 4, 7). Verify: selftest — second run asks the search again and no `block_results` for stored heights; a block missing from one answer but stored stays; offline does not contact the RPC; upgrade from v27 keeps every row and drops the XRPL EVM fetch records.

- [x] 1.3 Found in the live check: both hosts answer from two nodes of different depth. `fetchers/cosmos.py` `_paged` for tx and block searches (probe totals, ask short pages again), per-query totals kept in `cosmos_reads`, a full tx read when the stored total plus the new entries fall short (decision 8). Verify: selftest with two fake nodes — the larger total wins, a short page is asked again, an incremental read with a short stored total reads in full, a cut query keeps no total.

## 2. Into the history

- [x] 2.1 Note by block read state in `verify` and trace, `NOT_PAYMENTS` for block rows with a module kind, block link in step trace and page (decisions 3, 5, 6). Verify: selftest — `read` gives no pending note, `cut` names the unread blocks, `failed` keeps the pending count and names cosmos-rpc.xrplevm.org.

## 3. Checks and docs

- [x] 3.1 Live check: `verify 0x1552ff9a8b8edc6017c52cff94845e63e0f5bf39 --chain xrplevm` before and after; the refunds of 1000 and 500 XRP are rows and the pending note is gone. `verify` on 0xD255…f3af and 0xD2F6…0e14 still CONSISTENT. Verify: numbers in HANDOFF.md.
- [x] 3.2 Docs: `README.md` (Cosmos-side section, roadmap line), `openspec/docs/architecture.md` (host, store v28), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: host, limits and what stays unread named.
- [x] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-xrpl-evm-block-payouts --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
