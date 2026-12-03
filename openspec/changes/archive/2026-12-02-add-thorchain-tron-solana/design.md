# Design

## Decisions

1. **Memo is the proof, as on Bitcoin and XRP.** A Tron or Solana transaction is THORChain's only when its own memo starts with a THORChain prefix (`memo_kind`). A transfer to a vault without a memo is not marked (it may be a mistaken send); the vault label still names the address.
2. **Tron: marks from the whole native list.** `tron.native_page` items are decoded once: `raw_data.data` hex → text; when `memo_kind` matches, the hash is marked (`deposit`, `payout`, `other`) whatever the contract type. TRX rows carry the mark in the row (`thorchain`); a `TriggerSmartContract` item, which makes no TRX row, writes a mark-only entry to `thorchain_marks`. A TRC-20 row is matched by hash in `row_kind` through the stored mark, as stored Bitcoin rows are now.
3. **Tron USDT payouts through the vault list.** The receiver's native list does not hold them. For an incoming TRC-20 row whose sender is in `labels/thorchain_vaults.json` and whose hash has no mark yet, `tron.memo(tx_hash)` makes one `POST /wallet/gettransactionbyid`; the answer's memo is marked (also a "no memo" result, so it is asked once). The lookups count against the command's swap cap (`--max-swaps`); past the cap the row stays unmarked and the line says so. Only rows the trace draws are checked, not the whole history.
4. **Vault list shipped, not fetched.** THORNode's `/thorchain/vaults/asgard` lists the current vaults (5 active, 4 inactive on 2026-12-02), not retired ones, and fetching it at analysis time would be one more request per command. The list is shipped with its source URL and date and merged on update (old vaults stay); vaults seen as the counterparty of a memo-marked payout are not added automatically (that would be learning from untrusted data).
5. **Solana: `spl-memo` in `_parse_tx`.** The parsed instruction `program == "spl-memo"` gives the text; SOL rows of that transaction get `memo` and `thorchain`. getSignaturesForAddress also returns `memo`, but the parsed transaction is read anyway and is unambiguous.
6. **Hash spelling.** `midgard_txid(hash, chain)`: Solana signatures as they are; hex hashes without `0x`, upper-case. When matching a payout's `OUT:` memo to its inbound hash, compare case-insensitively only for hex. Stored swaps written before this change have only hex keys, so no migration.
7. **Store v23** clears `transfers` and `fetched` of tron (native asset only) and sol, so `thorchain_unmarked` does not report old rows as checked. TRC-20 rows are kept: their marks come from the native read.
8. **Labels.** Each shipped vault gets "THORChain: Vault" with the list's source, strength `published` (THORNode's own state); not a risk factor.

## Risks

- A retired vault missing from the list: its USDT payouts are not recognised (TRX and SOL payouts still are, by memo). README says so and how to refresh the list.
- TronGrid keyless rate limit: decision 3 adds at most `--max-swaps` calls per command, only for rows from vaults.
- A memo is untrusted text: cut to 200 characters and kept inert as today.
