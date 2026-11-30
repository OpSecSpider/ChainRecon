# Tasks

## 1. Chains in

- [x] 1.1 `config.py`, `chains.py`, `addresses.py`, `hacks.py`: five chains with chainids, symbols, explorer links; EVM lists taken from `config.CHAINS` (decision 1); `SHARED_QUOTA_CHAINS`; `chainrecon chains` shows "free, shared daily quota". Verify: selftest — each new chain validates `0x` addresses, links, symbol; a selftest fails if an EVM chain is missing from any per-chain map.
- [x] 1.2 `fetchers/etherscan.py`: shared-quota answer → clear error with reset time, no retry, no cache (decision 5). Verify: selftest with stubbed answer — message names the chain and reset time, not empty, nothing cached; paid-plan message unchanged.
- [x] 1.3 `spam.py`, `prices.py`, `assets.py`: dust levels, CoinGecko ids, DefiLlama names, token chains; CELO moved through its token contract read once as native CELO, left out of the all-token history (decision 6, flipped after the on-chain check of 2026-11-30). Verify: selftest — dust and price maps for every EVM chain, Celo native history with plain, token-interface and doubled moves, all-token history without the CELO contract.

## 2. Labels, bridges, UI

- [x] 2.1 Labels (decision 7): OpenSanctions, PoR maps, explorer chainid table; regenerate shipped PoR labels if feeds list the chains. Verify: selftest — addresses on the new networks kept with the right chain; `update-labels` summary counts them.
- [x] 2.2 Bridges and web (decision 8): L1 bridge contracts with sources in `known.json`, web chain picker and explorer links. Verify: selftest — a deposit into a listed bridge is a bridge outflow, the cross-chain search asks the new chains and reports an unread one, picker lists every chain.

## 3. Checks and docs

- [x] 3.1 Live check (owner's free key): `balance`, `profile`, `trace`, `tokens` on one active address per chain; Linea/Celo either read or the quota error shown. Verify: numbers in HANDOFF.md.
- [x] 3.2 Docs: `openspec/docs/architecture.md` chain table and change note, `README.md` chain list with the quota note and Celo, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian (no new host, so `security.md` unchanged). Verify: docs name each chain, its symbol and its free-tier status.
- [x] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no keys, 0 failed), `openspec validate add-free-evm-chains --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/free-evm-chains` into `main` when the owner asks.
- Later 4.9 changes: Abstract, Berachain, World Chain, Sei, HyperEVM, Monad (also free on Etherscan V2), Bitcoin Cash (Haskoin), Avalanche/Gnosis (Routescan or Blockscout).
