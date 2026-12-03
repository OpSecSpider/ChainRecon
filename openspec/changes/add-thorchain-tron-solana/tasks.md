# Tasks

## 1. Recognition

- [ ] 1.1 `thorchain.py`: `MEMO_CHAINS` gains `tron` and `sol`; `midgard_txid(hash, chain)` keeps Solana signatures as they are; `labels/thorchain_vaults.json` (Tron and Solana asgard vaults from THORNode, source and date) with a loader and "THORChain: Vault" labels. Verify: selftest on hash spelling (hex upper, base58 unchanged), vault loading, labels.
- [ ] 1.2 `fetchers/solana.py`: `spl-memo` text marks the transaction's SOL rows (`memo`, `thorchain`). Verify: selftest with fixtures of deposit `N5Q6iYGB…` (`=:s:…`) and payout `5sJo7T33…` (`OUT:C62CAB3F…`); unrelated memo gives no mark.
- [ ] 1.3 `fetchers/tron.py` and `chains.py`: memo from `raw_data.data` for every native item; TRX rows carry the mark, other items write mark-only entries; `tron.memo(hash)` via `gettransactionbyid` for incoming TRC-20 rows from a shipped vault, within `--max-swaps`; store v23 re-reads tron native and sol rows. Verify: selftest with fixtures of `e5733b35…` (TRX deposit), `6018bb0b…` (USDT deposit by TriggerSmartContract), `ee4ea4f0…` (TRX payout) and a USDT payout from `TNkwNyP1…`; offline round-trip; upgrade from v22 keeps TRC-20 rows.

## 2. Checks and docs

- [ ] 2.1 Live check: trace a Tron depositor (`TY49waT8…`, USDT → TRX), a Solana depositor (`Cz879r4G…`, SOL → BNB) and the receiving side of a Solana payout (`F3W3YfRE…`, `--direction in`); each shows THORChain's record with the other leg. Results in HANDOFF.md.
- [ ] 2.2 Docs: README (THORChain on Tron and Solana, vault list and how to refresh it, Limits line removed), architecture (store v23, vault list), `ЛОКАЛЬНІ-ЗМІНИ.md`. Full checks: selftest offline with no keys, 0 failed; `openspec validate add-thorchain-tron-solana --strict`; `openspec validate --specs --strict`; reference cases unchanged.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
