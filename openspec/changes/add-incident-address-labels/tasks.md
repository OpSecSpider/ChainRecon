# Tasks

## 1. Rows from law-enforcement citations

- [x] 1.1 `hacks.le_rows()` (design 1, 2, 4): blocks whose source is a `law-enforcement` or `court` source of the record; optional block field `"labels": false` (validated, boolean); row columns as `bulk.imported_rows`; name rule; check each of today's four block roles is attacker-side (result in HANDOFF.md). Verify: selftest — 967 rows from today's catalogue (binance 628, bybit 51, harmony 255, stake 33); a victim-source block and a `"labels": false` block give none; known.json `incident` entries give none; Harmony name stops at `;`.
- [x] 1.2 Lookup (design 2, 3): `bulk.imported_rows` returns the built-in rows with `hidden`, also without a labels database; `LIST_ORDER` `hacks-le` 6. Verify: selftest — a Bybit PSA address is labelled `hacks-le` type scam; with an OFAC row on the same address the OFAC row is shown; known.json wins; hidden row → unlabelled again.

## 2. Risk

- [x] 2.1 `risk.official_entries` (design 5): `hack` and `dprk` with basis; none when hidden; DPRK only for a law-enforcement attribution. Verify: selftest — Bybit address risk 100 with `dprk` and `hack`; same under a curated `known.json` exchange label; a record attributed to a non-DPRK actor gives `hack` only; the exposure check reports a 0.0001 ETH payment to a Bybit PSA address as "DPRK-attributed".

## 3. Outputs

- [x] 3.1 `labels why`, `hacks show`, case note (design 6). Verify: selftest — incident line says "labelled (law-enforcement source)" for a block address and stays context only for a name link; `hacks show bybit-2025` marks the 51 rows as labelling; hostile role text inert in HTML case files.
- [ ] 3.2 Reference cases (design 7): `refresh_reference_cases.py --expect` for bybit-2025, dmm-2024, ronin-2022; review any diff. Verify: selftest section 74 passes; diff (or none) in HANDOFF.md.

## 4. Live, docs, checks

- [ ] 4.1 Live on the owner's labels database (no network): `label` and `labels why` on a Bybit, a Binance and a Harmony address; `hacks show stake-2023` (FBI list and `hacks-le` both present); `profile --offline` of an address with stored transfers to a PSA address; counts per incident in HANDOFF.md.
- [ ] 4.2 Docs: README (hack incidents section: which citations label, how to hide or correct), `openspec/docs/architecture.md` (Labels, lookup order, resource limits), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian.
- [ ] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, 0 failed), `openspec validate add-incident-address-labels --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive and merge `feat/incident-address-labels` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
