# Proposal

## Why

A trace that reaches Tornado Cash stops there today. Checked against the code on 2026-11-25:

- **Pools are labels and nothing more.** `known.json` has the 0.1, 10 and 100 ETH pools and two routers as type `mixer` (entity `tornado`). `trace.py` stops at type `mixer`, so the investigator sees "→ Tornado Cash: 10 ETH" and no way forward.
- **The 1 ETH pool is missing.** `0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936` is not in `known.json`, so a deposit into it shows as an unknown contract and the trace tries to follow it.
- **No pool events are read.** ChainRecon reads Etherscan `txlist`, `txlistinternal` and `tokentx` only. It never reads a pool's `Deposit` and `Withdrawal` logs, so it cannot list who withdrew from a pool after a deposit.

Tornado Cash breaks the on-chain link, but users often leak it: they withdraw to the address they deposited from, pay the same unusual gas price on both sides, deposit and withdraw the same odd mix of denominations, or move funds between the deposit and the withdrawal address outside the pool. The Tutela paper (arXiv 2201.06811) and the UZH paper (arXiv 2510.09433, FIFO time rule) describe these heuristics. Phase-4 item 4.13 asks for them as `heuristic` results with method and confidence, with the data source decided first.

**Data source (decided by the owner 2026-11-25): Etherscan logs.** The pools' events are read with the Etherscan key ChainRecon already uses (`module=logs&action=getLogs`). Dune would add a new host and a second key.

Linking a withdrawal to a deposit is a probability about a person's privacy, not a fact. Tornado Cash was removed from the OFAC SDN list on 2025-03-21. A link is a lead for the investigator to check, never a label (design.md decision 13 of add-open-attribution-sources).

## What Changes

- **Pool catalogue.** The four ETH pools on Ethereum (0.1, 1, 10, 100 ETH) and the routers that deposit into them, with their denomination and deployment block, in one table in `tornado.py`. `known.json` gains the 1 ETH pool, checked by hand from its events.
- **Local event table.** `chainrecon tornado sync` reads each pool's `Deposit` and `Withdrawal` logs into `transfers.sqlite` and extends them from the last stored block on the next run. Each deposit gets its sender (the transaction's `from`) and gas price. Each withdrawal gets its recipient, relayer, fee and gas price. The first download prints progress and can be interrupted and resumed. It uses Etherscan's throttle and stops on an error without losing what it stored. `tornado status` shows what is stored per pool: count, first and last block, last sync.
- **Linking.** `chainrecon tornado link ADDRESS|TXHASH` reads only the local table (plus histories already stored, decision 6) and returns, per deposit, up to 10 candidate withdrawals (or per withdrawal, up to 10 candidate deposits). Each candidate carries the methods that matched, a confidence (`high`, `medium`, `low`) and the evidence (block, time, gas price, the shared address or transfer). Methods:
  - `tornado-address-match`: the deposit's sender is the withdrawal's recipient (high).
  - `tornado-gas-price`: deposit and withdrawal share a gas price that no other transaction of the pool in the window uses, both before London (after it Etherscan logs the effective price, not one the user chose), and the withdrawal was sent by the recipient, not a relayer (medium).
  - `tornado-linked-addresses`: the sender and the recipient sent each other funds outside the pool at least 3 times, read from stored histories (medium; 1–2 transfers: low).
  - `tornado-multi-denomination`: one address makes ≥ 3 deposits across ≥ 2 pools within 24 h and one address withdraws exactly the same mix within 24 h after them (medium).
  - `tornado-fifo`: the withdrawal is among the first in the pool after the deposit that no earlier deposit can explain (UZH FIFO rule; low, used alone only to rank).
- **Trace and profile.** A trace that reaches a pool deposit shows a finding "deposited 10 ETH into Tornado Cash: 10 ETH; 3 candidate withdrawals (heuristic)". It lists the top candidates with method and confidence. It does not follow them. `profile` shows the address's deposits and withdrawals with candidates. Without a synced table both say "pool events not synced: run chainrecon tornado sync".
- **Web.** `/api/tornado-links?address=` (local table only). The side panel of an address with pool deposits or withdrawals lists candidates. The investigator can add one to the step graph as a dashed edge marked "heuristic: <method>, <confidence>". The saved investigation file keeps the edge marked. No web route syncs.

Not in scope: ERC-20 pools (DAI, cDAI, USDC, USDT, WBTC) and other chains (BSC, Polygon, Arbitrum, Optimism, Gnosis, Avalanche); Etherscan's free plan does not cover some of them. The catalogue can take them later. Also out: TORN anonymity-mining claims, Tornado Nova, relayer clustering, any change to how trace treats a `mixer`, Dune.

Affected: CLI `tornado sync|status|link` (new), `trace`, `profile`; web route `/api/tornado-links` (new), side panel, step graph, saved investigation file; output files: JSON reports, case files and evidence packs carry the Tornado findings where they already carry findings, marked heuristic.

**Network, keys, dependencies, files:** no new host, key or dependency. Etherscan (`api.etherscan.io`, key `ETHERSCAN_API_KEY`) gets a new call type `getLogs`, during `tornado sync` only; `trace`, `profile`, `link` and the web never read pool events from the network. `~/.chainrecon/transfers.sqlite` gets two tables, `tornado_events` and `tornado_sync`. No new file.

**Caps** (Resource limits): `tornado sync` reads at most `--max-requests` 500 Etherscan calls per run (maximum 5,000) at Etherscan's 0.22 s spacing, 1,000 logs per call, and stores each page before the next. A stop is reported with the block reached: "stopped after 500 requests at block N; run again to continue". `link` returns at most 10 candidates per deposit or withdrawal (`--max-candidates`, maximum 50) and looks at most 30 days after a deposit (`--window`, maximum 365). It checks at most 1,000 candidate withdrawals per deposit before ranking. `tornado-linked-addresses` reads only stored histories and fetches nothing. Cache: the stored events with the last block per pool. `--offline` reads only the table. `--fresh` has no effect on events, which never change once stored.

## Capabilities

### New Capabilities
- `tornado-linking`: the pool catalogue, the local event table and its sync (progress, resume, caps), the linking methods with confidence, candidates in trace, profile and the web, and links shown as heuristic leads, never labels.

### Modified Capabilities
None. Trace keeps stopping at a `mixer`; the finding is added next to the stop.

## Impact

- Code:
  - `src/chainrecon/tornado.py` (new): catalogue, sync, linking.
  - `fetchers/etherscan.py`: `get_logs()` with block-range paging.
  - `store.py`: the two tables.
  - `heuristics.py`: five methods.
  - `labels/known.json`: the 1 ETH pool.
  - `trace.py`, `cli.py`, `render.py`, `webapp.py`, `web/index.html`, `steptrace.py` (saved edge), `selftest.py`.
- Docs: `openspec/docs/architecture.md` (module, tables, caps under Resource limits 4.13), `README.md` (Tornado Cash linking: what a candidate claims, privacy note, usage policy line), `ЛОКАЛЬНІ-ЗМІНИ.md`.
