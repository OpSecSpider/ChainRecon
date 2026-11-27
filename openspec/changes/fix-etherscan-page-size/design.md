# Design

## Context

- `fetchers/etherscan.py`: `MAX_OFFSET = 10_000`; `_history()` sends `offset = min(limit, MAX_OFFSET)`.
- `chains._evm_list()`: `page_size = min(limit, etherscan.MAX_OFFSET)`; `full = len(raw) >= page_size`. A page that is not full ends the list as `complete`. Older pages are read with `endblock` = the lowest block of the last page; the boundary block comes again and is de-duplicated by key.
- `chains._oldest` path (`oldest_first`): one `txlist` and one `txlistinternal` call with `sort=asc` and `limit`, `hist.pages = 1`.
- `tools/reference_cases.py` stubs return `kept[:min(limit, MAX_OFFSET)]`. `tools/refresh_reference_cases.py` already reads 1,000 rows a page.
- Live (2026-11-27): `txlist` and `tokentx` give 1,000 rows for `offset=10000`.

## Goals / Non-Goals

**Goals:**
- A page of 1,000 rows is full, so paging goes on.
- `--limit` above 1,000 reads up to that many rows, within the page cap.
- Stubs and tests model the real page size.

**Non-Goals:**
- Non-EVM chains.
- Migrating stored records.
- Changing the default limit or page cap.

## Decisions

### 1. One constant, 1,000

`MAX_OFFSET = 1_000`, with a comment naming the 2026-11-27 check. `_history()` keeps sending `min(limit, MAX_OFFSET)`. `_evm_list` keeps `page_size = min(limit, MAX_OFFSET)`. No other code changes for newest-first reads. The page-continuation rule in the spec is unchanged; only the page size changes.

Alternative considered: keep asking 10,000 and treat "exactly 1,000 rows" as full. Rejected: it depends on a number that is not ours, and asking for 10,000 suggests the request can return that.

### 2. Oldest-first pages forward

`_oldest` reads with `sort=asc`, `startblock` = the highest block of the last page, until `limit` rows or `history_pages()` pages or a short page. The highest block's rows are dropped from a full page and read again from the next one, so no block is split. That is the rule `tornado.log_pages` and the reference-case freezer use. A page of 1,000 rows all in one block cannot be paged and ends the read as cut. `hist.pages` is the number read, and `hist.cut` is set when the page cap stops it before `limit` or before a short page.

### 3. Records written before

A `fetched` record from a read with `limit > 1000` under the old rule says complete but may hold only 1,000 rows. ChainRecon does not store the limit a record was read with, so such records cannot be found. Every record is fresh for 24 hours and is read again after that. The change log says to use `--fresh` for an address analysed with a large `--limit` in the last day. No migration.

### 4. Tests catch the page size

The reference-case stubs already use `etherscan.MAX_OFFSET`, so they follow the constant. A new selftest section adds:
- a stub that fails if a request's `offset` is above 1,000;
- an address with 2,500 stored-in-stub rows, read with `--limit 2500` newest first (3 pages, complete) and oldest first (3 pages, the first 2,500);
- the same with `--history-pages 2` (2,000 rows, cut, reported).

## Risks / Trade-offs

- **More requests for large limits.** One request per 1,000 rows instead of one per read. This is the true cost; the page cap bounds it.
- **Etherscan may change the cap again.** The constant and its date make that a one-line change, and the selftest stub states the assumption.
