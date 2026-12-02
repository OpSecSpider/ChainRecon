# Tasks

## 1. OKX network names

- [x] 1.1 Download the current OKX file, list every network name with its row count; decide the mapping (decision 1). Verify: list and counts in HANDOFF.md.
- [x] 1.2 `OKX_NETWORKS` gains the found spellings (`ETH_LINEA` → linea, `DOGE` → doge, `LTC` → ltc); `import_okx` counts rows on unread networks and prints the count (decision 2). Verify: selftest — a zip with `ETH_LINEA` rows imports them as linea; a row on an unknown network is counted and not stored; the summary names no network.

## 2. Counterfeit coin on every chain

- [x] 2.1 Check each chain's coin ticker and whether it has a token contract on its own chain (docs or live read); record in HANDOFF.md (decisions 3, 4, 5).
- [x] 2.2 `spam._NATIVE` for every chain, `_NATIVE_CONTRACTS` exceptions, MATIC on Polygon. Verify: selftest — every `config.CHAINS` key has an entry; "BNB" on bsc, "ETH" on base, "POL"/"MATIC" on polygon from an unknown contract are counterfeits; CELO from its own contract on celo is not; existing sections unchanged.

## 3. Checks and docs

- [x] 3.1 Live check: `update-labels --okx` before/after counts (Linea rows now stored, skipped count printed); `label` on an OKX Linea address; `tokens` on a busy wallet on Celo and on any chain with a coin contract shows the real coin. Verify: output in HANDOFF.md.
- [x] 3.2 Docs: `README.md`, `openspec/docs/architecture.md` if it covers the counterfeit rule, `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: wording matches.
- [x] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate fix-okx-linea-native-spam --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` and push when the owner asks.
