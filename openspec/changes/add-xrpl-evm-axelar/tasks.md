# Tasks

## 1. XRPL EVM in

- [x] 1.1 `config.py`, `fetchers/etherscan.py`: `KEYLESS_EVM_APIS` replacing `ROUTESCAN_CHAINS` (decision 2); Blockscout status 2 and 429 (decision 3); `xrplevm` in `config.CHAINS` with symbol, explorer, dust, CoinGecko `ripple`, DefiLlama `xrplevm`, web picker (decisions 1, 5). Verify: selftest — routing without key or chainid, per-host pacing, status 2 not cached, Avalanche sections unchanged, per-chain map completeness; `chainrecon chains` lists XRPL EVM as keyless.
- [x] 1.2 XRP as native token and Axelar mint rows (decision 4). Verify: selftest — 0xEeee row read as native once, left out of tokens, mint row inside ITS `execute` shown from ITS, other mint kept from 0x0; live: whether a plain native send also makes a 0xEeee row (result in HANDOFF.md).

## 2. Axelar

- [x] 2.1 `tools/refresh_axelar.py`, `labels/axelar.json`, licence note; bridge labels on every mapped chain (decision 6). Verify: selftest — chain-name map covers every mapped chain in the file, labels with source, XRPL account labelled.
- [ ] 2.2 `axelar.py`: XRPL memo decoding, `interchainTransfer` and `execute` payload decoding (decisions 7–9), with recorded answers from the live transactions in proposal.md. Verify: selftest — 12 XRP to rfmS3… → xrplevm 0xd2f6…0e14, fee 0.2, arrival 11.8; 0x94f4…87e6 → xrp rhnu1DRT…gfk; execute 0x589c…2430 → source xrpl rfFc99…WBum; unknown type not followed; bad address not followed.
- [ ] 2.3 Trace, step trace, store (decisions 10–12): lines, findings, follow commands, `axelar_links` table (store v25), cap, `--offline`. Verify: selftest — trace lines both directions, offline reuse, cap note, store upgrade from v24.

## 3. Checks and docs

- [ ] 3.1 Live check: `profile`, `trace`, `tokens`, `verify` on 0xD2F6…0e14 (`xrplevm`), `trace` on rfFc99…WBum (`xrp`) through Axelar, `trace` on 0x16A4…f316 (`xrplevm`) to the XRP Ledger. Verify: numbers in HANDOFF.md.
- [ ] 3.2 Docs: `README.md` (chain table, Axelar section, roadmap line removed), `openspec/docs/architecture.md` (hosts, store v25, Axelar), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: chain, host, rules named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-xrpl-evm-axelar --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
- Later: Axelarscan's record of both legs (new host), token-contract `interchainTransfer`, GMP messages; the paused add-blockscout-fallback rebased onto `KEYLESS_EVM_APIS`.
