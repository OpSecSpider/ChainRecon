# Proposal

## Why

On EVM chains ChainRecon reads an address's native-coin history as one Etherscan page: the newest `--limit` (1000) rows of `txlist` and of `txlistinternal`. Theft addresses are later sprayed with dust by spammers and address poisoners, and that dust fills the page: the Bybit exploiter `0x47666Fab8bd0Ac7003bce3f5C3585383F09486E2` received 982 dust transfers between 2025-02-22 and 2025-03-03, so its 40 payouts of 10,000 ETH on 2025-02-21 are not read at all and `trace` follows nothing. The output does not say that history was cut, so the empty trail looks complete. Bitcoin already pages back past dust (`fetchers/bitcoin.raw_txs`); EVM does not. Found while freezing the Bybit reference case (add-reference-cases limits its window to 2025-02-21 to avoid it).

## What Changes

- EVM native history (`txlist` and `txlistinternal`, each on its own) is read in pages, newest first: the first page is the same request as today; when it is full, the next page continues below the oldest block read, until enough rows **that count** have been read or a page cap is hit.
- **Dust does not use up `--limit`.** A row counts when it is sent by the address itself or carries at least the chain's dust level (the existing `analysis.DUST` table: 0.002 ETH on Ethereum, 0.005 BNB on BSC, …). Incoming dust, failed calls and zero-value calls are still returned and stored (spam, poisoning and timeline checks use them) but do not count. `--limit` stays 1000 by default.
- **Caps.** A new global option `--history-pages N` (default 5, maximum 20, minimum 1) bounds the pages per list and per address; `/api/trace` and `/api/report` take `pages` with the same default and bounds. Etherscan rows per page stay `--limit` (at most 10,000). Worst case per address: 2 × N requests; an address whose first page is not full (most of them) or holds `--limit` rows that count (busy exchange wallets) still costs one request per list, as today.
- **Reaching the cap is reported.** When a list stops at the cap with rows still older, the history is marked cut. `trace` shows under that address "↳ history cut: read N pages (R transactions, D of them dust) back to <date> — older transfers not read; raise --history-pages"; `/api/trace` JSON gets a `history_cut` object on that node and a top-level `history_cut` list; case files (`report`, `investigate`, `/api/report`) list cut histories under the trace's limits. A cut history is never shown as complete.
- **Caching.** `transfers.sqlite` keeps, per address and asset in the `fetched` table, the newest and oldest block read, pages read and whether the history was cut. A later read after 24 h fetches only blocks newer than the stored newest block and keeps the stored older rows. `--offline` uses stored rows and reports the stored cut; `--fresh` reads from the newest block down again (HTTP cache bypassed) and replaces the record. The `complete` mark becomes "every list ended on a short page" instead of "fewer rows than `--limit`" (today a full `txlist` plus an internal list could be marked complete wrongly).
- Not in scope (reasons in design.md): a date-range option on `trace`, reading outgoing transfers separately (Etherscan cannot filter by direction), ERC-20 history (`tokentx`, same problem, follow-up), Tron/TON/Solana paging, and the oldest-first read used by `funder` (dust arrives after the funding, so the start of a history is not affected).

Affected: CLI `trace` and every command that reads EVM native history through the shared reader (`investigate`, `profile`, `timeline`, `assess`, `poisoning`, `offramp`, `report`, `case refresh`, `watch run`), the global options; web routes `/api/trace`, `/api/report`; output files: case files (MD/HTML/JSON) and graph exports gain the cut note. No new network host (only api.etherscan.io, more pages of the same `txlist`/`txlistinternal` calls with `endblock`), no new API key, no new dependency, no new file under `~/.chainrecon`: `transfers.sqlite` gains four columns in `fetched`.

## Capabilities

### New Capabilities
- `evm-history`: how much of an EVM address's native-coin history ChainRecon reads (pages, what counts toward `--limit`, the page cap), how a cut history is reported in the terminal, the web UI and case files, and how stored history is reused and extended under `--offline` and `--fresh`.

### Modified Capabilities
None. network-access "Cached and stored data" (one hour HTTP cache, 24 h store, `--fresh` bypasses both) holds unchanged; paging adds requests to the same host.

## Impact

- Code: `chains.py` (`_evm_native` paging, counting, cut mark; `transfers`/`flows` pass the page cap; `history_cut` lookup), `fetchers/etherscan.py` (`get_txs`/`get_internal_txs` take an optional `endblock`), `analysis.py` (dust table moved to `spam.py`, re-exported), `store.py` (`fetched` columns, migration, incremental extend), `trace.py`, `render.py`, `report.py`, `export.py`, `cli.py` (`--history-pages`), `webapp.py` (`pages`), web graph rendering; `selftest.py`.
- Reference cases (add-reference-cases, not yet merged): its replay stubs return one page; with paging the stubs end the walk because a page brings no new rows (design.md decision 7). Once both are in `main`, the Bybit window could be widened past 2025-02-21 in a separate step.
- Docs: `openspec/docs/architecture.md` ("Resource limits": the new cap), `ЛОКАЛЬНІ-ЗМІНИ.md`, CLI help.
