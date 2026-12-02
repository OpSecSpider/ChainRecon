# Design

## Decisions

1. **One sentinel per script type, not per script.** `script:p2pk`, `script:multisig`, `script:op_return`, `script:nonstandard`. A P2PK key or a multisig script could be its own pseudo-address, but ChainRecon cannot read the history of either. As a node it would look traceable when it is not. Per-type sentinels keep the totals right and the views honest. The pubkey or script hex stays out of rows; the txid is enough to look it up.
2. **Same treatment as coinbase rows.** `kind` `script` joins `NOT_PAYMENTS` (`heuristics.py`) and the duplicated list in `chains.py:1120`, so there is one rule: counts in balances and `verify`, never a counterparty, node, cluster member or funder. Funder search does not stop at a script row. It reports "first funds came from a P2PK output (no address)" only when that row is the earliest incoming one, the same way it reports newly mined coins.
3. **Shares over all inputs.** An outgoing transaction: share = address's inputs / all inputs, and the fee = all inputs − all outputs. An incoming transaction: each addressed funder gets value × its input / all inputs, and the address-less inputs get their share as a `script:<type>` row. The sum of incoming rows still equals what the address got.
4. **Zero-value outputs stay skipped**, as now (`v <= 0`). A plain OP_RETURN memo with no value makes no row. THORChain and Chainflip memo parsing does not change.
5. **CoinJoin rows**: an address-less output inside a CoinJoin round gets the CoinJoin mark like the other rows of that transaction.
6. **`change()`** already sums only the address's own outputs, so its result is unchanged. Its "sent" share now uses all inputs (decision 3).
7. **Store v21** clears `transfers` and `fetched` for btc, ltc, bch, doge, as v19 did for btc. A few re-reads are cheaper than showing totals that are known to be wrong.

## Risks

- Early-era addresses with many P2PK rows now show a large "script" line where they used to show nothing. This is correct, and the profile wording has to make clear the money went to a key, not to an address.
- BlockCypher may return a derived P2PKH address for P2PK outputs. If it does, Dogecoin would show a counterparty that the other backends show as `script:p2pk`. Task 1.1 checks this on one live transaction and either maps it to `script:p2pk` or writes the difference down.
