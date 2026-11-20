# Design

## Context

`trace.build` / `build_graph` walk `chains.flows`, which reads `chains.transfers`: on Ethereum `etherscan.get_txs` + `get_internal_txs` (normalised by `chains._evm_native`), on Bitcoin `bitcoin.raw_txs` (Esplora JSON) normalised by `bitcoin.transfers`, which also sets CoinJoin and dead-end marks. Selftest already freezes single transactions (`tools/fixtures/coinjoin`, `tools/fixtures/deadend`) and blocks the network with a `dead` stub on `requests`. What is missing is a whole trail: several hops of real history around a known theft, replayed end to end.

Seeds and facts, checked 2026-11-19:
- Ronin: `0x098b716b…2f96` is on the OFAC SDN list under Lazarus Group (already in `labels/known.json` as `sanctioned`); TRM Labs and Elliptic (April 2022) report the ETH moved through Tornado Cash. Tornado Cash routers and pools are in `known.json` as `mixer`.
- Bybit: `0x47666fab…86e2` is named as the exploiter's main wallet by Nansen, Arkham and SlowMist (February 2025); Elliptic reports ~50 wallets of ~10,000 ETH, the last emptied on 3 March; the FBI PSA 250226 lists 51 Ethereum addresses held by TraderTraitor (US government work, public domain).
- DMM: Beosin (June 2024) names `1B6rJRfjTXwEy36SCs5zofGMmdv2kdZw7P` as the attack address and 10 `bc1q…` storage addresses; ZachXBT (July 2024) describes mixer → THORChain → Huione without addresses we can cite.

## Goals / Non-Goals

**Goals:**
- Replay three real trails offline and catch any change in what `trace` shows on them.
- Check only facts a cited source states; everything else is the owner-accepted snapshot.

**Non-Goals:**
- Following the trail across chains (THORChain is item 4.16) or through Tornado Cash (item 4.13): the cases show where the trail stops today.
- Token traces (Ronin's USDC, Bybit's stETH/mETH): native coin only.
- Fixing the CLI's "latest 1000 transfers" view of busy, later-spammed addresses: the cases freeze the chain as it was at the window's end (see Risks).
- Downloaded label sources: the replay uses `known.json` only, so a user's labels do not change selftest.

## Decisions

1. **Freeze upstream responses, not normalised rows.** Per address, `tools/fixtures/cases/<case>/<address>.json` holds `{"txlist": [...], "txlistinternal": [...]}` (Etherscan) or `{"txs": [...]}` (Esplora), each item trimmed to the fields the normalisers read (Etherscan: `hash, from, to, value, timeStamp, isError, blockNumber`; Esplora: what `bitcoin.transfers`, `coinjoin.detect` and `deadend.detect` read, the `trim` of the dead-end tool extended with `witness` lengths and output scripts as needed). This keeps `_evm_native`, `bitcoin.transfers` and the CoinJoin / dead-end marks inside the replay. Alternative: store `chains.transfers` rows — rejected, the BTC heuristics would be bypassed.

2. **Replay by stubbing the fetchers.** Selftest replaces `etherscan.get_txs`, `etherscan.get_internal_txs`, `bitcoin.raw_txs` with readers of the case directory (unknown address → empty history; `bitcoin.lightning_channels` → `{}`: the Lightning index answers for today, not for the window, so an open channel is recognised only from how it was spent), sets `requests.get` / `Session.request` to `dead`, `chains.USE_STORE = False`, prices to `None`, and points `labels` at the shipped `known.json` only (selftest's temporary home already has no downloads). Then `trace.build(seed, chain, depth, branching, None, direction)` and `trace.build_graph(...)`.

3. **What is compared (`expected.json`).** The tree rendered to plain text (rich, no colour, fixed width 200), the findings with `address, type, kind, method, confidence, label, value_reached` (rounded to 8 places), and the graph as sorted node `(id, type, terminal, deadend/protocol)` and edge `(from, to, value, tx)` lists. No prices, no timestamps of the run. Selftest prints a `difflib.unified_diff` of the text form on mismatch and the line `python3 tools/refresh_reference_cases.py --expect <case>`.

4. **Cited facts (`case.json` → `facts`).** A small closed set of kinds, each with `source`:
   - `root-type`: the seed's label type (Ronin: `sanctioned`).
   - `sends-to`: every listed address is among the seed's outgoing counterparties in the window, read from `chains.flows(seed, top=1000)`, not the branching-capped tree (DMM: the 10 Beosin addresses).
   - `reaches-type`: a finding or terminal node of that label type appears (Ronin: `mixer`).
   - `fan-out`: at least N outgoing counterparties each received between `min` and `max` of the native coin (Bybit: ≥ 20 wallets of 9,000–11,000 ETH; exact N fixed from the frozen data, never above the sources' ~40–50).
   - `reaches-any`: at least one listed address is among the graph's nodes (Bybit: FBI PSA addresses; kept only if the default walk reaches one, else dropped and the reason written in `case.json`).
   A fact the replay contradicts fails with its source; the owner then decides whether the code or the case is wrong.

5. **Windows.** `case.json` holds `from` / `until` as UTC dates; on Ethereum the tool converts them to block numbers (Etherscan `getblocknobytime`) for `startblock`/`endblock`; on Bitcoin it pages back through the address's history and filters by `status.block_time`. Anything outside the window is dropped. Selftest checks every frozen item is inside the window (spec requirement).

6. **The refresh tool** `tools/refresh_reference_cases.py <case> [--expect]`:
   - Fetch mode: installs recording wrappers on the same three fetcher functions that call the live APIs with the window (Etherscan `startblock`/`endblock`, `sort=desc`, one page of 1000 per list, as many as `trace` reads; Esplora `/address/<a>/txs/chain/<last>` until older than `from`), runs the case's trace, writes every address it read, trims, records `truncated`, prints sizes. Stops before writing if an Ethereum case has no `ETHERSCAN_API_KEY`. Writes into a temporary folder and swaps it in only on success; the old `expected.json` is carried over so selftest shows what the new data changes. Refuses to write when a file would contain the value of `ETHERSCAN_API_KEY` or another key in `config.SECRET_VARS` (owner request, 2026-11-19). Runs with a temporary `CHAINRECON_HOME` so only the shipped labels apply.
   - `--expect` mode: no network (same stubs as selftest, imported from a shared helper in `tools/`), rewrites `expected.json`.
   - Largest structure in memory: one case's histories, ≤ 40 addresses × 1000 trimmed items. Caching: the existing HTTP cache in `~/.chainrecon/cache.sqlite`; the tool runs with `http.FRESH = True` so a refresh reads the chain, not old cache. No `--offline` mode for fetching (it exists to fetch); `--expect` is the offline mode.

7. **Shared replay helper.** `tools/reference_cases.py` holds the loader, stubs, window check, fact evaluation and the text form of the result; both selftest and the refresh tool import it, so the accepted output and the check cannot drift.

8. **Size budget.** ≤ 3 MB per case after trimming; the tool fails if a case exceeds it, so a too-busy address is either given a shorter window or a lower branching in `case.json`.

9. **Equal flows are ordered by address** (found by task 3.1). `chains.flows` sorted counterparties by total only, so equal totals (DMM's ten 500 BTC payouts, Bybit's forty 10,000 ETH) kept the order rows were read in, which differs between a live read and the store: `--branching` picked different addresses online and with `--offline`. Ties are now broken by address; the only user-visible effect is which of several equal counterparties `trace` shows first.

10. **Every address the replay reads must be frozen.** An address the trace asks for that the case does not hold would replay as an empty history and pass silently; the replay lists such addresses, selftest fails on them, and `--expect` refuses to accept until the case is refreshed.

## Risks / Trade-offs

- [The live CLI reads the latest 1000 transfers, so on the real Ronin address (spam and donations after 2022) `trace` today shows a different picture than the frozen case] → stated as a non-goal; the case checks the heuristics on the trail as it was, not paging.
- [Snapshot checks fail on every intended change] → that is the point; the failure names the re-accept command and the diff is reviewed in the commit.
- [`known.json` edits change the cases] → same: re-accept with the label change in one commit.
- [Bybit's root has tens of thousands of incoming spam transfers after March 2025] → the window and block range exclude them.
- [Facts from news and vendor blogs can be wrong] → only seeds and addresses quoted by at least one named source, and the FBI PSA / OFAC where available; each fact stores its source.

## Migration Plan

None for users. Developers run `python3 selftest.py` as before; fixtures are committed.
