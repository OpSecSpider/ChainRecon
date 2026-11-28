# Tasks

## 1. Recognising MAYAChain transactions

- [x] 1.1 Routers (design 3): `tools/refresh_thorchain_routers.py --protocol mayachain` (current from `mayanode.mayachain.info`, earlier from sampled deposits' receipts on eth and arbitrum); `protocol` field in `labels/thorchain_routers.json`; curated `bridge` labels "MAYAChain: Router" (entity if GraphSense's ActorPack has MAYAChain); `EVM_ROUTER_CHAINS` from the file. Run it live and commit the file. Verify: selftest — every entry has a protocol, addresses 0x+40 hex and unique per chain; `labels why` on the current ETH MAYAChain router names the source; an arbitrum router row is marked.

## 2. Lookups and legs

- [x] 2.1 Protocol table and fetcher (design 1–2): base URL per protocol, `CHAINRECON_MAYA_MIDGARD_URL` in `ENDPOINT_VARS`, stop-after-failure per host, UTXO fall-through on "no record" only. Verify: selftest — ETH MAYAChain router row asks only MAYAChain; BTC `OUT:` unknown to THORChain found in MAYAChain with two requests; THORChain 503 does not fall through; both empty gives the two-protocol line; MAYAChain outage leaves THORChain lookups working; custom URL's path and query redacted.
- [x] 2.2 MAYAChain legs (design 4): asset map, stays-on-MAYAChain, `THOR.RUNE` leg, pending refund with reason, CACAO unit checked live against the pool price at a swap's height (result in HANDOFF.md). Verify: selftest on captured shapes; `maya1…` destination gets no "trace on" command; an `ARB.ETH` payout gives `--chain arbitrum`.
- [x] 2.3 Store v17 (design 5): `protocol` column, upgrade keeps v16 rows as THORChain, stored MAYAChain swap answers without a request. Verify: selftest — upgrade from a v16 file; second run makes zero requests.

## 3. Outputs

- [x] 3.1 `trace` both directions, `crosschain`, findings with method `mayachain-midgard`, case files (design 6). Verify: selftest — lines name the protocol; finding has no risk score and no label; hostile memo stays inert in HTML and CSV.
- [x] 3.2 `mayachain ADDRESS_OR_TXHASH` command (`--json`, `--pages`, the line saying the address is sent to MAYAChain's Midgard); `thorchain TXHASH` does not fall through. Verify: selftest — hash vs address detection incl. `maya1…`; "more swaps exist" at the page cap; `--offline` said.

## 4. Live, docs, checks

- [x] 4.1 Live on the owner's machine: `mayachain <hash>` of a public BTC→ETH swap; `trace` of its ETH payout address `--direction in` and of a BTC sender through an `OUT:`/deposit; `--offline` re-run with 0 Midgard requests; whether any FBI PSA 250226 Bybit address has MAYAChain swaps (`actions?address=…&type=swap`); request counts per host in HANDOFF.md.
- [x] 4.2 Docs: README (command, what is sent to midgard.mayachain.info, the env variable, chains not read), `openspec/docs/architecture.md` (host row, store v17), `openspec/docs/security.md`, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian.
- [x] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, 0 failed), `openspec validate add-mayachain-swaps --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive and merge `feat/mayachain-swaps` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
