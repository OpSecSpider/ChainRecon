# Tasks

## 1. Detection

- [x] 1.1 `coinjoin.detect(tx, chain="btc")`: protocol `cashfusion` ("CashFusion", confidence `high`, no denomination) for an output of value 0 with script exactly `6a0446555a0020` + 32 bytes and at least two inputs; on `bch` try `cashfusion`, then `equal-output`; Wasabi and Whirlpool stay `btc` only. `_from_haskoin` keeps `pkscript` as `scriptpubkey` on OP_RETURN outputs. Verify: selftest with a fixture of tx `cbe2290b…3d917c42` in Haskoin shape (recognised), the same with a 33-byte push, a `FUZ\1` prefix or a valued marker output (not recognised), a CashShuffle-like equal-output fixture on bch (`equal-output`), and every existing Bitcoin fixture unchanged.
- [x] 1.2 `fetchers/bitcoin.py`: `transfers`, `co_inputs` and `cluster` call `detect` on `bch` too; rows of a fusion carry `kind` `coinjoin`, protocol `cashfusion`, confidence `high`. Verify: selftest on transfers (rows marked, `verify` still reconciles), trace (terminal step "CoinJoin (CashFusion, 1 tx)") and cluster (round skipped and counted) over bch fixtures.

## 2. Clusters and store

- [x] 2.1 `cluster._confidence` and `render.coinjoin_cluster_note`: Bitcoin Cash uses the Bitcoin rule and note; the "not detected on Bitcoin Cash" wording is gone; Litecoin and Dogecoin unchanged. Verify: selftest on a bch cluster with only narrow links (`high`), with a wide non-CoinJoin link (`medium`), and the ltc note.
- [x] 2.2 Store v24: delete bch `transfers` and `fetched`, and bch `common-input` clusters with their members (not those with `seed_entity`). Verify: selftest upgrading a v23 store that holds bch, btc rows and bch, btc clusters; only the bch rows and the bch cluster are gone.

## 3. Checks and docs

- [ ] 3.1 Live check without keys: `trace` and `cluster --chain bch` on an input address of tx `cbe2290b…3d917c42`; look for one CashShuffle round (2019–2020) and run `detect` on it. Write the results in HANDOFF.md.
- [ ] 3.2 Docs: README (CoinJoins on Bitcoin Cash, roadmap line removed, cluster confidence), architecture (store v24, the rule), `ЛОКАЛЬНІ-ЗМІНИ.md`, `licenses-third-party/electron-cash/` (LICENSE-MIT, NOTICE: marker format only). Full checks: selftest offline with no keys, 0 failed; `openspec validate add-cashfusion-detection --strict`; `openspec validate --specs --strict`.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
