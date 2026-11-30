# Tasks

## 1. Reading the XRP Ledger

- [x] 1.1 `addresses.py`: classic `r…` validation with the XRPL alphabet and checksum, X-address decoding (main net only), `xrp` in `validate`. Verify: selftest — valid/invalid classic, X-address → address + tag, test-net X-address refused, no host contacted on a bad address.
- [x] 1.2 `fetchers/xrpl.py`: JSON-RPC client (xrplcluster.com or `CHAINRECON_XRPL_URL`, redacted, 0.5 s pacing, `api_version` 2, validated only), `account_info` (balance, flags, `actNotFound`), `account_lines`, `account_tx` paging with markers and `ledger_index_min`, errors as `XrplError`. Verify: selftest with stubbed HTTP — balance, not-found, error codes, 503, marker paging, page cap, URL secret never in error text.
- [x] 1.3 Rows (decisions 2–4): delivered amounts, value-moving types, failed transactions, partial flag, tokens as `<issuer>.<currency>`, hex currency decoding, DEX rows as `kind` `dex`, `dest_tag`/`source_tag`. Verify: selftest on fixture `account_tx` pages — partial payment, `tecPATH_DRY`, AccountDelete, CheckCash, EscrowFinish, cross-currency, OfferCreate crossing, hex code.

## 2. Wiring the chain in

- [x] 2.1 `chains.py`, `config.py`, `assets.py`, `prices.py`, `store.py`: `xrp` in `NON_EVM`, symbol, xrpscan.com links, CoinGecko `ripple`, XRP tokens (RLUSD), transfers columns `dest_tag`, `source_tag`, `partial` with store version bump, incremental reads by ledger. Verify: selftest — `--offline`/`--fresh`, second read asks after newest ledger, other chains' rows untouched by the bump.
- [x] 2.2 Destination tags and shared deposit accounts in `profile`, `trace`, `steptrace`, `report`/case JSON, web side panel (decision 5); DEX rows not counterparties. Verify: selftest — tagged edge, trace stops at a `requireDestinationTag` account, case JSON `dest_tag`, `/api/transfers` fields.
- [x] 2.3 `funder` as activator, `verify` and `balance` with the reserve (decisions 6, 9). Verify: selftest — activation from fixture, verify VERIFIED with locked reserve, balance shows spendable and reserved.
- [x] 2.4 THORChain on XRP (decision 10): `XRP` chain code, memo recognition in `Memos`. Verify: selftest — payout gives `trace r… --chain xrp`; an XRP payment with `=:BTC.BTC:bc1q…` memo asks Midgard about its hash only.
- [x] 2.5 Labels (decision 11): OFAC, GraphSense, OpenSanctions, Binance and HTX PoR keep XRP addresses; regenerate the shipped PoR labels with `tools/refresh_por.py`. Verify: selftest — every scenario of "XRP addresses from existing lists"; `update-labels` summary no longer skips XRP.

## 3. Checks and docs

- [x] 3.1 Live check (network, owner's machine): `balance`, `profile`, `trace`, `funder`, `verify` on an exchange deposit account and a small personal account; `update-labels` XRP counts; one THORChain swap to XRP if one can be found. Verify: numbers and outputs in HANDOFF.md.
- [x] 3.2 Docs: `openspec/docs/architecture.md` (chain table, xrplcluster.com, store columns), `openspec/docs/security.md` (new host, what is sent), `README.md` (XRP section: tags, partial payments, reserve, DEX not followed), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name host, endpoint variable, caps.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-xrp-chain --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/xrp-chain` into `main` when the owner asks.
- Later 4.9 changes: free-tier EVM chains (Linea, Mantle, Sonic, Unichain, Celo), Bitcoin Cash (Haskoin), Avalanche/Gnosis (Routescan or Blockscout); XRPL EVM sidechain and Axelar bridges.
