# Design

## Decisions

1. **The marker is the rule.** CashFusion writes `FUZ\0` and the session hash into an OP_RETURN of every round it builds (Electron Cash `tx_from_components`). The rule asks for the exact shape: an output of value 0 whose script is `6a 04 46555a00 20 <32 bytes>` (38 bytes), plus at least two inputs. A longer push, another prefix or a valued output does not match. Anyone can write the same bytes into a transaction of their own, but doing so only hides that transaction from clustering, which is what a fusion does anyway. So confidence is `high`.
2. **Where the marker is read.** `_from_haskoin` already turns an OP_RETURN output into `scriptpubkey_type` `op_return` with `scriptpubkey_asm` `OP_RETURN <data hex>`, where data is the concatenated pushes. The data alone loses the push lengths, so the rule checks the raw script. `_from_haskoin` keeps `pkscript` as `scriptpubkey` on OP_RETURN outputs, which is the Esplora field the rule already reads (`_script`). Esplora shapes (fixtures) carry `scriptpubkey` already.
3. **`detect(tx, chain)`.** `chain` defaults to `btc`, so Bitcoin callers and fixtures do not change. On `bch` the order is `cashfusion`, then `equal-output`. Wasabi and Whirlpool are not tried on `bch`: their start heights are Bitcoin heights and their script types are SegWit, which Bitcoin Cash does not have. `ltc` and `doge` still return None without checking.
4. **No denomination for CashFusion.** Fusion outputs are random amounts from tier-dependent distributions. The trace step shows protocol and transaction count, and the denomination part is left out as it already is for Wasabi 2 (`denomination` None).
5. **Haskoin gives no block height** in `_from_haskoin` (`status` has none), so `detect` treats the transaction as newer than every start height. That is harmless on `bch`, because neither `cashfusion` nor `equal-output` has a start height.
6. **Cluster confidence on BCH = BTC rule.** With fusions and equal-output rounds recognised, the remaining risk on Bitcoin Cash is the same as on Bitcoin: a wide transaction that is a CoinJoin no rule knows. The 20-input `wide` rule already covers that. A small fusion with fewer than 20 inputs is still caught by its marker.
7. **Store v24.** Delete `transfers` and `fetched` rows of `bch`, and delete `clusters` / `cluster_members` with chain `bch` and method `common-input`, because members linked through a fusion cannot be told apart afterwards. Seeded mixer clusters are not on Bitcoin Cash; the delete still skips rows with `seed_entity` set. As of 2026-12-02 the owner's store holds 4 BCH clusters.
8. **Licence.** Electron Cash is MIT. Only the protocol's byte format is used, re-implemented in our own words. It is recorded in `licenses-third-party/electron-cash/` (LICENSE-MIT, NOTICE) as the source of the marker, the same way Dumplings is cited for the Bitcoin rules.

## Risks

- A fusion's inputs are all P2PKH in the protocol as written, but the rule does not check input types, so a future version that allows P2SH would still be recognised.
- CashShuffle rounds from 2019–2020 were not checked against a live transaction while writing this proposal. Task 3.1 looks for one. If the generic rule misses them, that is recorded and not fixed here.
- Re-reading BCH histories costs Haskoin calls on first use after the upgrade. Haskoin answers 429 on bursts, which the fetcher already retries.
