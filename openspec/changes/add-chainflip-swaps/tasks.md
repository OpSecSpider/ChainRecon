# Tasks

## 1. Recognising Chainflip transactions

- [ ] 1.1 Vaults (design 2): `labels/chainflip_vaults.json` with eth, arbitrum, bsc, tron Vaults from docs.chainflip.io and Bitcoin vaults from `tools/refresh_chainflip_vaults.py` (current vault = the change address of a recent BTC payout read at 4 s pacing; earlier ones walked back through each vault's first transaction, `--epochs` 40); curated `bridge` labels "Chainflip: Vault" (entity if GraphSense's ActorPack has Chainflip). Run the tool live and commit the file. Verify: selftest — addresses valid and unique per chain; `labels why` on the Ethereum Vault names the source; a Bitcoin vault has first/last seen.
- [x] 1.2 Marks (design 3): vault swap, channel deposit from the already-read history of the hop, BTC `OP_RETURN` version byte, payout, sweep. Verify: selftest — each mark on captured rows; channel deposit not marked when the pass-on goes elsewhere or happens before; THORChain memo not marked as Chainflip; channel address never joins a cluster.

## 2. Lookups and legs

- [x] 2.1 Fetcher (design 4): status API, hash forms per chain, `CHAINRECON_CHAINFLIP_URL` in `ENDPOINT_VARS`, `CHAINRECON_CHAINFLIP_PACE`, stop after 429/failure per run, shared `--max-swaps` across the three protocols. Verify: selftest — 404 and 400 are no record; 429 stops Chainflip and THORChain still asked; pacing with a fake clock; custom URL redacted.
- [x] 2.2 Legs (design 5): chain map, decimals table checked live against captured swaps (BSC USDT included; result in HANDOFF.md), refund, failed with reason, pending, chains not read. Verify: selftest on captured shapes; Polkadot leg has no command; Tron leg gives `--chain tron`.
- [x] 2.3 Store v18 (design 6): `chainflip_swaps`, trimmed answer, upgrade keeps v17 data. Verify: selftest — upgrade from a v17 file; second run zero requests; `--offline`; pending not stored.

## 3. Outputs

- [x] 3.1 `trace` both directions, `crosschain`, findings with method `chainflip-status`, case files (design 7). Verify: selftest — lines name Chainflip; payout line sends nothing; finding has no risk score and no label; hostile text inert in HTML and CSV.
- [x] 3.2 `chainflip ID` command (`--json`, `--offline`, refused address). Verify: selftest — id detection for EVM hash, BTC/Tron hash, swap id, channel id, address refused.

## 4. Live, docs, checks

- [ ] 4.1 Live on the owner's machine: `chainflip <hash>` for an ETH vault swap, an ETH channel deposit, a Tron channel deposit and a BTC vault swap; `trace` of an ETH sender through a channel address (depth 2) and of a BTC payout recipient `--direction in`; `--offline` re-run with 0 Chainflip requests; request counts and timing per host in HANDOFF.md; whether any FBI PSA 250226 Bybit address sent funds to a Chainflip Vault or channel address found in its history (chain data only, no address sent to Chainflip).
- [ ] 4.2 Docs: README (command, what is sent to chainflip-swap.chainflip.io, env variables, pacing, payouts are one-sided, chains not read), `openspec/docs/architecture.md` (host row, store v18), `openspec/docs/security.md`, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian.
- [ ] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, 0 failed), `openspec validate add-chainflip-swaps --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive and merge `feat/chainflip-swaps` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
