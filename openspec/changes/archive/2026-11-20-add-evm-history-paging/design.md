# Design

## Context

`chains._evm_native(address, chain, limit)` calls `etherscan.get_txs` and `etherscan.get_internal_txs` once each with `page=1, offset=limit, sort=desc` (whole block range), normalises the rows and returns them all. `chains.transfers` stores the result in `transfers.sqlite` with `complete = len(rows) < limit` (rows of both lists together, so a full `txlist` plus a short internal list can still be "complete"). `chains.flows` aggregates `transfers(...)` per counterparty; `trace._expand` / `build_graph` follow the top `--branching` of those. Dust is filtered only later, by callers that know `analysis.DUST`; the reader itself has no idea which rows matter.

Etherscan's `txlist`/`txlistinternal` cannot filter by direction or value. Paging by `page=N` is limited to `page × offset ≤ 10,000`; paging by block range (`endblock`) is not. `fetchers/bitcoin.raw_txs` already pages back through a cursor for the same reason (dust pushing real transactions out of the window).

The add-reference-cases change (branch `feat/reference-cases`, not in `main`) replays frozen Etherscan answers by replacing `etherscan.get_txs` / `get_internal_txs` with readers of a case folder; selftest has several such stubs with the signature `(address, chain="eth", limit=1000, sort="desc")`.

## Goals / Non-Goals

**Goals:**
- An EVM theft address's outgoing transfers are read and traced even after thousands of later incoming dust transfers, within a stated request budget.
- A history cut by the budget is said to be cut, in the terminal, the web graph and case files, live and offline.
- Stored histories are reused for 24 h and then extended from the newest stored block, not re-read.

**Non-Goals:**
- A date-range option (`--since/--until`) on `trace` (decision 6).
- ERC-20 histories (`tokentx`) — the same problem; a follow-up change reuses the reader built here.
- Tron, TON and Solana paging; Bitcoin already pages.
- The oldest-first read (`funder`, `transfers(oldest_first=True)`): the start of a history is what dust arrives after, so one ascending page still holds the first funding.
- Reading a whole history of an exchange or contract: the cap stays.

## Decisions

1. **Options considered.**
   - *(a) More pages up to a cap* — follows the Bitcoin precedent and reads what is really there. Alone it spends pages on every busy address, including exchange wallets whose first page already has 1000 meaningful rows.
   - *(b) Skip dust before applying the limit* — Etherscan cannot filter by value, so this can only be done locally; alone it changes nothing (the page still holds 1000 rows, of which 18 count). Combined with (a) it decides *when* to read another page.
   - *(c) Read outgoing transfers separately* — not possible: neither `txlist` nor `txlistinternal` takes a direction. (An outgoing-only list would need a node or a paid indexer; out of scope, no new host.)
   - *(d) A date-range option* — useful to an investigator who knows the date, but a default `trace` would still miss the payouts and still not say so. Rejected for this change (decision 6).
   - **Chosen: (a)+(b)** — page while the page was full and fewer than `--limit` rows *count*, up to `--history-pages`.

2. **What counts.** A normalised row counts when `from == address` (anything the address itself did, whatever the value — an exploiter's 0.0001 ETH test send matters), or `value ≥ dust_threshold(chain)`. Failed calls (`isError=1`) and zero-value internal rows are dropped as today; zero-value normal calls are returned but do not count. The dust table moves from `analysis.py` to `spam.py` (`spam.DUST`, `spam.dust_threshold`) so `chains` can use it without an import cycle; `analysis.DUST` / `analysis.dust_threshold` stay as re-exports. All rows read, counted or not, are returned and stored, so `poisoning`, `timeline` (`dust_skipped`) and `assess` see the same data as before.

3. **Paging by block cursor.** Page 1 is exactly today's call (`get_txs(address, chain, limit=limit, sort="desc")`). If it returned `limit` rows, page k+1 calls `get_txs(..., limit=limit, sort="desc", endblock=<lowest blockNumber of page k>)`. The boundary block is read again; rows are de-duplicated by `(hash, from, to, value, traceId)` for internal rows and `hash` for normal rows. A page that adds no new row ends the list (this also ends a page whose whole content is one block holding ≥ `limit` rows: reported as cut). `get_txs` / `get_internal_txs` gain a keyword `endblock: Optional[int] = None`; only pages ≥ 2 pass it, so stubs with the old signature keep working for histories that fit one page. `offset` stays `limit`, clamped to 10,000 (Etherscan's maximum). Rows without `blockNumber` cannot be paged past: the list ends there and, if the page was full, is cut.

4. **Caps and the request budget.** `--history-pages` is a global option in `cli._main` (beside `--fresh`/`--offline`), stored in `chains.HISTORY_PAGES` (default 5, accepted 1–20; Typer `min=1, max=20`). The web routes `/api/trace` and `/api/report` read `pages`, validate 1–20 (else 400 `{"error": ...}`) and set it for the request. Per address the worst case is 2 × pages requests (10 by default; at 0.22 s pacing ≈ 2.2 s). A default `trace` (`--depth 3 --branching 3`, ≤ 40 addresses) costs at most 400 requests, but only addresses whose first page is full *and* mostly dust page at all; addresses with < `limit` rows or with `limit` counting rows on page 1 cost what they cost today. Ten pages of 1000 rows on Etherscan's free plan (100k calls/day) is well inside the quota.

5. **Reporting a cut.** `_evm_native` returns the rows and a `History` record `{pages, rows, dust, oldest_ts, oldest_block, newest_block, cut, complete}` (both lists combined; `cut` if either list stopped at the cap with a full last page, `complete` if both lists ended on a short page). `chains.transfers` keeps its return type (a list) and saves the record with the rows; `chains.history_cut(address, chain, asset_key="")` reads it back from `fetched` (so it works offline and for any caller). `trace._expand` adds, before the outflows, a yellow line "↳ history cut: read 5 pages (5000 transactions, 4982 of them dust) back to 2025-02-22 — older transfers not read; raise --history-pages" (numbers and dates only, formatted by ChainRecon; no chain text). `build_graph` sets `nodes[key]["history_cut"]` and appends to a top-level `graph["history_cut"]`; the web graph shows the note on the node (escaped like other node notes) and a banner above the graph. `report.build` adds a "History cut" list to the case file (MD/HTML/JSON) and the tree text already carries the line. `export.render` (GEXF/GraphML/CSV) adds a `history_cut` node attribute (pages/rows/dust) so a cut node is visible in Gephi/Maltego.

6. **No date range now.** A `--until` option would need `getblocknobytime` (one more Etherscan action, same host) and answers a narrower question ("what happened before X"). Paging past dust makes the default trace right without the user knowing the date; a date option can come later on top of the same cursor (it is just a starting `endblock`). The reference-cases tool already does its window by block range for freezing, independently.

7. **Compatibility with reference-case replay and selftest stubs.** Stubs that ignore `endblock` return the same rows for page 2, which de-duplication turns into "no new row" → the list ends; a stub that returns < `limit` rows is a short page → complete. So the frozen Bybit case replays unchanged; widening its window is a separate step after both changes are in `main`. New selftest stubs accept `endblock` to exercise paging.

8. **Caching.** Table `fetched` in `transfers.sqlite` gains `newest_block INTEGER, oldest_block INTEGER, pages INTEGER, cut INTEGER, dust INTEGER, oldest_ts INTEGER` (store version 10, added with `ALTER TABLE ... ADD COLUMN` when missing; `dust` and `oldest_ts` let an offline run print the same cut note as a live read; old records have NULLs and are treated as "no block info → read from scratch when stale", as today). Rows go to the existing `transfers` table (`INSERT OR REPLACE`, ids unchanged).
   - *Fresh (< 24 h, `store.DEFAULT_MAX_AGE`)*: rows from `store.load`, cut from `fetched` — no request.
   - *Stale, record has `newest_block`*: incremental read — pages newest first with `startblock = newest_block` (boundary block re-read, de-duplicated) until a page reaches below it or is short, bounded by the same cap; stored rows are kept. `newest_block` moves up; `oldest_block`, `cut` stay unless the incremental read itself was cut (more than `pages × limit` new rows since the last read), in which case the record is cut at the gap and says so: it then describes the increment (its pages, rows, dust, oldest block and date, so the note's date is where the gap begins) while the stored rows from before the gap stay. An incremental read does not stop when `--limit` rows count: it goes on until a page is short (the stored part reached) or the cap, since stopping earlier would leave a gap.
   - *`--fresh`*: HTTP cache bypassed (`http.FRESH`), read from the newest block down to the cap, record replaced (rows already stored stay in `transfers`, they are facts).
   - *`--offline`*: stored rows and stored cut only; never a request. A record without block info shows no cut note (nothing known).
   - The HTTP cache (`cache.sqlite`, one hour) keys on the request parameters, `endblock` included, so pages cache separately.

9. **Memory.** The largest structure is one address's rows: at most `2 × pages × limit` dicts (default 10,000; maximum 2 × 20 × 10,000 = 400,000 only if a user raises both `--limit` and `--history-pages` to their maxima). Rows are normalised page by page and raw pages are dropped after normalisation; the de-duplication set holds keys, not rows.

10. **Selftest (stubbed fetchers, no network, `chains.USE_STORE` toggled per check, store pointed at a temp file).**
   - *Bybit shape*: a stub `get_txs` built from a synthetic history — 40 outgoing 10,000 ETH rows in blocks 100–139 and 982 incoming 0.0001 ETH rows in blocks 200–1181 — serving pages by `endblock` and `offset`; `get_internal_txs` empty. Check that `chains.flows(seed, "eth", 50)` lists all 40 recipients, that `trace.build_graph` with branching 3 has three of them as children, and that `chains.history_cut` is empty; and that the stub was called twice (one extra page).
   - *Endless dust*: a stub that always returns a full page of fresh dust below `endblock`. Check the reader stops at exactly `HISTORY_PAGES` calls per list, `history_cut` reports `pages=5, rows=5000, dust=5000`, the tree text contains "history cut", the graph node and top-level list carry it, and the report JSON lists it.
   - *Busy wallet*: a full first page of 1000 counting rows → one call, not cut.
   - *Old stubs*: stubs without `endblock` that return short pages (existing sections 23 and 27) keep passing, since page 2 is only requested after a full page (decision 3). A new stub that accepts but ignores `endblock` and always returns the same full page ends after page 2 by de-duplication and is marked cut — the reference-case replay situation.
   - *Cap bounds*: `CliRunner` with `--history-pages 0` and `21` exits non-zero naming 1–20; Flask test client `/api/trace?pages=50` → 400 JSON.
   - *Store*: after a cut read, `chains.OFFLINE = True` with a dead network stub gives the same rows and the same cut; a record aged > 24 h triggers a read whose first call has `startblock = newest_block`; `--fresh` (`FORCE_FRESH`) re-reads from the top.
   - *Dust counted, not hidden*: `analysis.timeline` on the Bybit-shape address reports `dust_skipped = 982`.

## Risks / Trade-offs

- [More requests and slower traces for spammed addresses] → only addresses with a full, mostly-dust first page pay; the default cap bounds it to 10 requests per address, and the store makes repeats free for 24 h.
- [Five pages may not be enough for the most-spammed addresses (the Bybit root had tens of thousands of dust rows by late 2025)] → the cut is reported with the dates and the option to raise; the max of 20 pages × 10,000 rows covers 200,000 rows per list for an investigator who asks for it.
- [Dust thresholds are a judgement] → the same table that `timeline` and `sources` already use; an address's own sends always count, so the threshold only ever affects incoming rows.
- [Counting by `from == address` lets a spammer who controls nothing of the address add nothing] → correct by design: only the address's own key can produce such rows.
- [An incoming large transfer from a spammer counts] → it is not dust and is money; it should count.
- [Incremental extension trusts old rows] → confirmed EVM transfers are final; reorgs deeper than the 24 h window are not a concern for this tool, and `--fresh` re-reads.
- [Reference-case replays could change once both changes are in `main`] → decision 7: they do not, because their stubs return short pages or end by de-duplication; any change shows up as a snapshot diff to review.

## Migration Plan

`transfers.sqlite` gets the four `fetched` columns on first open; existing records keep working (NULLs = no block info, read from scratch when stale, no cut note). No user action. Rollback: older versions ignore the extra columns.

## Open Questions

- Should `--history-pages` also apply to ERC-20 histories once that follow-up exists, or get its own option? Proposed: the same option.
