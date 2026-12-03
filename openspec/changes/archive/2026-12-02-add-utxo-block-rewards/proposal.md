# Proposal

## Why

Roadmap item "Block rewards on Litecoin and Dogecoin" (README, Limits: "Block rewards are named on Bitcoin only"). The gap is worse than a missing name: on Litecoin, Dogecoin and Bitcoin Cash a coinbase transaction makes **no row at all**, so a miner's received total is wrong.

Reproduced on 2026-12-02 without keys: `chainrecon verify bitcoincash:qpsjfuc0kk2rl87psshthfn8c4p8kml0lczcghr586 --chain bch` is MISMATCH, received 1.92166568 vs 5.01622419 BCH. The difference, 3.09455851 BCH, is exactly the output of coinbase tx `4755fd97…ae91794` (block 979,999, tag "Rabid Pool SOLO").

Cause, in `fetchers/bitcoin.py` `transfers()`:

- The coinbase branch runs only for `chain == "btc"`. On other chains the transaction falls through to the payment path, where `total_in` is 0, so it is skipped.
- Haskoin (BCH) already marks the coinbase input (`_from_haskoin`), so only the chain check is in the way.
- BlockCypher (DOGE) does not get marked at all: its coinbase input is `{"output_index": -1, "script": "03d4e8620101", "script_type": "empty"}` with no address and no `output_value` (checked live on tx `ac7f36d3…0ae6e`, block 6,482,132). `_from_blockcypher` turns it into an empty prevout.
- Esplora (litecoinspace.org) gives `is_coinbase: true` as mempool.space does, same parser as Bitcoin.

## What Changes

- **Coinbase rows on ltc, doge and bch**, in the same shape as Bitcoin (spec mining-pools): `from` `coinbase`, `kind` `coinbase`, the value paid to the address, and `pool`. Counted in balances and `verify`, never a counterparty, graph node, cluster member or funder; `funder` reports newly mined coins. Every view already treats `kind` `coinbase` this way, so the views need no change of rule, only the chain check removed.
- **BlockCypher coinbase input** is marked `is_coinbase` with its `script` as `scriptsig`, so `is_coinbase()` and the tag search work on Dogecoin.
- **Pool naming on the other chains: by coinbase tag only.** mempool's list is Bitcoin's; its tags (F2Pool, ViaBTC, AntPool, …) are the same text that these pools write on Litecoin and Bitcoin Cash, but its payout addresses are Bitcoin addresses and say nothing on another chain. A tag that is not in the list gives "unknown miner".
- **Dogecoin is merge-mined** (AuxPoW): the pool's tag sits in the parent Litecoin block, and the Dogecoin coinbase script usually holds only the height. So most Dogecoin block rewards are "unknown miner". That is said in README, not worked around.
- **Store version 22:** stored ltc, doge and bch rows are re-read on next use (they never held coinbase rows), as version 19 did for btc.
- **CoinJoin and dead-end checks** stay Bitcoin-only; unchanged.

Not in scope: a Litecoin or Dogecoin pool list of its own (litecoinspace.org serves one through its API, but no published file or licence was found), and reading the parent block of a merge-mined Dogecoin block.

**New network host:** none. **No new API key, no new dependency, no new files under `~/.chainrecon`.** Dogecoin uses no extra BlockCypher calls: the coinbase transaction is already in the history read.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `mining-pools`: coinbase transactions are shown on Bitcoin, Litecoin, Dogecoin and Bitcoin Cash; outside Bitcoin the pool is named by tag only.

## Impact

`fetchers/bitcoin.py` (`_from_blockcypher`, `coinbase_pool`, `transfers`), `store.py` (v22), `selftest.py`, README (block rewards, Limits, Roadmap), `openspec/docs/architecture.md` (store v22), `ЛОКАЛЬНІ-ЗМІНИ.md`.
