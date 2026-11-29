# Proposal

## Why

Follow-up of `add-chainflip-swaps` (archived 2026-11-28). The shipped list `labels/chainflip_vaults.json` has Chainflip's Bitcoin vaults of 19 epochs (2026-09-25 to 2026-11-21), but each epoch also has a second Taproot address that the list misses: the address Bitcoin vault swaps are paid into. A payout or sweep that spends only that address is not recognised as Chainflip's.

Checked live on 2026-11-28 on mempool.space:

- `bc1pz608jj4u…r6qjwmkfe` appears as a co-input in the last transactions of the current vault `bc1pypc0kf38…syssp94`. Its history: 1,412 transactions from 2026-11-18 22:16 (22 minutes after that vault's first transaction) to 2026-11-21 16:32 — the same epoch.
- 892 transactions pay into it, every one with an `OP_RETURN` whose payload starts with Chainflip's version byte `0x01` (Bitcoin vault swaps). Its first transaction is such a deposit from a user's `bc1q…` wallet.
- 520 transactions spend it: 209 together with the vault `bc1pypc0…`, 311 on their own. Those 311 are Chainflip payouts or sweeps that ChainRecon does not recognise today: the recipient's trace shows an unlabelled sender and follows it.
- Deposits into it are already recognised (by the `OP_RETURN`, not by the address), so only the spending side is missing.
- `bc1pa5e6znud…avs9gxs5l` in the shipped list lived 2026-11-12 → 2026-11-21 (2,498 transactions), three times a vault's lifetime and overlapping three epochs; it may be one of these addresses rather than a vault. Not checked yet.

## What Changes

- **Vault-swap addresses** join `labels/chainflip_vaults.json` as entries of kind `btc-vault-swap`, each with first/last seen, transaction count and the vault it was found beside. They count as Chainflip vaults everywhere a Bitcoin vault does: a row from one is a Chainflip payout (nothing sent), the trace does not follow them, and the curated label says "Chainflip: Vault" with "Bitcoin vault-swap address of one Chainflip epoch" in `labels why`.
- **The refresh tool** (`tools/refresh_chainflip_vaults.py`) collects them while it pages each vault's history: a `bc1p` address spent in the same transaction as the vault, with at least 20 transactions, where most of a sampled page of its incoming transactions carry an `OP_RETURN` starting with `0x01`. It also re-checks the existing `btc-vault` entries by the same rule and by lifetime, and reclassifies or drops an entry that is not a vault (with a line saying why).
- **The tool becomes resumable and gentler:** mempool.space requests spaced at least 1.5 s apart (`--mempool-pace`), longer waits after a 429, and progress kept in a checkpoint file so a failed run continues with `--resume` instead of starting again (a 2026-11-28 run lost 1 h 45 min of paging to one failed page).

Not in scope: Bitcoin vaults older than 2026-09-25; Solana; finding the source swap of a payout; any change to what is sent to Chainflip's status API.

## Affected

- Code: `chainflip.py` (vault-swap entries load like vaults), `labels/labels.py` (`labels why` text), `labels/chainflip_vaults.json`, `tools/refresh_chainflip_vaults.py`.
- **Network:** no new host at runtime. The maintainer tool reads mempool.space as before (only vault addresses and their transaction ids; no address under investigation). No API key, no dependency.
- Store: no change (store stays at version 18).
- Specs: `chainflip-swaps` "Chainflip transactions recognised from chain data" modified.
- Docs: README, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
