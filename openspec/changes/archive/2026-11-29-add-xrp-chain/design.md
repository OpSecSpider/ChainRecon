# Design

## Context

ChainRecon reads EVM chains, Bitcoin-like UTXO chains, Tron, Solana and TON, each through one fetcher that returns the normalized row `{from, to, value, timestamp, hash, symbol, contract?}` (`chains.py`). XRP is account-based like Tron, but has three things the other chains do not: destination tags on shared deposit accounts, partial payments, and a reserve that locks part of every balance. Survey of 2026-11-29 in proposal.md.

## Decisions

1. **Host: xrplcluster.com, replaceable.** Full history, non-commercial, no stated limits; Ripple's s1/s2 ask not to be used for sustained use. `CHAINRECON_XRPL_URL` points at the user's own `rippled`/Clio or another server and is redacted in errors like `CHAINRECON_SOLANA_RPC`. Requests 0.5 s apart; `api_version: 2`; only `validated` ledgers. Measured during task 2.1 (2026-11-29): xrplcluster.com meters "units" — `RateLimit-Policy` 2,000 per 10 s, 10,000 per 60 s, 500,000 per hour — and `account_tx` costs about 7 units per transaction (10 rows 47 units, 200 rows 1,364), `account_info` 1. A 1,000-row page alone spends 70% of the minute, so on xrplcluster.com pages are 200 transactions, 9 s apart (5 pages ≈ 40 s); an own server takes 1,000 a page. A spent quota (`tooBusy`, "retry in ~N ms") is waited out up to 90 s, twice; error answers are never cached.

2. **Received amount is `delivered_amount`.** Never `Amount`/`DeliverMax`. Rows are built per account from the metadata: the receiving side gets `delivered_amount`; the sending side's amount for an XRP payment is its `AccountRoot` balance drop minus `Fee`, for a token payment the delivered token amount (cross-currency payments note both sides: "paid 105 XRP, delivered 50 USD"). `tfPartialPayment` (0x00020000) sets `partial`. A non-`tesSUCCESS` result makes no row; its fee still counts for `verify`.

3. **Value-moving types.** `Payment`, `AccountDelete`, `CheckCash`, `EscrowFinish`, `PaymentChannelClaim` make transfer rows. `OfferCreate` crossings and `AMMDeposit/AMMWithdraw/AMM swaps` make a `kind` `dex` row on the account (asset in → asset out) that is not a counterparty, like CoinJoin and coinbase rows (`heuristics.is_payment`). `TrustSet`, `AccountSet`, NFT types make no row.

4. **Tokens.** Contract `<issuer>.<currency>`; 3-letter codes as-is, 40-hex codes decoded when printable ASCII. `assets.py` gains XRP tokens (RLUSD with Ripple's issuer, plus the major issuers of USDT/USDC on XRPL if listed by their issuers). An unlisted issuer's token is never priced, and a code equal to a listed symbol is an imitation (same rule as `spam.py` on EVM).

5. **Destination tags.** Rows carry `dest_tag`/`source_tag` (new columns in `transfers`, store version bump; other chains NULL). `account_info.account_flags.requireDestinationTag` is read once per account per command (cached an hour like other lookups) and makes the account a shared deposit account: the trace does not expand it (its other customers are not the case), the edge shows the tag, and the report keeps it. An account without the flag but with many distinct incoming tags is said as "receives tagged deposits" without stopping the trace.

6. **Funder = activator.** The oldest `account_tx` page (`forward: true`, `limit: 1`) gives the activation; its metadata has `CreatedNode` `AccountRoot` for the account. One request, no walk.

7. **Paging and storage.** Newest first with `marker`, 200 per page on xrplcluster.com and 1,000 on an own server (decision 1), `--history-pages` 1–20 (default 5, same flag as EVM/Tron). Stored rows are reused; the next online read asks `ledger_index_min` = newest stored ledger + 1 and appends (as the Tron incremental reads). A cut history is said.

8. **Addresses.** Base58 with the XRPL alphabet (`rpshnaf39wBUDNEGHJKLM4PQRST7VWXYZ2bcdeCg65jkm8oFqi1tuvAxyz`), version byte 0x00, 20-byte account ID, 4-byte double-SHA-256 checksum. X-addresses (XLS-5d): prefix 0x05 0x44 main net (0x04 0x93 test net, refused), account ID, tag flag, 64-bit tag, checksum. Case-sensitive.

9. **Reserve.** `verify` reconciles received − sent − fees against the balance and reports base reserve (1 XRP, read from `server_info` `validated_ledger.reserve_base_xrp` when available) and owner reserve as locked. `balance` shows spendable and reserved.

10. **THORChain on XRP.** Midgard's chain code `XRP` maps to `xrp`, so payouts get a trace command. An XRP payment's `Memos[].MemoData` (hex) decoded to text goes through `thorchain.memo_kind` like an OP_RETURN; a match asks Midgard about the transaction hash only.

11. **Labels.** `XRP` added to `OFAC_TICKERS`, `TAGPACK_CURRENCIES`, OpenSanctions currency map, `BINANCE_NET` and `htx_chain`. Keys are classic addresses; a tag in a list is dropped from the key (an exchange's deposit tag is not an address).

## Risks

- xrplcluster.com is a community cluster; if it goes away the user sets `CHAINRECON_XRPL_URL`. Errors never show as empty history.
- Busy exchange accounts have millions of transactions; the page cap and the shared-deposit stop keep reads bounded.
- Cross-currency and DEX accounting is approximate on the sending side; rows say "paid … delivered …" instead of inventing a single amount.
