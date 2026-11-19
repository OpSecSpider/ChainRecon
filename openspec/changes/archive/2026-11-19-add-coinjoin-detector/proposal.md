# Proposal

## Why

Bitcoin tracing treats a CoinJoin like any other transaction. When a traced address joins a Whirlpool, Wasabi or JoinMarket round, `transfers` splits its input over every output of the round in proportion, so `trace` follows the money into dozens of strangers' post-mix wallets and reports them as recipients. Backwards it does the same: every other participant of the round appears as a "funder". And `cluster` (common-input ownership) links the address to every co-signer of the round, which is exactly the false positive the heuristic is known for. Phase-4 item 4.12 of add-open-attribution-sources asks for a CoinJoin detector built from the published rules (Stütz et al. arXiv 2109.10229; Schnoering & Vazirgiannis arXiv 2311.12491; the Dumplings scanner they and crocs-muni use), which marks such transactions and stops the trail there as `heuristic`.

## What Changes

- Bitcoin transactions are checked against CoinJoin rules (Whirlpool, Wasabi 1.x, Wasabi 2.x, generic equal-output / JoinMarket-like), each with a named protocol and a confidence (`high` for the protocol-specific rules, `medium` for the generic one).
- Transfer rows that come from a detected CoinJoin carry `kind = "coinjoin"` and the protocol. Like other rows with a `kind`, they no longer count as payments to or from counterparties: `trace`, `profile`, `assess`, `funder`, `drain`, `analysis` stop treating round participants as recipients or funders. They stay in the store, `transfers` exports and balance checks.
- `trace` (tree and `/api/trace` graph): where the traced address entered (or, with `--direction in`, came out of) a CoinJoin, the tree shows "↳ CoinJoin (Whirlpool, 5 × 0.01 BTC, N tx) — trail obscured, not followed [heuristic: coinjoin]" and the graph a terminal CoinJoin node; the findings list gets a `kind = "heuristic"`, `method = "coinjoin"` entry with protocol, confidence, value and transaction ids. Other flows of the address are traced as before.
- `cluster` on Bitcoin skips CoinJoin transactions for common-input ownership and says how many it skipped.
- Case files (`report`, `investigate`, `/api/report`) list CoinJoin findings with their method and confidence like other heuristics; no address gets a label or risk points from a CoinJoin (coordinator addresses included).
- Rows stored before this change have no CoinJoin marks: the store re-reads Bitcoin history once on upgrade (as earlier TON upgrades did).
- Known false positives listed by crocs-muni (`false_cjtxs.json`, MIT) ship as an exclusion list (`src/chainrecon/coinjoin_false.json`, txid prefixes); a listed transaction is never called a round of the protocol it is listed for.
- Offline test fixtures: a handful of real CoinJoin and look-alike transactions frozen as JSON (Esplora shape), including ids from crocs-muni `false_cjtxs.json` (MIT), plus a dev tool that refreshes them.

Affected: CLI `trace`, `cluster`, `profile`, `assess`, `investigate`, `report`, `export`; web routes `/api/trace`, `/api/profile`, `/api/assess`, `/api/report`, `/api/funder`; output files: case files (MD/HTML/JSON), graph exports. No new network host (mempool.space is already used for Bitcoin), no API key, no new dependency. No new file under `~/.chainrecon`; the existing `store.sqlite` gains a column and one Bitcoin refetch.

Only Bitcoin is checked. Litecoin and Dogecoin keep current behaviour (no CoinJoin implementation with public rules runs there at scale); stated in the output of `cluster` for those chains.

## Capabilities

### New Capabilities
- `coinjoin-detection`: which Bitcoin transactions ChainRecon calls CoinJoins, how it marks them in transfers, traces, clusters and case files, and that the result is a heuristic that obscures the trail, never a label or a risk score.

### Modified Capabilities
None. The existing address-labels requirement "Attributions and heuristics stay apart" already covers keeping CoinJoin results out of labels.

## Impact

- Code: new `src/chainrecon/coinjoin.py`; `fetchers/bitcoin.py` (`transfers`, `cluster`, script types from Esplora), `store.py` (column, upgrade), `heuristics.py` (method `coinjoin`), `trace.py`, `render.py`, `report.py`, `cli.py` (`cluster`), `export.py` (CoinJoin node kind), web graph rendering; `selftest.py`.
- Data: committed fixtures under `tools/fixtures/coinjoin/`; new dev tool `tools/refresh_coinjoin_fixtures.py` (reads mempool.space, run by hand, not by tests).
- Docs: `openspec/docs/architecture.md` (Bitcoin tracing, heuristics), `ЛОКАЛЬНІ-ЗМІНИ.md`, `licenses-third-party` (crocs-muni MIT notice for the transaction ids).
