# Proposal

## Why

`add-erc20-history-paging` made ERC-20 histories page back past poisoning spam, but TRC-20 histories on Tron — where most everyday scams move USDT — still stop after `--limit` raw rows. `tron.token_transfers` follows TronGrid's fingerprint cursor until it holds `--limit` rows of **every** TRC-20 token the address touched, and only then `chains._tron_token` keeps the rows of the asked contract. Address poisoning on Tron is the same pattern as on Ethereum: after a theft the victim's history fills with zero-value USDT `transferFrom` rows, tiny "dust" USDT transfers from look-alike addresses and transfers of fake "USDT" tokens. A `trace --asset usdt` of such an address reads 1000 rows of spam, keeps the handful that are real USDT, follows nothing, and does not say the history was cut. The same read feeds `poisoning`, `drain`, `watch`, case refreshes and `tokens` holdings on Tron.

## What Changes

- **The contract filter moves to TronGrid.** A read for one token (`--asset usdt`, a contract) sends `contract_address` with `/v1/accounts/{address}/transactions/trc20`, so fake tokens never take a row. An all-token read sends the same first request as today.
- **What counts** is the ERC-20 rule: a row counts toward `--limit` only when it carries a positive amount of a token `spam.verdict` does not mark as junk, and the address sent it or (for a stablecoin) it moves at least 1 unit. Zero-value rows, sub-dollar stablecoin dust and fake tokens are still returned and stored but do not count.
- **Paging.** TronGrid pages hold at most 200 rows, so one history page is `ceil(--limit / 200)` TronGrid requests (`--limit` rows). Another page is read only while the last request was full and fewer than `--limit` rows count, up to `--history-pages` (default 5, 1–20) — the same cap and meaning as on EVM.
- **Reaching the cap is reported** exactly as for ERC-20: the trace tree line ("history cut: read 5 pages (5000 token transfers, 4990 of them dust or fake tokens) back to <date> …"), `history_cut` on graph nodes and the top-level list, the web banner, GEXF/GraphML/CSV, case files, and the `tokens` line.
- **Caching.** The read's record (pages, rows, dust, oldest date, cut) is saved in the store-version-10 `fetched` columns under the asset key; blocks stay NULL (TronGrid TRC-20 rows carry no block number). `--offline` gives stored rows and the stored cut; `--fresh` re-reads. A stale record is read again from the top, as today.
- Not in scope (design.md): native TRX paging past dust, incremental extension of stale Tron records (`min_timestamp`), SPL and jetton histories.

Affected: CLI `trace --asset` on Tron, `tokens`, `poisoning`, `drain`, `watch run`, `case refresh`, `investigate`, `report`; web `/api/trace`, `/api/report`. No new network host (api.trongrid.io only: one more parameter, `contract_address`, and possibly more requests), no new API key, no new dependency, no store schema change.

## Capabilities

### New Capabilities
- `tron-token-history`: how ChainRecon reads TRC-20 histories past spam, filters one-token reads, caps the read and reports and stores a cut.

### Modified Capabilities
None (`evm-history` stays about EVM chains; the cut wording and outputs are shared code).

## Impact

- Code: `fetchers/tron.py` (`token_page`, row builder shared with `token_transfers`), `chains.py` (`_tron_token` pages and returns a `History`; `_token_counter` compares Tron addresses case-sensitively; `transfers` saves and remembers Tron token records; `history_cut` answers for Tron), `selftest.py`. `trace.py`, `report.py`, `cli.py` and exports already go through `chains.history_cut`.
- Docs: `openspec/docs/architecture.md` (Resource limits), `ЛОКАЛЬНІ-ЗМІНИ.md`.
