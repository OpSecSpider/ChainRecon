# Tasks

## 1. Chains in

- [x] 1.1 `config.py`, `chains.py`, `spam.py`, `prices.py`: eight chains with chainids, symbols, explorers, dust, CoinGecko and DefiLlama ids (decisions 1–3). web picker and explorer maps moved here from 2.2 (the completeness checks of add-free-evm-chains require them). Verify: selftest — each chain's id, symbol, links, dust, price ids; the existing per-map completeness checks pass; `chainrecon chains` lists them.
- [x] 1.2 Stable's USDT0 as `NATIVE_TOKEN` (decision 4). Verify: selftest — native send seen in both lists kept once (18 vs 6 decimals), value-0 token move kept, all-token history without USDT0, asset list shows USDT0 (native).

## 2. Labels, bridges, UI

- [x] 2.1 Labels (decision 5): eth-labels chainids and explorer pattern, wallet-attribution, OKX, OpenSanctions, PoR maps; Binance reserve wallets on these chains into `known.json`. Verify: selftest — rows kept with the right chain; shipped count.
- [ ] 2.2 Bridges and web (decision 6): L1 bridge contracts from the projects' own docs where they exist; web picker and explorer maps. Verify: selftest — bridge labels, picker lists every chain.

## 3. Checks and docs

- [ ] 3.1 Live check (owner's free key): `profile`, `trace`, `tokens`, `verify` on one active address per chain; on Stable whether fee events appear as rows. Verify: numbers in HANDOFF.md.
- [ ] 3.2 Docs: `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: each chain, symbol and note named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-more-free-evm-chains --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
- Later: Katana (shared quota), Taiko, XDC, Fraxtal, MegaETH, BTTC, Memecore if wanted; Bitcoin Cash; Avalanche/Gnosis via Routescan or Blockscout.
