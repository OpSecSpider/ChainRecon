# HANDOFF — add-chainflip-vault-swap-addresses

Branch `feat/chainflip-vault-swap-addresses` off main f3c31ce. Paused 2026-11-28 on the owner's word, in the middle of task 3.1; a second `--resume` run (1 h 20 min) was stopped the same evening, resume on 2026-11-29.

## Done

- 1.1, 1.2 — refresh tool: pacing (`--mempool-pace`), 429 back-off, checkpoint and `--resume`, `--esplora`, `--checkpoint`, `--reverse`, vault-swap addresses, `--recheck` (selftest 222).
- 2.1 — `btc-vault-swap` entries load as vaults, `chainflip.vault_how` for `labels why` (selftest 223). Selftest 1898/0.
- 4.1 drafted — README, architecture, ЛОКАЛЬНІ-ЗМІНИ; placeholders `VSCOUNT` (number of vault-swap addresses) and `RUNLINE` (live run summary) to fill after 3.1.

## Where the live run (3.1) stopped

`chainflip_vaults.json` is unchanged (19 `btc-vault` entries). Checkpoints, git-ignored, kept in `tools/`:

- `.chainflip_vaults.partial.json` — mempool.space run, vaults 1–9 of the list (2026-11-21 back to 2026-10-25) and their vault-swap addresses; written by the older tool code, so it has no `_stats` cache.
- `.chainflip_vaults.partial-b.json` — blockstream.info run, the two oldest vaults (2026-09-25 to 2026-10-01).

Missing: 8 vaults, 2026-09-28 … 2026-10-25 (list positions 10–17). 2 vault-swap addresses (20–2,240 tx) found per epoch at least, up to 5. `bc1pa5e6…` stays a vault (not reclassified).

Resume (about an hour; mempool.space answers some 429s at 2 s pacing, blockstream.info blocked for 18 minutes at a time — do not use it):

    .venv/bin/python3 tools/refresh_chainflip_vaults.py --recheck --resume --mempool-pace 2 --write

The second run cached the stats of 590 co-input addresses (vaults 1–6) in `.chainflip_vaults.partial.json`; the next `--resume` re-asks only those of vaults 7–9 (about 15–20 minutes), then pages the 8 missing vaults (about an hour). `--write` deletes both checkpoints. Then: review `git diff src/chainrecon/labels/chainflip_vaults.json` (only `btc-vault-swap` entries added, one `current`), fill `VSCOUNT`/`RUNLINE`, selftest, task 4.2.

## Live facts

- First live `--recheck` (before the fix in 2.1) wrote only the four contracts because `--recheck` did not read the list; restored from git, now refused.
- mempool.space: ~220 transactions a minute at 2 s pacing with 30 s waits after 429s.

## Workflow follow-up

- Archive and merge into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
