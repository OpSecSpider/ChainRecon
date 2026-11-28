# Tasks

## 1. Store

- [x] 1.1 Table `token_meta` and upgrade to store version 15 (decisions 1, 4). Verify: selftest — a version-14 fixture store with token rows and token fetch records upgrades: table exists, no row deleted, token records stale with `newest_block`/`newest_ts` NULL, native records untouched; a new store is created at version 15.
- [x] 1.2 Writing in `store.save` (decision 2). Verify: selftest — names and flags stored per contract; an empty name does not erase a stored one; a later non-empty name replaces it; an unflagging source keeps a TON flag; a 5,000-character name stored as 1,000.
- [x] 1.3 Reading in `store.load` (decision 3). Verify: selftest — stored rows of all three load forms carry `name`/`flagged` as saved; native rows carry neither; a name written by another address's read reaches older rows of the same contract.

## 2. Same verdict on every read path

- [x] 2.1 Consumers. Verify: selftest with stubbed fetchers — a link-bait token and a bait-word token are junk with the same reason from the network, from the store within 24 hours, with `--offline`, and as the stored part of an extended EVM read (a TRC-20 extension reads its stored part through the same `store.load`; a stored TRC-20 row is checked directly); `steptrace.classify` sets `fake_token` on stored rows; `drain` skips them; `_token_counter` does not count stored junk rows; a TON flagged jetton is junk from the store.
- [x] 2.2 Untrusted text (decision 5). Verify: selftest — `tokens --all` from the store on a token whose symbol and name carry rich and HTML markup prints the symbol literally, names the matched domain and shows none of the markup.

## 3. Live, docs, checks

- [x] 3.1 Live on the owner's store (copy of `transfers.sqlite` first): upgrade, then `tokens` on one stored Ethereum address with spam tokens; rows and size before and after, how many contracts got names, a junk token hidden by name. Verify: results in HANDOFF.md.
- [ ] 3.2 Docs: README "Local store", `openspec/docs/architecture.md` (`transfers.sqlite` tables, version 15), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: no doc says the store keeps only symbols.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, 0 failed), `openspec validate keep-token-names --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change (new spec `token-names`, Purpose by hand) and merge `feat/token-names` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until the owner's `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
