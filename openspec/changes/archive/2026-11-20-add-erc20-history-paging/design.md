# Design

## Context

`chains._evm_token(address, chain, contract, limit)` calls `etherscan.get_token_txs(address, chain, limit=limit)` once — `tokentx`, `page=1, offset=limit, sort=desc`, whole block range, every token — and keeps the rows whose `contractAddress` equals `contract` (all rows when `contract` is None). `chains.transfers` stores them under asset key `contract` or `*` with `complete = len(rows) < limit`; `token_holdings` calls `_evm_token` directly, without the store.

`add-evm-history-paging` (in `main`) built the paging for native lists: `_evm_list(fetch, …)` pages by block cursor while a page is full and fewer than `limit` rows count, up to `history_pages()`; `History` describes the read; `fetched` (store version 10) keeps `newest_block, oldest_block, pages, cut, dust, oldest_ts` per `(chain, address, asset)`; `_extend` joins an incremental read with stored rows; `history_cut(address, chain, asset_key)` and `_READS` answer for native reads only (`asset_key` must be empty); `trace.history_cut` and `report` skip token traces.

Etherscan `tokentx` takes `contractaddress`, `startblock`, `endblock`, `page`, `offset`, `sort`; rows carry `blockNumber`, `hash`, `from`, `to`, `value`, `contractAddress`, `tokenSymbol`, `tokenName`, `tokenDecimal`, but no log index.

## Goals / Non-Goals

**Goals:**
- A token trace (`--asset usdt`) of a poisoned address reads its real transfers older than thousands of zero-value and fake-token rows, within the same request budget as native history.
- A cut token history is said to be cut wherever a cut native history is.
- Token records are reused, extended and read offline exactly as native ones.

**Non-Goals:**
- TRC-20 (Tron), SPL (Solana), jettons (TON): other APIs and cursors; follow-up.
- Oldest-first token reads (no caller needs them).
- NFTs (`tokennfttx`, `token1155tx`).
- Splitting `--history-pages` into native and token options.

## Decisions

1. **Options considered.**
   - *(a) Server-side contract filter only* — removes fake tokens from a one-token read, but zero-value transfers of the real contract (the poisoning pattern on USDT) still fill the page, and all-token reads gain nothing.
   - *(b) Paging only* — reads past spam, but spends pages on fake tokens that a filter would never have returned.
   - **Chosen: (a)+(b)** — `contractaddress` on one-token reads, then the native paging rules with token counting.

2. **Fetcher.** `get_token_txs(address, chain="eth", limit=1000, sort="desc", *, contract=None, startblock=None, endblock=None)` goes through `_history("tokentx", …)` with an optional `contractaddress`. Without `contract` and block bounds the query is byte-identical to today's, so cached all-token reads stay valid; a one-token read is a new query (new HTTP cache key) — accepted, the store answers repeats for 24 h. Old stubs with `(address, chain, limit)` keep working for all-token reads whose first page is short (page 2 is the only call with `endblock`); one-token reads always pass `contract`, so selftest stubs are updated.

3. **What counts.** A token row counts when `value > 0` and `spam.verdict(chain, contract, symbol, name)` is None, and either `from == address` or `value ≥ spam.dust_threshold(chain, asset)` where `asset` is the known entry for that contract (`assets.tokens_for`), or None (threshold 0) for an unknown token. So: zero-value transfers and fake tokens never count — not even with `from == address`, which is what poisoning looks like on chain (anyone may call `transferFrom(victim, lookalike, 0)` on USDT, and a fake token emits whatever `Transfer` events it likes); the address's own real sends count whatever the amount; a stablecoin under 1 unit received does not; any positive amount of a real or unknown-but-unflagged token does. All rows are still returned and stored. (Native rows keep their rule: an own send counts at any value — a native transaction from the address is signed by it.)

4. **One reader.** `_evm_list` takes a row builder and a key function instead of the `internal` flag: native (`_evm_row`, `_tx_key`) and token (`_token_row`, key `(hash, contract, from, to, value)`). A transaction moving the same amount of the same token between the same addresses twice collapses to one row, as the store's content id already does. `_evm_token` returns `(rows, History)` built like `_evm_native`'s (one list).

5. **Caps and budget.** `history_pages()` bounds the token list (default 5, 1–20). Per address and asset: at most N requests and N × `limit` rows (default 5000; maximum 20 × 10,000 = 200,000, the largest structure in memory). A default `trace --asset usdt` (≤ 40 addresses) costs at most 200 requests, only for addresses whose first page is full and mostly spam.

6. **Reporting a cut.** `_READS` is keyed by `(chain, address, asset_key)`; `history_cut(address, chain, asset_key)` answers for token keys too, from `_READS` first, then the store. `cut_summary` / `cut_note` take a `token` flag: the note reads "history cut: read 5 pages (5000 token transfers, 4990 of them dust or fake tokens) back to <date> — older transfers not read; raise --history-pages" — numbers and dates only, no token name or symbol from the chain. `trace.history_cut(address, chain, asset)` passes the asset key; graph, web banner, exports and case files then carry it with no other change. `report` drops its native-only gate. `tokens` (the holdings command; `profile` shows no holdings) prints one line when its holdings (an all-token read) were cut.

7. **Caching.** Token reads save their `History` with the rows under their asset key (`contract` lower-cased, or `*`), in the version-10 columns of `fetched`; no migration. A stale record with `newest_block` is extended: `_extend` loads stored rows of the same asset key, and the incremental read passes `startblock`. `--offline` returns stored rows and `history_cut` reads the stored record with no request; `--fresh` re-reads from the top and replaces it. Records saved before this change have NULL blocks: read from scratch when stale, no cut note. `token_holdings` goes through `transfers(asset=*)`, so holdings reuse the store like every other all-token read (today they always fetch).

8. **Untrusted text.** Token symbols and names are attacker-controlled; they are used only to decide junk (`spam.verdict`) and never enter the cut note, graph `history_cut` or case-file "History cut" entries.

9. **Selftest (stubbed `get_token_txs`, no network, temp store).**
   - *Poisoned USDT*: 30 real USDT outflows (10,000 USDT) in blocks 100–129, then 2,500 zero-value USDT `transferFrom` rows and 1,500 fake "USDT" token rows in blocks 200–4199, served by `contract`/`endblock`/`offset`. `trace --asset usdt`: one-token read sends `contractaddress`, reads 3 pages (2,500 zero-value rows), lists the recipients, no cut. All-token read (`poisoning`): reads up to 5 pages; fake tokens and zero-value rows are returned (poisoning still flags them) and counted as dust.
   - *Endless spam*: always a full page of fresh zero-value rows → 5 calls, cut with `pages=5, rows=5000, dust=5000`; tree, graph node, top-level list, export attribute and report JSON carry it; the note contains no symbol text.
   - *Busy token wallet*: full first page of counting rows → one call, not cut.
   - *Old stub*: a stub without keywords serving a short all-token page still works; the reference-case replay is unchanged.
   - *Store*: offline after a cut token read → same rows and cut, zero calls; aged record → first call has `startblock = newest_block` and the result holds old and new rows; `FORCE_FRESH` → no `startblock`.
   - *Holdings*: `token_holdings` after a cut all-token read; `tokens` prints the cut line.

## Risks / Trade-offs

- [One-token reads get a new HTTP cache key] → first read after the upgrade goes to the network once; the store covers repeats.
- [An unknown real token below any sensible amount counts] → threshold 0 for unknown tokens: the reader cannot price them; counting too much only stops paging earlier, and the cut note is not involved.
- [A fake token with an innocent name counts] → it is not marked junk by `spam.verdict`; it uses a counting slot but is still traced like any token, as today.
- [More requests for poisoned addresses] → bounded by `--history-pages`, only when the first page is full and mostly spam.

## Migration Plan

None: version-10 columns already exist; older token records have NULLs and behave as before until re-read.

## Open Questions

None.
