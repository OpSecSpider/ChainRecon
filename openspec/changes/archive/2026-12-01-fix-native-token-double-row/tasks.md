# Tasks

## 1. Research

- [x] 1.1 On chain (Etherscan V2, 2026-12-01): Polygon 0x…1010 and Abstract 0x…800a token rows against `txlist` + `txlistinternal` on sampled addresses; Optimism and Mantle 0xdead…0000. Verify: counts in HANDOFF.md.

## 2. Code

- [x] 2.1 `NATIVE_TOKEN` gains Polygon (decimals 18); `_add_native_token` drops the halves through the coin contract (decisions 1, 2). Verify: selftest — a Polygon `transfer()` send seen from the sender and from the receiver gives one sender → receiver row; a contract-made send likewise; a plain send unchanged; Celo and Stable sections unchanged.
- [x] 2.2 `COIN_CONTRACT` with Abstract; the all-token history (read and stored) leaves those contracts out; native read of Abstract unchanged (decisions 3, 4, 5). Verify: selftest — Abstract token history without 0x…800a, `--token 0x…800a` still gives its rows, no extra request on an Abstract native read; tables in step.

## 3. Checks and docs

- [x] 3.1 Live check: `tokens` on Binance's Polygon wallet and on 0xcdda…05f2 on Abstract (no coin-contract row); native history of a Polygon address with `transfer()` sends (`--refresh`) shows the real counterpart. Verify: output in HANDOFF.md.
- [x] 3.2 Docs: `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: wording matches.
- [x] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate fix-native-token-double-row --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- [x] Archive, sync specs, merge into `main` and push when the owner asks.
