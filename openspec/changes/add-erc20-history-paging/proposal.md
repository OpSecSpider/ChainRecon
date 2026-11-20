# Proposal

## Why

`add-evm-history-paging` made EVM native histories page back past dust, but ERC-20 histories are still one Etherscan page: `tokentx` with `page=1, offset=--limit`, newest first, for **every** token the address touched, and only then filtered to the asked contract inside ChainRecon. Address poisoners hit token histories hardest: zero-value `transferFrom` calls of the real USDT/USDC contract and transfers of fake "USDT" tokens with look-alike symbols arrive by the thousand after a theft. A `trace --asset usdt` of such an address reads 1000 rows of spam, keeps the handful that are real USDT, and follows nothing — without saying the history was cut. The same page feeds `poisoning`, `drain`, `watch`, case refreshes (all-token reads) and `profile` token holdings.

## What Changes

- **The contract filter moves to Etherscan.** A read for one token (`--asset usdt`, a contract) sends `contractaddress` with `tokentx`, so fake tokens never take a row of the page. An all-token read (poisoning, drain, watch, case refresh, holdings) sends the same page-1 query as today.
- **Token history is read in pages,** newest first, by block cursor (`endblock` = lowest block of the previous page, boundary rows de-duplicated), with the same rules as native history: another page only while the last page was full and fewer than `--limit` rows **count**, up to `--history-pages`.
- **What counts for tokens.** A row counts only when it carries a positive amount of a token that is not junk (`spam.verdict` finds nothing), and either the address sent it (any amount) or, for a stablecoin, it moves at least 1 unit (the existing `spam.dust_threshold(chain, asset)`). Zero-value transfers and fake tokens never count — also those naming the address as sender, as poisoning `transferFrom` calls and fake-token events do — but are still returned and stored (poisoning checks need them).
- **Caps.** The same global `--history-pages` (default 5, 1–20) and web `pages` bound token lists; one token read is one list, so at most N requests per address and asset.
- **Reaching the cap is reported** exactly as for native history: the trace tree line (worded for tokens: "… 5000 token transfers, 4990 of them dust or fake tokens …"), `history_cut` on graph nodes and the top-level list, the web banner, GEXF/GraphML/CSV attribute, the "History cut" section of case files; `profile` says when its token holdings come from a cut history.
- **Caching.** The fetch record of a token read (`fetched`, keyed by chain, address and asset — a contract or `*`) keeps the blocks, pages, dust count, oldest date and cut in the columns added by store version 10; no schema change. A stale record is extended from its newest block; `--offline` gives stored rows and the stored cut; `--fresh` re-reads from the top.
- Not in scope (design.md): TRC-20 on Tron and Solana/TON tokens (same problem, other APIs — follow-up), oldest-first token reads, ERC-721/1155 (`tokennfttx`).

Affected: CLI `trace --asset`, `profile`, `poisoning`, `drain`, `watch run`, `case refresh`, `investigate`, `report` and the global `--history-pages`; web `/api/trace`, `/api/report` (and the routes that read token history through the shared reader); output files: case files (MD/HTML/JSON), GEXF/GraphML/CSV gain token cut notes. No new network host (api.etherscan.io only: one more parameter, `contractaddress`, and more pages of `tokentx`), no new API key, no new dependency, no new file under `~/.chainrecon`, no store schema change (version 10 columns reused).

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: the paging, counting, cap, cut reporting and caching rules now also cover ERC-20 token histories, with token-specific counting (fake tokens and zero-value transfers do not count) and a server-side contract filter.

## Impact

- Code: `fetchers/etherscan.py` (`get_token_txs` takes `sort`, `contract`, `startblock`, `endblock`), `chains.py` (`_evm_list` generalised to token rows; `_evm_token` returns a `History`; `transfers`, `token_holdings`, `history_cut`, `_READS`, `_extend` per asset key), `trace.py`, `report.py`, `cli.py` (profile note), `selftest.py`. `store.py` unchanged in schema.
- Reference cases: the replay stub of `get_token_txs` already accepts any keyword and returns no rows, so replays do not change.
- Docs: `openspec/docs/architecture.md` (Resource limits), `ЛОКАЛЬНІ-ЗМІНИ.md`.
