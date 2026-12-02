# Tasks

## 1. Chain in

- [x] 1.1 `config.py`, `chains.py`, `spam.py`, `prices.py`, `web/index.html`: `avalanche` with chainid, AVAX, snowtrace.io links, 0.5 AVAX dust, CoinGecko `avalanche-2`, DefiLlama `avax` (decisions 1, 5). Verify: selftest — id, symbol, links, dust, price ids; existing per-map completeness checks pass.
- [x] 1.2 `fetchers/etherscan.py`: `ROUTESCAN_CHAINS` routing, no key/`chainid` sent, 0.5 s pacing, Routescan-named errors and daily limit; `chainrecon chains` text (decisions 2–4). Verify: selftest — URL and params for avalanche vs eth, no `apikey` sent, works with no `ETHERSCAN_API_KEY`, eth still refuses without key, 429 retried, limit error not cached and not empty.

## 2. Labels and bridges

- [x] 2.1 Labels (decision 6): eth-labels 43114 traced, wallet-attribution, OKX, OpenSanctions, PoR AVAXC map after the history check; Binance reserve wallets into `known.json`. Verify: selftest — rows kept as `avalanche`; shipped count.
- [x] 2.2 Bridges (decision 7) from Avalanche's own docs. Verify: selftest — bridge labels. Done 2026-12-01 with no labels: build.avax.network/docs and github.com/ava-labs/avalanche-bridge-resources name only the bridged `.e` tokens (avalanche_contract_address.json), no bridge or deposit address; support.avax.network and support.core.app article indexes 404. The Ethereum-side address third-party lists give (0x8eb8…ab28) is not labelled, as decision 7 asks.

## 3. Checks and docs

- [x] 3.1 Live check (keyless): `profile`, `trace`, `tokens`, `verify` on one active C-Chain address; record Routescan's wording for limits if seen. Verify: numbers in HANDOFF.md. Found live: a counterfeit "AVAX" token (name "AṾAX") was listed as a holding — `spam._NATIVE` gains AVAX for avalanche, `--asset avax` means the coin (selftest section 261).
- [x] 3.2 Docs: `README.md` (source and Routescan credit), `openspec/docs/architecture.md` (hosts table), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: chain, host, limits named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-avalanche-chain --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
- Later: Gnosis inside add-blockscout-fallback (needs `BLOCKSCOUT_API_KEY`); optional Routescan key if the daily limit is short.
