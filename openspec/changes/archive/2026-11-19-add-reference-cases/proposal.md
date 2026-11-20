# Proposal

## Why

The trace heuristics (labelled-entity stops, off-ramp, CoinJoin, dead ends, DEX and bridge stops) are checked in `selftest.py` only against small synthetic histories and single real transactions. Nothing tells us whether a change to a heuristic, the label database or a fetcher alters what `trace` shows on a real, well-documented theft. Phase-4 item 4.18 of add-open-attribution-sources asks for reference cases (Ronin, Bybit, DMM) frozen as offline fixtures, with regression checks in `selftest.py`.

## What Changes

- Three reference cases, each with a seed address taken from a cited public source and a time window that ends where the sources describe the trail:
  - `ronin-2022` (Ethereum): Ronin Bridge exploiter `0x098B716B8Aaf21512996dC57EB0615e2383E2f96` (OFAC SDN, Lazarus Group), window 2022-03-23 … 2022-04-20; the sources say the ETH went into Tornado Cash.
  - `bybit-2025` (Ethereum): Bybit exploiter `0x47666Fab8bd0Ac7003bce3f5C3585383F09486E2`, window 2025-02-21 … 2025-03-04; the sources say it was split into ~40–50 wallets of ~10,000 ETH; the FBI PSA of 2025-02-26 lists 51 TraderTraitor addresses.
  - `dmm-2024` (Bitcoin): DMM Bitcoin attacker `1B6rJRfjTXwEy36SCs5zofGMmdv2kdZw7P`, window 2024-05-31 … 2024-08-31; Beosin lists the 10 addresses the 4,502.9 BTC was split into.
- Each case is frozen under `tools/fixtures/cases/<case>/`: the upstream history of every address the default trace (`--depth 3 --branching 3`, direction `out`) reaches inside the window, trimmed to the fields ChainRecon's normalisers read; `case.json` with seed, chain, window, trace parameters, sources and cited facts; `expected.json` with the trace output the owner accepted.
- `selftest.py` replays each case with no network: it runs the trace (tree, findings, graph) over the frozen histories and checks (a) the cited facts — e.g. the Ronin seed is shown as sanctioned, the trail reaches Tornado Cash, DMM's seed pays the 10 Beosin addresses — and (b) that tree, findings and graph equal `expected.json`. A difference fails with the changed lines and the command that re-accepts it. One case is also replayed with `--offline` from the store.
- Dev tool `tools/refresh_reference_cases.py` (run by hand, never by tests): freezes a case's histories from Etherscan (key required, block range of the window) or mempool.space, and with `--expect` rewrites `expected.json` from the frozen data with no network, for the owner to review in the diff. It refuses to write a file that contains the Etherscan key (or any other ChainRecon API key).

Affected: no CLI command, web route or output file changes behaviour. `selftest.py` gains sections; new dev tool and fixtures under `tools/`. No new network host for ChainRecon (the dev tool uses Etherscan and mempool.space, which ChainRecon already uses; the Etherscan key is the user's existing `ETHERSCAN_API_KEY`). No new dependency, no new file under `~/.chainrecon`.

Caps (the dev tool walks the transaction graph): the walk uses `trace`'s own bounds, depth 3 and branching 3 by default (at most 1 + 3 + 9 + 27 = 40 addresses), changeable per case in `case.json` up to depth 4 and branching 5; each address keeps at most 1000 rows of the window (the CLI's `--limit` default), reading one Etherscan page per list (`txlist`, `txlistinternal`, 1000 each, inside the window's block range) or at most 60 mempool.space pages per address. Reaching a cap is written into `case.json` (`truncated` with the addresses) and printed by the tool, and selftest prints it beside the case. The tool caches nothing of its own; it uses the existing HTTP cache.

## Capabilities

### New Capabilities
- `reference-cases`: which real thefts ChainRecon keeps as offline reference cases, what each case holds (cited seed, window, frozen histories, accepted output), how selftest checks the trace against them, and how a case is refreshed and re-accepted.

### Modified Capabilities
None.

## Impact

- Code: `selftest.py` (new sections); new `tools/refresh_reference_cases.py`. No change under `src/chainrecon/` is planned; if replaying shows a bug in a heuristic, it is fixed in its own task with its own check.
- Data: `tools/fixtures/cases/{ronin-2022,bybit-2025,dmm-2024}/` (public chain data, trimmed; budget ≤ 3 MB per case).
- Docs: `openspec/docs/architecture.md` (testing: reference cases), `ЛОКАЛЬНІ-ЗМІНИ.md`.
