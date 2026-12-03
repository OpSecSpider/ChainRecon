# Design

## Decisions

1. **One coinbase branch for every UTXO chain.** The `chain == "btc"` check in `transfers()` goes; `is_coinbase(tx)` decides. The row shape (spec mining-pools) is unchanged, so `heuristics.NOT_PAYMENTS`, profile, side panel, trace, clusters, funder and `/api/transfers` already handle it.
2. **BlockCypher marking.** In `_from_blockcypher`, an input with `output_index == -1` (or `prev_hash` all zeros) becomes `{"is_coinbase": True, "scriptsig": <script>, "prevout": None}`, the shape Esplora and `_from_haskoin` use. `_in_pairs` already ignores an input with no prevout value.
3. **Tags everywhere, payout addresses on Bitcoin only.** `coinbase_pool(tx, chain=…)`: the tag search runs on every chain, the payout-address match only when `chain == "btc"`. Tags stay literal text, case-insensitive, never patterns.
4. **No pool list of Litecoin's own.** litecoinspace.org names Litecoin miners through `/api/v1/mining/pools` (F2Pool, ViaBTC, Litecoinpool.org, …), but it is an API answer with no published file or licence. Pools absent from mempool's list stay "unknown miner"; a separate list can follow if cases need it.
5. **Dogecoin merge mining.** The Dogecoin coinbase script carries the height and rarely a tag; the pool's tag is in the parent chain's block. Reading the parent block would cost BlockCypher calls (about 100 an hour) and a second backend. Not done: Dogecoin block rewards are mostly "unknown miner", and README says why.
6. **Store v22** clears `transfers` and `fetched` for ltc, doge and bch. Bitcoin rows are kept (they already have coinbase rows since v19).
7. **Bitcoin unchanged.** Same rows, same pools, same reference cases. Selftest sections of mining-pools must pass as they are.

## Risks

- A busy Litecoin or Bitcoin Cash pool payout address now shows many "Block reward (unknown miner)" rows where it showed none. This is correct: they are its income, and `verify` reconciles.
- BlockCypher's history is the newest 200 transactions on Dogecoin, so `verify` on a Dogecoin miner stays limited by that depth, as for any Dogecoin address.
