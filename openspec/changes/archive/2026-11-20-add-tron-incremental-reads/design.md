# Design

## Context

`chains.transfers` serves a fresh stored record (≤ 24 h, `store.is_fresh`) from the store. Otherwise, on EVM, a stored record with `newest_block` is extended: `_evm_native`/`_evm_token` read with `since=newest_block` (every page passes `startblock`; the list goes on until a page is short, whatever counts, and is cut only at the page cap), and `_extend` joins the increment with the stored rows of the same asset key.

On Tron, `_tron_native` and `_tron_token` read through `_tron_read(fetch, limit, *, key, build, counts)`: TronGrid cursor (`fingerprint`), 200 items a request, `ceil(limit/200)` requests a page, cap `history_pages()` pages; stop when counting rows reach `limit`; cut on a full last request at the cap or a cursor that does not move. Their `History` has no blocks (TronGrid items carry `block_timestamp` in ms but no block number on the TRC-20 endpoint), so `transfers` never finds a Tron `prior` and reads stale records again from the top.

TronGrid's `/v1/accounts/{address}/transactions` and `/transactions/trc20` both take `min_timestamp` and `max_timestamp` (ms) next to `limit`, `fingerprint` and (TRC-20) `contract_address`; results stay newest first. Tron blocks are 3 s apart and all items of a block share its `block_timestamp`.

## Goals / Non-Goals

**Goals:**
- A stale Tron record is extended with only what is newer, in as few requests as the new items need.
- A cut stored history keeps its older part when the newest part is extended without a gap.
- The joined record's numbers (pages, transactions, dust, calls, oldest date, cut) stay true.

**Non-Goals:**
- Oldest-first reads (`funder`): not stored, unchanged.
- Reading older than a stored cut (continuing below `oldest_ts`): `--fresh` with a higher `--history-pages` does it, as on EVM.
- The Bybit reference-case window (a separate change).

## Decisions

1. **Options considered.**
   - *(a) Use the newest stored row's timestamp* — no schema change, but a native record's newest item is often a contract call that gives no row, so the increment would read those calls again and count them twice.
   - *(b) Store the newest item's timestamp in `newest_block`* — the column would mean different things on different chains.
   - **Chosen: (c) a new `fetched.newest_ts` column**, the timestamp (seconds) of the newest TronGrid item read, row or not.

2. **Boundary.** The increment asks `min_timestamp = (newest_ts + 1) × 1000`. Every item of the newest stored block has a timestamp in that second, and the next block is at least 3 s later, so nothing is read twice and nothing is skipped; the counts can be summed. Rows are still de-duplicated against the stored ones by `store._row_id`, which also covers a TronGrid that ignores `min_timestamp`.

3. **Fetchers.** `tron.native_page` and `tron.token_page` take `min_timestamp: Optional[int] = None` (ms), sent only when set, so a plain read's first request is unchanged and HTTP cache keys stay valid.

4. **Loop.** `_tron_read(..., since=None)` passes `since` to `fetch(cursor, since)` callers through the lambdas in `_tron_native`/`_tron_token`. With `since` the read does not stop when counting rows reach `limit`: it goes on until a request is short (the stored part is reached), and is cut only at the page cap or a cursor that does not move — as `_evm_list` with `since`. Every read returns `newest_item_ts` (seconds), the newest `block_timestamp` of any item read; `History.newest_ts` carries it. An increment with no new item (one empty request) keeps the prior `newest_ts`.

5. **Join (`_extend`).** For an increment that reached the stored part:
   - TRC-20 (asset key a contract or `*`): as on EVM — the stored start (pages, cut, complete) holds, rows and dust are recomputed from the joined rows with the token counting rule, oldest date from the rows.
   - Native Tron (asset key ""): rows do not stand for every transaction (contract calls give none), so counts add up: `rows` (transactions) = prior + increment, `dust` = prior + increment, `calls` = prior + increment; `pages`, `oldest_ts`, `cut`, `complete` from the prior record.
   - Both: `newest_ts` = the larger of the two.
   For an increment that was itself cut, the record is the increment's (its pages, transactions, dust, calls, oldest date), cut and not complete, as on EVM.

6. **When a record is extended.** In `transfers`, for Tron without `--fresh`/`--offline`, a stale stored record with `newest_ts` is extended; without it (records from before this change, or never read) the read starts from the top. Fresh records are served from the store as before.

7. **Store.** Version 12 adds `newest_ts` (INTEGER) to `HISTORY_COLUMNS`; older records keep NULL. EVM records store NULL there (they have `newest_block`).

8. **Caps and budget.** An increment costs `ceil(new items / 200)` requests, at most `history_pages() × ceil(limit/200)` (default 25) — never more than a read from the top.

9. **Selftest (stubbed `tron._get`, no network, temp store).**
   - *Fetchers*: `min_timestamp` sent only when given; the first plain request is unchanged.
   - *Native increment*: a stored read (30 TRX rows and contract calls, newest at T) made stale, 40 new items → one request with `min_timestamp = (T+1)·1000`; joined rows hold old and new; transactions, dust and calls summed; pages, oldest date and cut kept; `newest_ts` moves up.
   - *Cut stored native record kept*: a stored cut record extended by a short increment stays cut with its old numbers plus the increment.
   - *Gap*: an endless increment → 25 requests, the record is the increment's and cut.
   - *TRC-20 increment*: USDT record extended; dust recomputed; `contract_address` and `min_timestamp` both sent.
   - *Old record without `newest_ts`*, `--fresh`, `--offline`: read from the top / no request, as before.

## Risks / Trade-offs

- [TronGrid ignores `min_timestamp`] → rows de-duplicated against the store; the read stops by the usual rules; counts may then be summed twice, bounded by one read.
- [Unconfirmed items in the newest read] → TronGrid lists confirmed and unconfirmed items; an unconfirmed item that later fails stays stored, as today with a full read within 24 h.
- [Increments add up over many days without a cut] → the record grows with the wallet's history, as on EVM; `--fresh` resets it.

## Migration Plan

Store version 12 adds `fetched.newest_ts`; older Tron records keep NULL and are read once from the top when stale. No data is deleted.
