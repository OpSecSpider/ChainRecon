# Design

## Context

`tools/refresh_reference_cases.py` freezes an Ethereum case by walking its trace live with `reference_cases.replayed(fetch=…)`: every address the trace reads is fetched once by `eth_fetcher`, which asks Etherscan `txlist` and `txlistinternal` for the window's block range, one page of `ITEM_CAP = 1000` rows, and records the address as truncated when the page is full. `reference_cases.replayed` then answers `etherscan.get_txs` / `get_internal_txs` from the frozen rows, newest first, cut at `limit`.

Since `add-evm-history-paging`, `chains._evm_paged` asks page 1 as before and page k+1 with `endblock` = the lowest block of page k (the boundary block comes back and is de-duplicated), until a page is short, enough non-dust rows count, or `--history-pages` (default 5) is reached. The replay stubs do not accept `endblock`, so a frozen list longer than one page cannot be replayed.

Probe 2026-11-20 (Etherscan, 2025-02-21 … 2025-03-03): seed `0x4766…86E2` — `txlist` page of 1000 is full, 982 of them dust; 1 internal transfer. Two of the 10,000 ETH wallets (`0x51E9…135D`, `0x140c…C3E3`): about 210 `txlist` rows each, about 100 outgoing transfers of ≥ 1 ETH summing to about 10,000 ETH, no internal transfers.

## Goals / Non-Goals

**Goals:**
- The Bybit case covers the theft and the emptying of the 10,000 ETH wallets, and its replay shows the payouts although dust fills the newest page.
- A frozen history is replayed through the same paging code that reads Etherscan live.
- The freeze stays bounded and reports every cap it reaches.

**Non-Goals:**
- ERC-20 legs (stETH, mETH, cmETH swapped by the exploiter): the replay still answers `get_token_txs` with nothing, as for the other cases.
- The trail after 2025-03-03 (THORChain, eXch, OTC): beyond what the case's window checks.
- Ronin and DMM: unchanged; they are refrozen only if the owner asks.

## Decisions

1. **Window end 2025-03-03.** Elliptic states the last of the ~50 wallets was emptied on 3 March, so the window ends where the source describes the trail (requirement "Reference cases are cited and bounded"). Considered: 2025-02-24 (smaller, but stops while most wallets still hold their ETH) and an open end (no source bounds it).

2. **Paging in the refresh tool.** `eth_fetcher` reads each list newest first with `startblock` = window start, `endblock` = window end for page 1 and the lowest block of page k for page k+1. The rows of that lowest block are dropped from page k and taken whole from page k+1, so nothing is read twice and two equal internal transfers of one transaction stay two (de-duplicating by hash + from + to + value would merge them). The list ends at a short page; it is truncated when 5 pages were full, or when a full page is all one block or has a row without `blockNumber` (the cursor cannot move), and the cut page is kept whole. `ITEM_CAP` becomes the per-page size; `PAGE_CAP = 5` matches the `--history-pages` default so a case never needs more pages than a default live trace reads. Considered: Etherscan `page=2…` offsets (capped at 10,000 rows by Etherscan and not what ChainRecon does) and freezing only non-dust rows (would hide exactly what the case is meant to check).

3. **Replay stubs page like Etherscan.** `get_txs` / `get_internal_txs` take `startblock` and `endblock` (both inclusive, on `blockNumber`), sort by block then time, and return at most `min(limit, etherscan.MAX_OFFSET)` rows — the page size the live request asks; a smaller stub page would look short to `_evm_paged` and end the list early. Rows without `blockNumber` (none in the shipped fixtures; `ETH_KEEP` keeps it) are kept by time only. Existing cases keep their output: their lists fit on one page.

4. **Trace parameters unchanged.** Direction out, depth 3, branching 3: seed → its 3 largest payees (10,000 ETH wallets) → their 3 largest payees → theirs, at most 40 addresses. If the freeze passes the 3 MB budget, the tool already refuses to write; then branching drops to 2 and the owner is told. Considered: depth 4 (more hops past the window's end of the sources).

5. **Facts.** Kept: `fan-out` (≥ 40 payouts of 9,000–11,000 ETH, Elliptic) and `reaches-any` (FBI PSA 250226 list). They now hold only if the replay pages past the dust, so the case checks `add-evm-history-paging`. A new fact is added only when a cited source states it and the replay shows it (candidate: a 10,000 ETH wallet passes its ETH on in many smaller transfers before 3 March, Elliptic), using the existing fact kinds; no new fact kind in this change.

6. **Accepting.** The new `expected.json` is written with `--expect` and its tree is shown to the owner before the commit, as in `add-reference-cases`. The refresh tool never writes the API key (existing check).

7. **Checksummed addresses and the store (found in 2.2).** Replaying `bybit-2025` again with `--offline` gave only the seed: `store.load` matches `from_addr`/`to_addr` exactly, rows are stored lowercase, and the seed is checksummed. Online, the second read of the seed missed the store, went the incremental way (`since` = newest block) and `_extend` found no stored rows either, so the record was rewritten with one row. The fix is in `chains.transfers` (EVM address lowercased before any store call, like TON's `norm_addr`) and `history_cut`; `store.py` is unchanged. Considered: `lower()` in the SQL (slower on every read, and the fetch record key would still differ) and lowercasing seeds in `case.json` (hides the bug for cases only). Old records under a checksummed key are simply not found and read again once. Selftest section 106; section 74 now replays `bybit-2025` with `--offline` too.

## Risks / Trade-offs

- [Fixture size grows (seed ≈ 1,000+ rows, ~40 addresses)] → 3 MB budget is enforced by the tool; decision 4 fallback.
- [Etherscan returns a different dust count later] → the freeze is the record; `truncated` and notes say what was cut.
- [Replay sorts differently from Etherscan on equal blocks] → rows of one block are de-duplicated by key across pages in `_evm_paged`, so order inside a block does not change what is read.
