# Proposal

## Why

`add-trc20-history-paging` and `add-trx-history-paging` page Tron histories back past spam, dust and contract calls, up to `--history-pages` pages (by default 25 TronGrid requests per address and asset). The stored record is current for 24 h; after that it is read again **from the top**. A wallet watched in a case (`watch run`, `case refresh`, a second `trace` the next day) therefore pays the whole paged read every day, although only the transactions since the last read are new, and a wallet whose history was cut at the cap loses the stored older part the next time the newest part fills the cap again. EVM histories already avoid this: a stale record with a newest block is extended from that block on (`startblock`), and the stored rows are kept.

## What Changes

- **Record the newest time.** Every paged Tron read (native and TRC-20) records the timestamp of the newest TronGrid item it read, in a new `fetched.newest_ts` column (store version 12).
- **Extend stale Tron records by time.** When a stored Tron record is stale and has `newest_ts`, ChainRecon reads only items from the second after it on (TronGrid `min_timestamp`), following the cursor until a request is short — whatever counts — up to `--history-pages` pages, and joins them with the stored rows. Confirmed transfers are final, so stored rows are kept.
- **What the joined record says.** When the increment reached the stored part, the stored start (pages, oldest date, cut, complete) still holds; transactions, dust and contract calls add up. When the increment was itself cut, there is a gap below it: the record describes the increment and is cut, as on EVM.
- Records without `newest_ts` (written before this change) are read again from the top once. `--fresh` reads from the top and replaces the record; `--offline` is unchanged.
- Not in scope (design.md): oldest-first native reads (`funder`), the Bybit reference-case window.

Affected: CLI `trace`/`report`/`investigate`/`watch run`/`case refresh` on Tron (native and `--asset`); web `/api/trace`, `/api/report`. No new network host (api.trongrid.io only, fewer requests on repeat reads), no new API key, no new dependency. Store: one new `fetched` column (`newest_ts`), store version 12.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `tron-native-history`: a stale native TRX record is extended by time instead of read again.
- `tron-token-history`: a stale TRC-20 record is extended by time instead of read again.

## Impact

- Code: `fetchers/tron.py` (`native_page`, `token_page` take `min_timestamp`), `chains.py` (`History.newest_ts`; `_tron_read` takes `since` and records the newest item; `_tron_native`/`_tron_token` pass it; `_extend` joins Tron increments; `transfers` uses a stale Tron record), `store.py` (column `newest_ts`, version 12), `selftest.py`.
- Docs: `openspec/docs/architecture.md` (Resource limits), `ЛОКАЛЬНІ-ЗМІНИ.md`.
