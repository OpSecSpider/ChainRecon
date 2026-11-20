# Tasks

## 1. Reader

- [x] 1.1 `fetchers/tron.py`: `native_page(address, *, fingerprint=None, size=PAGE)` returning `(items, next_fingerprint)`; `trx_row(item)`; `_native` built on `trx_row` (decision 2). Verify: selftest with stubbed `_get` — the first request is `{"limit": 200}`, the cursor is returned, `trx_row` is None for contract calls and zero amounts, `transfers(oldest=True)` unchanged.
- [x] 1.2 `chains._tron_read` (loop shared with `_tron_token`), `History.calls`, `_tron_native` with the native counting rule (decisions 3, 4, 5, 8). Verify: selftest "USDT-heavy wallet with dust" (recipients read, not cut), "endless" (25 requests, cut 5/5000/5000, calls 5000), "busy wallet" (5 requests); TRC-20 section 88 unchanged.

## 2. Store and output

- [x] 2.1 Store version 11 (`fetched.calls`); `chains.transfers` saves and remembers the native Tron `History`; `history_cut` for native Tron; `cut_summary`/`cut_words` wording (decisions 6, 7). Verify: selftest — stored cut with calls, `--offline` tree line with zero requests, graph node `history_cut`, report JSON and Markdown, `--fresh` re-reads; EVM and TRC-20 notes unchanged.

## 3. Checks and docs

- [x] 3.1 `openspec/docs/architecture.md` (Resource limits: native Tron pages), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs say native Tron histories page and how a cut is shown.
- [ ] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-trx-history-paging --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the spec; merge `feat/trx-history-paging` into `main` when the owner asks.
- Follow-ups: incremental Tron reads by `min_timestamp`; widen the Bybit reference-case window.
