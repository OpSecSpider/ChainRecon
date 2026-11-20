# Proposal

## Why

The reference case `bybit-2025` covers only 2025-02-21, the day of the theft (owner decision 2026-11-19 in `add-reference-cases`). From 2025-02-22 the exploiter's main wallet received 982 dust transfers, and ChainRecon then read one Etherscan page of 1000 rows, so the 40 payouts of 10,000 ETH fell out of the trace. `add-evm-history-paging` (merged 2026-11-20) now pages EVM histories back past dust, but the case cannot show it:

- `tools/refresh_reference_cases.py` still freezes one page of at most 1000 rows per list. Inside 2025-02-21 … 2025-03-03 the seed alone has more than 1000 `txlist` rows (checked 2026-11-20: a single page returns 1000, 982 of them dust), so a wider freeze would be cut at the seed.
- The replay stubs `get_txs` / `get_internal_txs` take no `startblock` / `endblock`, so a frozen history longer than one page would fail on the second page instead of being paged as Etherscan pages it.
- The case stops before the part the sources describe next: the 10,000 ETH wallets were emptied by 3 March (Elliptic), each in about a hundred transfers to further wallets.

## What Changes

- **Refresh tool pages.** Etherscan lists are read 1000 rows a page by the same `endblock` cursor ChainRecon uses, up to 5 pages per list (the `--history-pages` default); an address is recorded as truncated only when the last page is still full. Dust rows are kept: they are what the case checks.
- **Replay pages like Etherscan.** The replay stubs honour `startblock`, `endblock` (inclusive), `sort` and the requested page size (up to Etherscan's largest page), so ChainRecon's paging runs over frozen data as it runs live.
- **Bybit window 2025-02-21 … 2025-03-03.** The case is frozen again with the wider window and the same trace parameters (direction out, depth 3, branching 3), within the 3 MB case budget. Its cited facts stay (≥ 40 payouts of 9,000–11,000 ETH; reaches an FBI PSA 250226 address) and must now hold past the dust; a further fact is added only when a cited source states it and the replay shows it. The new accepted output is shown to the owner before it is committed.
- **Fix: checksummed EVM addresses and the store** (found by task 2.2). Stored EVM rows are lowercase, but `chains.transfers` looked them up with the address as given, so a checksummed address (the Bybit and Ronin seeds, or one pasted into `trace`) found none of its stored rows: a second read within a day fell through to an incremental read whose join kept only the newest block, and `--offline` showed nothing. `transfers` and `history_cut` now use the lowercase address on EVM chains, as TON already uses one spelling.
- **Docs.** The note that the live CLI can show less than the case on the Bybit exploiter goes; architecture.md and `ЛОКАЛЬНІ-ЗМІНИ.md` describe the paged freeze.
- Not in scope (design.md): the stolen stETH / mETH / cmETH (ERC-20) legs, laundering after 2025-03-03 (THORChain, eXch), the Ronin and DMM windows.

Affected: developer tools `tools/refresh_reference_cases.py`, `tools/reference_cases.py`; fixtures `tools/fixtures/cases/bybit-2025/`; `selftest.py`. ChainRecon itself: `chains.transfers` / `history_cut` on EVM (store keys lowercase; records filed under a checksummed address by older versions are read again once). No new network host, no new dependency.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: a stored EVM history is found whatever the address's case.
- `reference-cases`: the refresh tool pages Etherscan lists, the replay pages frozen histories, and the Bybit case covers 2025-02-21 … 2025-03-03 past the dust.

## Impact

- Code: `tools/refresh_reference_cases.py` (`eth_fetcher` pages; per-list cap 5 × 1000), `tools/reference_cases.py` (`replayed` stubs take `startblock`/`endblock`), `selftest.py` (paging of the tool with a stubbed `_call`, paging of the replay).
- Data: `tools/fixtures/cases/bybit-2025/` (case.json window, notes, facts; histories; expected.json).
- Docs: `openspec/docs/architecture.md` (Reference cases), `ЛОКАЛЬНІ-ЗМІНИ.md`.
