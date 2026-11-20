# Design

## Context

`tron._pages(path, limit)` follows TronGrid's `meta.fingerprint` cursor, 200 items per request (`PAGE`), until it holds `limit` items or a page is short. `tron.token_transfers(address, limit)` reads `/v1/accounts/{address}/transactions/trc20` that way, drops `Approval` events and builds rows `{from, to, value, timestamp, hash, symbol, name, contract}` — addresses in base58 as TronGrid gives them, `contract` lower-cased. `chains._tron_token` then keeps one contract's rows. `chains.transfers` stores them under asset key `contract` (lower-cased) or `*`, with `complete = len(rows) < limit` and no `History`.

`add-erc20-history-paging` (in `main`) gave ERC-20 reads: `_token_counter(address, chain)` (decision 3 there), `History`, `_READS[(chain, address, asset_key)]`, `history_cut(address, chain, asset_key)` (EVM only), `cut_summary(rec, token=)`, `cut_note`, and the cut outputs in trace, graph, web, exports, case files and `tokens`.

TronGrid's TRC-20 endpoint takes `limit` (≤ 200), `fingerprint`, `contract_address`, `min_timestamp`, `max_timestamp`, `order_by`, `only_from`, `only_to`; rows carry `transaction_id`, `block_timestamp` (ms), `from`, `to`, `value`, `type`, `token_info` (`address`, `symbol`, `name`, `decimals`), no block number and no log index.

## Goals / Non-Goals

**Goals:**
- `trace --asset usdt` of a poisoned Tron address reads its real USDT transfers older than thousands of spam rows, within a bounded request budget.
- A cut TRC-20 history is said to be cut wherever a cut ERC-20 history is.
- Tron token records are reused within 24 h and read offline with their cut.

**Non-Goals:**
- Native TRX past dust (`/transactions` lists every contract type; separate follow-up).
- Incremental extension of a stale Tron record by `min_timestamp` (stale records are read again from the top, as today).
- SPL (Solana) and jettons (TON).
- Oldest-first token reads.

## Decisions

1. **Options considered.**
   - *(a) Server-side contract filter only* — drops fake tokens from one-token reads, but zero-value and sub-dollar USDT from look-alike addresses still fill the read.
   - *(b) Paging only* — reads past spam but spends requests on fake tokens a filter would never return.
   - **Chosen: (a)+(b)**, as for ERC-20.

2. **Fetcher.** New `tron.token_page(address, *, contract=None, fingerprint=None, size=PAGE) -> (items, next_fingerprint)`: one request; `contract_address` only when `contract` is set — the base58 contract **as written in `assets.py`** (base58 is case-sensitive; the lower-cased asset key is never sent). Without `contract` and `fingerprint` the parameters equal today's first request, so HTTP cache keys of all-token reads stay valid. `tron.trc20_row(item)` builds a row (None for `Approval` and unreadable amounts); `token_transfers(address, limit)` keeps its behaviour on top of both (selftest section 15 unchanged).

3. **Reader.** `chains._tron_token(address, contract, limit) -> (rows, History)` loops `token_page`: a history page is `per = ceil(limit / 200)` requests; it stops when a request is short or has no fingerprint (complete), when counting rows reach `limit` (not cut), or after `history_pages() × per` requests with the last one full (cut). `History.pages = ceil(requests / per)`. Rows are de-duplicated by `(transaction_id, contract, from, to, value)`; a full request with nothing new ends the read as cut (a cursor that does not move). The one-token result is checked again against the contract (a stub or a server that ignores `contract_address`).

4. **What counts.** `_token_counter(address, chain)` unchanged in rule; it compares the sender with `norm_addr(address, chain)` (Tron addresses are case-sensitive and rows keep TronGrid's spelling; EVM rows are lower-cased, so EVM behaviour is unchanged). Known contracts come from `assets.tokens_for("tron")` lower-cased, matching row `contract`.

5. **Caps and budget.** Per address and asset: at most `history_pages() × ceil(limit / 200)` requests (default 5 × 5 = 25) and `history_pages() × limit` rows in memory (max 20 × 10,000). Today's read is `ceil(limit / 200)` requests; more are made only when the first page is full and most of it does not count. TronGrid requests go through `fetchers.http` (throttle, retries, cache) as now.

6. **Reporting a cut.** `transfers` remembers the Tron `History` in `_READS` and saves it; `history_cut` answers for Tron as for EVM (`_READS` first, then the store). The rest (trace tree, graph, web banner, exports, case files, `tokens`) already goes through `history_cut` / `cut_summary(token=True)`; the wording is the ERC-20 one. The record has no blocks, so `oldest_block` is None and the date comes from `oldest_ts`.

7. **Caching.** Tron token reads save their `History` with the rows (version-10 columns, blocks NULL); `complete` comes from the read (short last request), not `len(rows) < limit`. `--offline` returns stored rows and `history_cut` reads the stored record with no request; `--fresh` re-reads and replaces it. A stale record is not extended (no `newest_block`): it is read again from the top and replaced.

8. **Untrusted text.** Token symbols and names from TronGrid are used only by `spam.verdict` and never enter the cut note, graph `history_cut` or case-file entries.

9. **Selftest (stubbed `tron._get`, no network, temp store).**
   - *Poisoned USDT on Tron*: 30 real USDT outflows of 10,000 USDT, older than 2,000 zero-value / 0.01 USDT rows from look-alikes and 1,000 fake "USDT" rows, served by `contract_address`/`fingerprint`. `trace --asset usdt`: requests carry `contract_address` = the real base58 contract, recipients listed, no cut.
   - *Endless spam*: every request full of fresh zero-value rows → 25 requests, cut `pages=5, rows=5000, dust=5000`; tree line, graph node, report JSON; no symbol text in the note.
   - *Busy wallet*: 1000 counting rows in the first 5 requests → 5 requests, not cut.
   - *All-token read*: first request has no `contract_address` and equals today's; fake and zero-value rows returned.
   - *Store*: offline after a cut read → same rows and cut, zero requests; `FORCE_FRESH` re-reads.
   - *Holdings*: `tokens` prints the cut line for a cut Tron all-token read.

## Risks / Trade-offs

- [Up to 5× today's TronGrid requests for a spammed address] → bounded by `--history-pages`; only when pages are mostly spam; throttled by `fetchers.http`.
- [One-token reads get a new HTTP cache key] → one network read after the upgrade; the store answers repeats.
- [Stale Tron records re-read from the top] → as today; incremental reads are a follow-up.
- [`_READS` keys lower-case the address] → two base58 addresses differing only in case would share a key; base58check makes such a pair practically impossible.

## Migration Plan

None: the version-10 columns exist; older Tron token records have NULL history and behave as before until re-read.

## Open Questions

None.
