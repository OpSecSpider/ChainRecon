# Tasks

## 1. Reader

- [ ] 1.1 `fetchers/tron.py`: `token_page(address, *, contract=None, fingerprint=None, size=PAGE)` returning `(items, next_fingerprint)`, `contract_address` only when set; `trc20_row(item)`; `token_transfers` built on them (decision 2). Verify: selftest with stubbed `_get` — an all-token first request has today's parameters; a one-token request carries the base58 contract unchanged in case; section 15 unchanged.
- [ ] 1.2 `chains._tron_token` pages with counting and returns `(rows, History)`; `_token_counter` compares with `norm_addr` (decisions 3, 4, 5). Verify: selftest "poisoned USDT on Tron" (recipients found, not cut), "endless spam" (25 requests, cut 5/5000/5000), "busy wallet" (5 requests), all-token read keeps spam; ERC-20 sections 82–86 unchanged.

## 2. Store and output

- [ ] 2.1 `chains.transfers` saves and remembers the Tron token `History`; `history_cut` answers for Tron; `--offline` / `--fresh` (decisions 6, 7). Verify: selftest — offline after a cut read (same rows and cut, zero requests), `FORCE_FRESH` re-reads; `trace --asset usdt` tree line, graph node `history_cut`, report JSON entry; `tokens` cut line; no symbol text in the note.

## 3. Checks and docs

- [ ] 3.1 `openspec/docs/architecture.md` (Resource limits: TRC-20 pages, `contract_address`, cap in requests), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs say Tron token histories page and how a cut is shown.
- [ ] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-trc20-history-paging --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the spec; merge `feat/trc20-history-paging` into `main` when the owner asks.
- Follow-ups: native TRX paging past dust; incremental Tron reads by `min_timestamp`; widen the Bybit reference-case window.
