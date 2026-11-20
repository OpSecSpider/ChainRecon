# Proposal

## Why

`add-trc20-history-paging` made TRC-20 histories on Tron page back past poisoning spam, but native TRX histories still stop after `--limit` raw TronGrid items. `tron.transfers` reads `/v1/accounts/{address}/transactions`, which lists **every** transaction type, and keeps only `TransferContract` items. On a typical scam or victim wallet most items are USDT transfers (`TriggerSmartContract`), votes, freezes or 0.000001 TRX dust from look-alike addresses, so `trace --chain tron` (native) reads 1000 items, keeps a handful of TRX rows, misses the real TRX outflows older than them and does not say the history was cut. The same read feeds `trace`, `funder` (newest part), `watch`, case refreshes and `report` on Tron.

## What Changes

- **Paging.** The native Tron read follows TronGrid's cursor in pages of `--limit` items (`ceil(--limit / 200)` requests). Another page is read only while the last request was full and fewer than `--limit` TRX rows count, up to `--history-pages` pages — the cap and meaning used on EVM and for TRC-20.
- **What counts** is the EVM native rule: a TRX row counts toward `--limit` when the address sent it, or when it moves at least the Tron dust threshold (5 TRX). Smaller TRX transfers are returned and stored but do not count. Transactions that move no TRX (contract calls such as USDT transfers, votes, freezes) give no row and do not count.
- **Reaching the cap is reported** like any cut history: the trace tree line, `history_cut` on graph nodes and the top-level list, the web banner, exports, case files and the report. Its numbers are TronGrid transactions read; when some of them moved no TRX the note says "N of them dust or contract calls".
- **Caching.** The read's record (pages, transactions, not-counting ones, contract calls, oldest date, cut) is saved with the rows under asset key ""; blocks stay NULL. `--offline` gives stored rows and the stored cut; `--fresh` re-reads. A stale record is read again from the top.
- Not in scope (design.md): oldest-first native reads (`funder`), incremental Tron reads by `min_timestamp`, TRX moved by internal transactions.

Affected: CLI `trace`/`report`/`investigate`/`watch run`/`case refresh` on Tron without `--asset`; web `/api/trace`, `/api/report`. No new network host (api.trongrid.io only, possibly more requests), no new API key, no new dependency. Store: one new `fetched` column (`calls`), store version 11.

## Capabilities

### New Capabilities
- `tron-native-history`: how ChainRecon reads native TRX histories past dust and contract calls, caps the read and reports and stores a cut.

### Modified Capabilities
None (`tron-token-history` stays about TRC-20; the cut wording and outputs are shared code).

## Impact

- Code: `fetchers/tron.py` (`native_page`, `trx_row`, `transfers` built on them), `chains.py` (`_tron_native` returns `(rows, History)` through a paging loop shared with `_tron_token`; `History.calls`; `transfers` saves and remembers it; `history_cut` answers for native Tron; `cut_words` wording when calls were read), `store.py` (column `calls`, version 11), `selftest.py`.
- Docs: `openspec/docs/architecture.md` (Resource limits), `ЛОКАЛЬНІ-ЗМІНИ.md`.
