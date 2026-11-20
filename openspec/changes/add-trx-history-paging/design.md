# Design

## Context

`tron._native(address, limit, oldest)` reads `/v1/accounts/{address}/transactions` with `tron._pages` (200 items a request, `meta.fingerprint` cursor) until it holds `limit` **items** of any type, then keeps `TransferContract` items with a positive amount as rows `{from, to, value, timestamp, hash, symbol: "TRX"}` (addresses converted from hex to base58). `chains.transfers` stores them under asset key "" with `complete = len(rows) < limit` and no `History`; `history_cut` returns None for native Tron.

`add-trc20-history-paging` (in `main`) gave `chains._tron_token` a paging loop (requests per page `ceil(limit/200)`, cap `history_pages()`, cut on a full last request or a cursor that does not move), `History` storage for Tron with NULL blocks, and `history_cut` for Tron token keys. `add-evm-history-paging` gave the native counting rule `_counts(row, me, threshold)` and `spam.dust_threshold("tron") = 5.0`.

TronGrid's `/transactions` endpoint takes `limit` (≤ 200), `fingerprint`, `order_by`, `min_timestamp`, `max_timestamp`, `only_from`, `only_to`, `only_confirmed`; it has no filter by contract type. Items carry `txID`, `block_timestamp` (ms), `raw_data.contract[0].type` and `.parameter.value` (`owner_address`, `to_address`, `amount` in sun, hex addresses).

## Goals / Non-Goals

**Goals:**
- `trace --chain tron` of a wallet whose newest thousands of transactions are USDT calls and TRX dust reads its older real TRX transfers within a bounded request budget.
- A cut native Tron history is said to be cut wherever a cut EVM native history is.
- Native Tron records are reused within 24 h and read offline with their cut.

**Non-Goals:**
- Oldest-first native reads (`funder`, `transfers(oldest_first=True)`): unchanged, they read the first `limit` items as today.
- Incremental extension of a stale record by `min_timestamp` (read again from the top, as for TRC-20).
- TRX moved by internal transactions of contracts (not in `/transactions` items as `TransferContract`).
- A server-side type filter (TronGrid has none); `only_from`/`only_to` would split one history into two reads and lose nothing but cost double.

## Decisions

1. **Options considered.**
   - *(a) Raise the item limit* — a fixed larger read wastes requests on ordinary wallets and still stops silently.
   - *(b) Two reads, `only_from` and `only_to`* — the address's own sends come first, but dust and contract calls still fill the incoming read, and every read costs twice.
   - **Chosen: (c) count TRX rows and page while they are too few**, as for EVM native and TRC-20.

2. **Fetcher.** New `tron.native_page(address, *, fingerprint=None, size=PAGE) -> (items, next_fingerprint)`: one request; without `fingerprint` the parameters equal today's first newest-first request (`{"limit": 200}`), so HTTP cache keys stay valid. `tron.trx_row(item)` builds a row (None for any other contract type, a zero or unreadable amount). `_native` (used by `transfers`, including `oldest=True`) is built on `trx_row`; its results are unchanged.

3. **Shared loop.** `chains._tron_read(fetch, limit, *, key, build, counts) -> (rows, History)` holds the loop `_tron_token` has today: `per = ceil(limit / 200)` requests per history page; stop on a short request or no cursor (complete), when counting rows reach `limit` (not cut), on a full request with nothing new (cut), or after `history_pages() × per` requests with a full last request (cut). `build(item)` returns a row or None; items that give None are counted in `History.calls`. `_tron_token` keeps its behaviour on top of it (section 88 unchanged): for it None means an Approval or a filtered contract, and its `calls` is not reported (decision 6).

4. **Native reader.** `chains._tron_native(address, limit) -> (rows, History)` with `fetch = tron.native_page`, `key = txID` (or the item's timestamp, owner, to and amount when it has none), `build = trx_row`, `counts = _counts(row, address, spam.dust_threshold("tron"))` — the sender compared with the address as given (base58 is case-sensitive; rows are base58check from `hex_to_base58`).

5. **What the numbers mean for native Tron.** `History.rows` = TronGrid transactions read (every type), `History.dust` = those that do not count (TRX rows below 5 TRX not sent by the address, and transactions that moved no TRX), `History.calls` = transactions that moved no TRX, `History.oldest_ts` = the date of the oldest transaction read (a cut read may hold no TRX row at all). So "read 5 pages (5000 transactions, …)" matches the 5 × 1000 items TronGrid gave. For EVM and TRC-20 `calls` stays 0.

6. **Wording.** `cut_summary` carries `calls`; `cut_words` names the not-counting part "dust or contract calls" when `calls > 0` and the history is native, otherwise as today. The note holds only ChainRecon's numbers and dates.

7. **Store.** Store version 11 adds `fetched.calls` (INTEGER, NULL in older records) to `HISTORY_COLUMNS`. `transfers` saves and remembers the native Tron `History` (`_READS`, `store.save(history=)`); `complete` comes from the read (short last request). `history_cut` answers for every Tron asset key. `--offline` returns stored rows and the stored cut with no request; `--fresh` re-reads and replaces. A stale record is read again from the top.

8. **Caps and budget.** Per address: at most `history_pages() × ceil(limit/200)` requests (default 5 × 5 = 25) and `history_pages() × limit` items read; rows kept are a subset. Today's read is `ceil(limit/200)` requests; more only when the first page is full and fewer than `limit` TRX rows count. Requests go through `fetchers.http` (throttle, retries, cache).

9. **Selftest (stubbed `tron._get`, no network, temp store).**
   - *Fetcher*: first request `{"limit": 200}`; cursor returned; `trx_row` for a TransferContract, None for TriggerSmartContract and zero amount; `transfers(..., oldest=True)` unchanged.
   - *USDT-heavy wallet with dust*: 30 real outflows of 1,000 TRX, older than 2,000 USDT calls and 1,000 transfers of 0.000001 TRX from a look-alike → recipients read, not cut, 16 requests.
   - *Endless*: every request full of fresh contract calls → 25 requests, cut 5 pages / 5000 / 5000, calls 5000; note says "dust or contract calls".
   - *Busy wallet*: 1000 counting TRX rows in the first 5 requests → 5 requests, not cut.
   - *Store and outputs*: cut stored (calls kept), offline tree line with no request, graph node `history_cut`, report JSON/Markdown, `--fresh` re-reads; TRC-20 and EVM wording unchanged.

## Risks / Trade-offs

- [Up to 5× today's TronGrid requests for a wallet full of contract calls] → bounded by `--history-pages`; only when pages hold few counting TRX rows; throttled.
- [Store rows count is transactions read, not TRX rows] → the `fetched.rows` column is informational ("what the read covered", as for an EVM increment).
- [`funder` still reads the first `limit` items] → a wallet's first TRX funding is normally among its first transactions; listed as non-goal.

## Migration Plan

Store version 11 adds `fetched.calls`; older records keep NULL and behave as before until re-read. No data is deleted.

## Open Questions

None.
