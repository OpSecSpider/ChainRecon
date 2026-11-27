# Proposal

## Why

Etherscan returns at most 1,000 rows per account-list call, whatever `offset` asks. Checked live on 2026-11-27 with `offset=10000`, `page=1`:

- `txlist` returned 1,000 rows for the Tornado Cash router, both proxies and all four ETH pools, and for Binance 14 (`0x28c6…1d60`).
- `tokentx` returned 1,000 rows for Binance 14.
- `txlistinternal` returned only 125 rows for Binance 14, which is probably that wallet's whole internal list. The cap is not confirmed for this list, but nothing suggests it is different.

ChainRecon assumes 10,000 rows per page (`etherscan.MAX_OFFSET = 10_000`). `chains._evm_list` treats a page as full only when it holds `min(--limit, 10,000)` rows. With the default `--limit 1000` this happens to work. With a larger limit it fails without any warning:

- **Newest-first reads stop after one page and look complete.** `poisoning --limit 5000` or `verify --limit 5000` on a busy wallet asks for 5,000 rows and gets 1,000. The 1,000-row page is not "full", so no older page is read and the history is marked `complete`. The analysis then runs on a fifth of what the user asked for and says nothing.
- **Oldest-first reads return the first 1,000 rows, not the first `--limit`.** `_oldest` reads one page from the start of the history.
- **Stored records are wrong too.** A history saved this way is marked complete in `transfers.sqlite`, so later reads within 24 hours trust it.
- **The spec repeats the assumption.** The `evm-history` spec says "pages of `--limit` rows (at most 10,000 per page)".

The reference-case stubs page with `min(limit, etherscan.MAX_OFFSET)`. So they model the same wrong page size, and selftest cannot catch the bug.

This was found while building `add-tornado-linking` (task 1.1), whose sync already uses 1,000-row pages for its own reads.

## What Changes

- **The page is 1,000 rows.** `etherscan.MAX_OFFSET` becomes 1,000, with the date it was checked. Every account-list request asks for at most 1,000 rows, and a page of 1,000 rows counts as full.
- **Newest-first reads page until the limit.** `_evm_list` keeps reading older pages while the last page was full and fewer than `--limit` counting rows have been read, within `--history-pages`. This is the existing rule, now with the true page size. `--limit 5000` with the default 5 pages reads up to 5,000 rows. A larger limit is cut at the page cap, and the history is marked cut and says so, as a dust-heavy history already does.
- **Oldest-first reads page forward.** `_oldest` reads up to `ceil(limit / 1000)` pages from the start, within `--history-pages`, using the `startblock` cursor and whole blocks. The first `--limit` transfers really are the first ones.
- **Old records are not trusted.** A stored EVM history read with `--limit` above 1,000 under the old rule cannot be told apart from a complete one. Records are not migrated. The change notes that a read with `--fresh` repairs one. Stored histories expire after 24 hours anyway.
- **Stubs follow Etherscan.** The reference-case stubs and selftest stubs return at most 1,000 rows a call. A selftest check fails if an Etherscan list ever asks for more than 1,000.

Not in scope: Tron, Solana, TON and Bitcoin paging (their own APIs and caps), raising `--history-pages`, the Tornado Cash sync (it already pages by 1,000; when both changes are merged, `tornado.TXLIST_PAGE` should use `etherscan.MAX_OFFSET`).

Affected: CLI `poisoning --limit`, `verify --limit` and every command that reads EVM history through `chains.transfers` with a limit above 1,000 (none does by default); `transfers.sqlite` `fetched` records written from now on. Output files: none change with the default limit. The reference cases use the default and should replay unchanged (task 2.2 checks).

**Network, keys, dependencies, files:** no new host, key, dependency or file. A read with `--limit` above 1,000 now makes up to `ceil(limit / 1000)` requests per list instead of one, within `--history-pages`.

**Caps:** unchanged. `--history-pages` (default 5, at most 20) bounds pages per list and address, so `--limit` above `1000 × pages` is cut at the cap and reported as cut. One page holds at most 1,000 rows in memory, as before with the default.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: "History is read in pages" and "Token history is read in pages" say pages of at most 1,000 rows and gain a scenario for a limit above one page. A new requirement, "The start of a history is read in pages", covers oldest-first reads; "A nearly full page is not the end of a list" covers pages Etherscan returns a few rows short (found in the live check, design decision 5).

## Impact

- Code: `fetchers/etherscan.py` (`MAX_OFFSET`), `chains.py` (`_evm_list` page size, `_oldest` forward paging), `tools/reference_cases.py` (stub page size follows the constant), `selftest.py`.
- Docs: `openspec/docs/architecture.md` (Reference cases: the stubs' page; the EVM paging note), `README.md` if it states the page size, `ЛОКАЛЬНІ-ЗМІНИ.md`.
