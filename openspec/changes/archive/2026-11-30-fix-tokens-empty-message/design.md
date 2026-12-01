# Design

## Context

`chains.token_holdings` reads the all-token history (`transfers(asset=*)`, store first, paged on EVM chains), sums in − out per contract and keeps tokens whose net is above 1e-9. `cli.tokens` prints the cut line (from `history_cut(address, chain, "*")`) and then either the table or "No token transfers found…" when the list is empty. Three different situations end in that one line: no transfers, transfers whose nets are all ≤ 0, and a UTXO chain.

## Decisions

1. **Counts from the same read.** `token_summary` builds the per-token aggregate once and returns `{"holdings": [...], "transfers": len(rows), "tokens": len(agg)}`; nothing is read twice. `token_holdings` is a one-line wrapper so the selftest stubs and `drain.py` keep working.
2. **UTXO checked in the CLI** with `chains.is_utxo` before reading, so no request is made; the chain's display name comes from `bitcoin.NETWORKS` (Bitcoin, Litecoin, Dogecoin).
3. **Wording uses only ChainRecon's numbers** — counts, no token symbol or name from the chain (same rule as the cut note).
4. **Spam rows count** in `transfers` and `tokens`: they were read; hiding them is the table's job.

## Risks

- A wallet whose only positive tokens are all dust-sized (net ≤ 1e-9) shows the new line, which is correct for what is displayed.
