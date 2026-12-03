# Proposal

## Why

README, Limits: "THORChain deposits on Tron and Solana are not recognised yet". THORChain runs pools on both chains (checked live 2026-12-02 on gateway.liquify.com: `TRON.TRX`, `TRON.USDT-TR7N…`, `SOL.SOL`; inbound vaults `TLy6cKtp…` and `CJ6oM1Nw…`). ChainRecon already shows a payout *to* Tron or Solana with a trace command, but a trail that reaches THORChain *from* Tron or Solana stops at a vault address, and a payout seen from the receiving side on these chains is a plain transfer.

How THORChain transactions look on chain (checked live 2026-12-02):

- **Tron, TRX deposit:** `TransferContract` to the vault, memo as hex in `raw_data.data` (tx `e5733b35…`: `=:TRON.USDT:TQhT…`).
- **Tron, USDT deposit:** `TriggerSmartContract` on the USDT contract (`a9059cbb` to the vault), memo in `raw_data.data` (tx `6018bb0b…`: `=:tr:TY49…`). The account's `/transactions` list holds it (the account signed it), but `trx_row` drops it because it moved no TRX, so its memo is lost today.
- **Tron, payouts:** the vault signs; memo `OUT:<inbound hash>` in `raw_data.data` (tx `ee4ea4f0…`). A TRX payout is in the receiver's `/transactions` list. A USDT payout is **not** (receiver `TRmSZRaM…`, payout `2aa69e89…`): only the `/transactions/trc20` row, which carries no memo, from vault `TNkwNyP1…`.
- **Solana:** a `system` transfer to the vault plus an `spl-memo` instruction in the same transaction (deposit `N5Q6iYGB…`: `=:s:0xbbE0…`; payout `5sJo7T33…`: `OUT:C62CAB3F…`). The fetcher already reads the parsed transaction, so the memo costs no request.
- **Midgard and Solana hashes:** Midgard finds `actions?txid=N5Q6iYGB…` only with the original case; the upper-cased hash returns nothing. `midgard_txid()` upper-cases every hash today, which would break every Solana lookup.

## What Changes

- **Tron memos** (spec thorchain-swaps): every item of the native `/transactions` read whose `raw_data.data` is a THORChain memo is marked by its hash — also a USDT call that makes no TRX row — so the TRC-20 row with the same hash is recognised as a deposit. Marks are stored as today (`thorchain_marks`) and used under `--offline`.
- **Tron USDT payouts:** an incoming TRC-20 row from an address in a shipped THORChain vault list (`labels/thorchain_vaults.json`, Tron and Solana addresses of THORNode's asgard vaults, active and inactive, with source and date) is checked with one TronGrid `gettransactionbyid` for its hash; only an `OUT:`/`REFUND:` memo marks it. Rows from other senders cost nothing. Same per-command cap as swap lookups.
- **Solana memos:** `spl-memo` text of a transaction marks its SOL rows, as on XRP.
- **Hash spelling per chain:** `midgard_txid` keeps a Solana signature as it is (base58 is case-sensitive); hex hashes are still upper-cased. Stored swaps keyed by the right spelling.
- **Vault labels:** the shipped vaults get the label "THORChain: Vault" (Tron, Solana), like routers, so a trace that stops there says what it is even without a memo.
- **Store version 23:** stored tron and sol native rows are re-read on next use (they hold no marks).

Not in scope: SPL tokens on THORChain (no Solana token pool exists), MAYAChain on Tron/Solana (no such chains in its Midgard), refreshing the vault list automatically (a shipped list keeps analysis keyless and adds no host; README says how to update it).

**New network host:** none (TronGrid, the Solana RPC and gateway.liquify.com are already used). **No new API key, no new dependency.** What leaves the machine is unchanged in kind: Midgard gets THORChain transaction hashes only; TronGrid gets a transaction hash, as it already does.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `thorchain-swaps`: THORChain deposits and payouts are recognised on Tron (TRX and USDT) and Solana; Solana hashes are sent to Midgard with their own case.

## Impact

`thorchain.py` (`MEMO_CHAINS`, `midgard_txid`, vault list), `fetchers/tron.py` (memo from `raw_data.data`, marks for non-TRX items, `gettransactionbyid`), `fetchers/solana.py` (`spl-memo`), `chains.py` (Tron native read keeps marks), `store.py` (v23), `labels/thorchain_vaults.json` (new), `labels/labels.py`, `selftest.py`, README, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
