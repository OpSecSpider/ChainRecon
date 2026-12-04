# Tasks

## 1. Reading the Cosmos side

- [x] 1.1 `config.py`, new `fetchers/cosmos.py`: REST host, tx search with paging, total, page cap, merge of both queries, pacing, errors naming the host, not cached on error (decisions 1, 10). Verify: selftest with recorded answers — two pages merged, `total` stops paging, cap note, gRPC error body raised and not cached.
- [x] 1.2 New `ibc.py`: row parsing for `MsgSend`, `MsgMultiSend`, IBC out/in/refund, fees, skipped `MsgEthereumTx`, staking note, bech32 ↔ 0x (decisions 2, 3); channel client state, escrow derivation, denom traces (decisions 4–6). Verify: selftest — the two live transfers of `ethm16tmy…` give 4.23495 and 11.737 XRP to osmo102vq…w7pl on osmosis-1, fees 0.063; escrow of channel-3 = `ethm1krtrt…053p`; incoming transfer parsed from the recorded tx 9F59204A…; MsgEthereumTx dropped; unknown denom unpriced.

## 2. Into the history

- [x] 2.1 History assembly for `xrplevm`, `store.py` table `cosmos_txs` (store v26), incremental reads, `--offline` (decisions 3, 9). Verify: selftest — rows merged before dedupe and pricing, second run reads only newer pages, offline rebuild, upgrade from v25.
- [x] 2.2 `trace.py`, `steptrace.py`, `crosschain`, `verify.py`, `labels.py` escrow labels, `tokens` (decisions 5–8). Verify: selftest — IBC line both directions with chain name, no follow command, bank send followed, escrow labelled, verify sum without the note, note kept when capped or offline.

## 3. Checks and docs

- [x] 3.1 Live check: `profile`, `trace`, `tokens`, `verify` on 0xD2F6…0e14 (`xrplevm`) — balance 0.002 XRP explained by the two IBC transfers; one account with incoming IBC (e.g. `ethm1zkw5y8…d28`) and one with bank sends. Verify: numbers in HANDOFF.md.
- [x] 3.2 Docs: `README.md` (XRPL EVM rows in the key and chain tables, Cosmos-side section, roadmap line removed, host list), `openspec/docs/architecture.md` (host, store v26, `ibc.py`), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: host, rules and limits named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-xrpl-evm-cosmos-side --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
- Later: Axelarscan's record of both Axelar legs; reading Osmosis (the main IBC counterparty) if wanted.
