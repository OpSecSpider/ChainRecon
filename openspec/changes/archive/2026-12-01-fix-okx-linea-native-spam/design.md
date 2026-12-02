# Design

## Context

`bulk.import_okx` reads `(network, address)` rows from OKX's zip and keeps a row only when `OKX_NETWORKS` maps its network; unmapped rows are dropped silently (only validators and bad checksums are counted). `spam.verdict` calls a token a counterfeit when its ticker (look-alike letters folded) equals a known token's symbol on that chain but not its contract, or equals `_NATIVE[chain]`.

## Decisions

1. **Survey first, then map.** Download the current OKX file once (the normal `update-labels --okx` path), list every network name with its row count, and map each name that is a chain in `config.CHAINS` or a non-EVM chain ChainRecon reads. The list and counts go into HANDOFF.md. Names are mapped explicitly; no `ETH_` prefix stripping (`ETH_LINEA` is Linea, but a rule like that would also turn any future `ETH_X` into chain X unchecked).
2. **Skipped networks are counted.** The import summary adds "N rows on networks ChainRecon does not read" next to validators and bad addresses, so the next rename shows up as a jump in that number. Network names are not printed (they come from the file).
3. **`_NATIVE` per chain from one table.** Every chain in `config.CHAINS` gets its coin's ticker (ETH for the ETH L2s, BNB, POL, MNT, S, CELO, BERA, SEI, HYPE, MON, XPL, AVAX…), each checked against the chain's docs or a live read. A selftest asserts that every `config.CHAINS` key has an entry, so a new chain cannot be added without one.
4. **The coin's own token contract is allowed.** `_NATIVE_CONTRACTS[chain]` lists the contracts that legitimately carry the coin's symbol on that chain (CELO 0x471e…a438 on Celo; Polygon's 0x…1010 system contract, Mantle and Stable to be checked). A token from one of those contracts is not a counterfeit. Wrapped coins (WETH, WBNB…) have other symbols and are not affected.
5. **Legacy tickers.** Polygon also gets MATIC (the coin's old ticker; the system contract still answers it). Other renames only when a chain's docs name one.

## Risks

- A chain whose gas coin is a token (Stable's USDT0) could have its real coin hidden if the contract list misses it; the selftest for decision 4 runs `verdict` on each listed contract, and the live check runs `tokens` on a busy wallet per such chain.
- Re-importing OKX changes the label count; the before/after numbers go into HANDOFF.md.
