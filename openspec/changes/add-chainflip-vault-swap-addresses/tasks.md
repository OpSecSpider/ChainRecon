# Tasks

## 1. Refresh tool

- [x] 1.1 Pace and resume (design 4): `--mempool-pace` (default 1.5 s), 429 back-off 30 s steps, checkpoint per paged address, `--resume`, checkpoint removed after `--write`; `.gitignore` entry. Verify: a run stopped by hand continues with `--resume` without paging finished addresses again.
- [x] 1.2 Vault-swap addresses (design 2) and re-check of `btc-vault` entries (design 3). Verify: offline unit check of the classifier on captured transactions (a vault-swap deposit with `OP_RETURN 0x01…`, a payout, a 2-transaction deposit address).

## 2. Recognition

- [x] 2.1 `chainflip.py` loads `btc-vault-swap` entries as vaults; `labels why` says "Bitcoin vault-swap address of one Chainflip epoch" and names its vault. Verify: selftest — a payout spending only a vault-swap address is a Chainflip payout and sends nothing; the address is not followed; exactly one `current` Bitcoin entry; every `btc-vault-swap` names a `btc-vault` in the file.

## 3. Live run and file

- [ ] 3.1 Run the tool live over the 19 epochs and write `labels/chainflip_vaults.json`; `bc1pz608…r6qjwmkfe` is in it as `btc-vault-swap` of `bc1pypc0…`; the verdict on `bc1pa5e6…`; request counts and time in HANDOFF.md.

## 4. Docs and checks

- [ ] 4.1 Docs: README (Chainflip section: vault-swap addresses), `openspec/docs/architecture.md` (vault list, tool), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian.
- [ ] 4.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, 0 failed), `openspec validate add-chainflip-vault-swap-addresses --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive and merge `feat/chainflip-vault-swap-addresses` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
