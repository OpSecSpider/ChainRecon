# HANDOFF — add-chainflip-vault-swap-addresses

Branch `feat/chainflip-vault-swap-addresses` off main f3c31ce. All tasks done 2026-11-29; waiting for the owner's word to archive and merge.

## What was built

- `tools/refresh_chainflip_vaults.py`: `--recheck` re-checks the listed Bitcoin vaults and adds each epoch's vault-swap addresses (kind `btc-vault-swap`, with first/last seen, count, `vault`, how found): `bc1p` addresses spent together with the vault at least twice, ≥ 20 transactions, at least half of their incoming transactions vault swaps (output 1 `OP_RETURN` starting `0x01`). A listed vault that passes that test would be reclassified (none did). Pacing `--mempool-pace` (default 1.5 s), 30/60/90… s after a 429, per-address checkpoint `tools/.chainflip_vaults.partial*.json` (git-ignored, address stats included), `--resume`, `--esplora` (another Esplora host), `--checkpoint` + `--reverse` (a second run from the oldest vault). `--recheck` refuses an empty list.
- `chainflip.py`: `vault_how`; `btc-vault-swap` entries load as vaults (payout from one = Chainflip payout, never expanded). `labels/labels.py` uses `vault_how` for `labels why`.
- `labels/chainflip_vaults.json`: 4 contracts, 19 Bitcoin vaults (unchanged), 56 vault-swap addresses (2–5 per epoch, 20–2,240 transactions, 17,725 in all), `fetched` 2026-11-29.
- selftest 222 (tool: classifier, summary, candidates, checkpoint, parallel merge), 223 (recognition, labels why, shipped file; `bc1pz608…` beside `bc1pypc0…`); section 213's deposit-address fixture is now a synthetic Taproot address, since the live one (`bc1pz608…`) is a listed vault-swap address. 1899/0.

## Live run (task 3.1, 2026-11-28/29)

- Four runs in all. The first `--recheck` wrote only the four contracts (it did not read the list) — restored from git, fixed. The next ran 2 h 36 min on mempool.space and covered 9 epochs; a parallel run on blockstream.info covered the 2 oldest before blockstream answered 429 for 18 minutes at a time (twice) — not worth using. Stopped on the owner's word twice, resumed from the checkpoints.
- The cost was the address-stats request for every co-input: 250–1,600 per epoch, nearly all deposit channels swept once. With the co-spend ≥ 2 rule the last 6 epochs took 12 min 18 s (4 × 429).
- `bc1pa5e6…` (2026-11-12 → 11-21, 2,498 tx) is a real vault: its incoming transactions are not vault swaps; its long life is a few late transactions.
- `trace <recipient of a payout spending only bc1pz608…> --chain btc --direction in --depth 1`: "Chainflip payout — the source swap cannot be looked up by payout hash", label "Chainflip: Vault"; mempool.space 1, CoinGecko 1, Chainflip 0 requests. The recipient is a private user; not written here.

## Not done / later

- Vault-swap addresses of epochs before 2026-09-25 (same limit as vaults).
- Chainflip looks paused since 2026-11-23; run `--recheck` again (and a full walk) when it resumes.

## Workflow follow-up

- Archive and merge `feat/chainflip-vault-swap-addresses` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
