# Design

## Context

`chains.NATIVE_TOKEN` (Celo, Stable) makes `_evm_native` read a third list — `tokentx` of the coin's contract — and add each row as a native row unless a normal or internal row already has the same hash, sender, receiver and amount (`_add_native_token`). `_evm_token` leaves that contract out of the all-token history. `spam._NATIVE_CONTRACTS` already lists Polygon's 0x…1010 and Abstract's 0x…800a as the coin's own contracts, so neither is a counterfeit; they are just shown twice.

## Decisions

1. **Polygon is a `NATIVE_TOKEN` chain.** Checked on chain 2026-12-01 (HANDOFF.md 1.1): all 147 token rows of 0x…1010 on four sampled addresses were `transfer()` calls to the system contract with the amount as transaction value; none had a native row with the same sender and receiver, every one had native rows through 0x…1010 with the same hash and amount. Plain POL sends (Binance's 0xf977…acec, 29 in the window) have no token row. Decimals 18.
2. **A token row replaces the halves through the coin contract.** For each coin-contract token row (hash h, sender f, receiver t, amount v), drop normal or internal rows of hash h and amount v (at the token's precision) that go f → contract or contract → t, then add the token row unless the same move is already there. The address sees its real counterpart. Done in `_add_native_token`, so it holds for Celo and Stable too, where no such halves were seen (Celo's token-interface moves carry transaction value 0; Stable's are plain sends).
3. **Abstract: left out of tokens, not read as native.** Its native lists already hold every move; the token list adds only bootloader refunds (fee change, not a move) and times out on busy addresses, so reading it would make native reads fail where they work today. A second table, `COIN_CONTRACT` (chain → contract), names contracts the all-token history leaves out; it holds every `NATIVE_TOKEN` entry plus Abstract. Asking for the contract by `--token` still gives its rows.
4. **Old stored rows.** Stored Polygon native histories keep the halves until re-read with `--refresh`; stored all-token histories with 0x…1010 or 0x…800a rows are filtered when shown (the same filter as the read), so `tokens` is fixed without a refresh.
5. **Selftest keeps the tables in step**: every `COIN_CONTRACT` entry is in `spam._NATIVE_CONTRACTS`; every `NATIVE_TOKEN` entry is in `COIN_CONTRACT` and has decimals.

## Risks

- A contract that calls 0x…1010 `transfer()` with value from inside another call: the halves are contract → 0x…1010 and 0x…1010 → receiver, the token row contract → receiver; the same rule applies (covered in selftest).
- Polygon native reads cost one more list; the dust and limit rules already apply to that list as on Celo.
