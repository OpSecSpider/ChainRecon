# Tasks

## 1. Labels

- [ ] 1.1 Run `tools/refresh_por.py binance` again, then `--write`. Verify: the diff of `known.json` is only additions after the last Binance label, and the counts match the dry run (or the changed feed, recorded in HANDOFF.md). `chainrecon labels audit` reports no invalid addresses and no labels without a source.
- [ ] 1.2 Selftest section: one new wallet per chain (EVM, BTC, LTC, DOGE, Tron, Solana, TON) looks up as a Binance reserve wallet with entity `binance` and source kind `self-published`. The Binance family count is 583, or whatever 1.1 recorded. Update any existing count that changed. Verify: selftest passes.

## 2. Checks and docs

- [ ] 2.1 Live check: `labels why` and `profile` on a few new wallets (one EVM, one TON, one BTC) show the label and some history. Verify: output in HANDOFF.md.
- [ ] 2.2 Docs: `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: the counts match.
- [ ] 2.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate refresh-binance-por --strict`, `openspec validate --specs --strict`, HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
