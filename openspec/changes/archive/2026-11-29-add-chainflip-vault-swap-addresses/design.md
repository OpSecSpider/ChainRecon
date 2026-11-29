# Design — add-chainflip-vault-swap-addresses

## Context

`chainflip.is_vault(address, chain)` decides payout marks, "not followed" nodes and the curated label, from `labels/chainflip_vaults.json`. Bitcoin entries are `btc-vault`, found by walking back from a recent payout through each vault's first transaction. Every epoch also has a vault-swap address (proposal), invisible to that walk because it is never the main input of a vault's first transaction.

## Decisions

### 1. Same file, new kind

Entries `{"chain": "btc", "kind": "btc-vault-swap", "address": …, "first_seen": …, "last_seen": …, "tx_count": …, "vault": "<btc-vault address of the same epoch>", "found_by": "spent with vault … ; N of M sampled deposits carry OP_RETURN 0x01"}`. `is_vault` keeps one set per chain, so the new kind is recognised wherever a vault is, with no change to `trace.py`. Exactly one entry stays `current` (the vault); a vault-swap address is never `current`.

Deposits into a vault-swap address keep their current mark (the `OP_RETURN` rule) and are looked up by deposit hash as today; being in the vault list adds no second lookup (one lookup per transaction already).

### 2. Finding them

While `history_ends` pages a vault (it already reads every transaction), the tool counts `bc1p` addresses that appear as inputs of the same transaction as the vault. For each candidate, in order of count:

0. a candidate spent with the vault only once is skipped without a request: live on 13 epochs every vault-swap address was co-spent 3–117 times, while 99% of the 250–1,600 co-inputs per epoch (swept deposit channels) were co-spent once;
1. address stats (`/address/{a}`, one request): fewer than 20 transactions → a swept deposit address, skipped;
2. its full history is paged (it is needed for first/last seen anyway); incoming transactions (the address in outputs, not in inputs) whose output 1 is an `OP_RETURN` with payload starting `0x01` are counted; at least half of the incoming ones → vault-swap address (`classify`). A vault's own incoming transactions are its rotation and sweeps, never vault swaps.

Live, each epoch has several (2–5 seen: one with 1,400–2,200 transactions, the rest 20–400); all are written, each naming its vault.

### 3. Re-checking `btc-vault` entries

The same test runs on every existing `btc-vault` entry. An entry that passes step 2 becomes `btc-vault-swap`; the walk-back chain through first transactions is not broken by this, since the next vault's first transaction names its main input regardless of its kind. `bc1pa5e6…` (2026-11-12 → 11-21) is the known suspect. The result goes into HANDOFF.md.

### 4. Pace and resume

`_mempool` waits at least `--mempool-pace` seconds (default 1.5) between requests; after a 429 it waits 30, 60, 90… seconds up to 8 tries. `--esplora` points the tool at another Esplora host with its own limit; `--checkpoint` and `--reverse` let a second run page the list from the oldest vault in parallel, and `--resume` merges every `.chainflip_vaults.partial*.json`. Live 2026-11-28 blockstream.info answered 429 for 18 minutes at a time after about 40 minutes of 2 s pacing, so the parallel run there helped only for the three oldest epochs. After each address is fully paged its entry is written to a checkpoint file (`tools/.chainflip_vaults.partial.json`, ignored by git, stats of skipped candidates included); `--resume` loads it and skips addresses already done. The checkpoint is deleted after `--write` succeeds.

## Risks

- A vault-swap address of an epoch older than the list's first vault is missed — same limit as vaults.
- If Chainflip reuses a vault-swap address across epochs, its first/last seen spans several; harmless for recognition.
- Chainflip looks paused since 2026-11-23 (add-chainflip-swaps HANDOFF); after it resumes the tool must be run again.
