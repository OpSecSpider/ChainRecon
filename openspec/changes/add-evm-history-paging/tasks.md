# Tasks

## 1. Reader

- [x] 1.1 Move the dust table to `spam.py` (`spam.DUST`, `spam.dust_threshold`), keep `analysis.DUST` / `analysis.dust_threshold` as re-exports (decision 2). Verify: `python3 selftest.py` unchanged (timeline, sources, poisoning sections pass); `grep -n "DUST" src/chainrecon/analysis.py` shows the re-export only.
- [x] 1.2 `fetchers/etherscan.py`: `get_txs` / `get_internal_txs` take keyword `endblock: Optional[int] = None` (and `startblock`, for 2.2); `offset` clamped to 10,000; page 1 parameters byte-identical to today so the HTTP cache keys of existing reads stay valid (decision 3). Verify: selftest with stubbed `requests.get` checks the query of page 1 equals today's and page 2 carries `endblock`.
- [x] 1.3 `chains._evm_native`: page each list newest first while the page was full and counting rows < `limit`, up to `chains.HISTORY_PAGES`; block cursor with de-duplication; return rows plus the `History` record (`pages, rows, dust, oldest_ts, oldest_block, newest_block, cut, complete`) (decisions 2, 3, 5). Verify: selftest "Bybit shape" (40 × 10,000 ETH older than 982 dust rows → `flows` lists all 40, two `txlist` calls, not cut), "endless dust" (stops at 5 calls per list, cut with `pages=5, rows=5000, dust=5000`), "busy wallet" (one call, not cut), "same full page ignoring `endblock`" (ends by de-duplication, cut), existing sections 23 and 27 still pass.

## 2. Store and modes

- [x] 2.1 `store.py`: `fetched` gains `newest_block, oldest_block, pages, cut, dust, oldest_ts` (added when missing, store version 10); `save` takes the `History` record; `history(chain, address, asset)` reads it; `complete` from the record, not `len(rows) < limit` (decision 8). Verify: selftest opens a store created without the columns (old records still load, no cut note), round-trips a cut record.
- [x] 2.2 `chains.transfers`: fresh record → stored rows; stale with `newest_block` → incremental read from `startblock = newest_block` keeping stored rows; `--fresh` → full re-read replacing the record; `--offline` → stored rows and cut only; `chains.history_cut(address, chain, asset_key)` (decision 8). Verify: selftest with a temp store and dead network for offline (same rows, same cut, zero calls), an aged record (first call has `startblock = newest_block`, result holds old and new rows), `FORCE_FRESH` (first call has no `startblock`).

## 3. Caps and output

- [x] 3.1 `cli._main`: global `--history-pages` (default 5, `min=1`, `max=20`) sets `chains.HISTORY_PAGES`; `webapp` `/api/trace` and `/api/report` read `pages`, 400 JSON outside 1–20 (decision 4). Verify: selftest `CliRunner` with `--history-pages 0` / `21` exits non-zero naming 1–20; Flask test client `/api/trace?pages=50` → 400 with `error`; `pages=7` reaches the reader.
- [x] 3.2 `trace._expand` cut line; `build_graph` node `history_cut` and top-level `history_cut`; web graph note and banner (escaped); `export.render` node attribute (decision 5). Verify: selftest tree text contains "history cut: read 5 pages (5000 transactions, 5000 of them dust)", graph JSON fields, GEXF/CSV carry the attribute; no cut note for the Bybit-shape address.
- [ ] 3.3 `report.build`: "History cut" list in MD/HTML/JSON case files (`report`, `investigate`, `/api/report`) (decision 5). Verify: selftest report JSON lists the cut address with pages/rows/dust/oldest date; a run without a cut has no such section.

## 4. Checks and docs

- [ ] 4.1 `openspec/docs/architecture.md` ("Resource limits": `--history-pages` default 5, max 20, cut reporting; store columns), CLI help text, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the option, its bounds and the cut note.
- [ ] 4.2 Full checks: `python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-evm-history-paging --strict`; HANDOFF.md in the change folder. Verify: both pass.

## Workflow follow-up

- Archive the change (`/opsx:archive`) and sync the spec; merge `feat/evm-history-dust` into `main` when the owner asks.
- After both this change and add-reference-cases are in `main`: consider widening the Bybit reference-case window past 2025-02-21 and re-freezing it with paging.
- Follow-up change: the same paging and counting for ERC-20 histories (`tokentx`).
