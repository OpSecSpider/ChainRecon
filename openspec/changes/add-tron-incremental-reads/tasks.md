# Tasks

## 1. Reader

- [x] 1.1 `fetchers/tron.py`: `native_page` and `token_page` take `min_timestamp` (decision 3). Verify: selftest with stubbed `_get` — sent only when given; the first plain request is unchanged.
- [x] 1.2 `chains._tron_read` takes `since` and returns the newest item's timestamp; `History.newest_ts`; `_tron_native`/`_tron_token` take `since` (decisions 2, 4). Verify: selftest — an increment requests `min_timestamp = (T+1)·1000`, does not stop on `limit` counting rows, is cut only at the cap; plain reads unchanged (sections 87–92 pass).

## 2. Store and join

- [x] 2.1 Store version 12 (`fetched.newest_ts`); `_extend` joins Tron increments; `transfers` extends a stale Tron record with `newest_ts` (decisions 1, 5, 6, 7). Verify: selftest "native increment", "cut stored native record kept", "gap", "TRC-20 increment", old record without `newest_ts`, `--fresh`, `--offline`.

## 3. Checks and docs

- [ ] 3.1 `openspec/docs/architecture.md` (Resource limits: Tron increments), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs say how a stale Tron record is extended.
- [ ] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-tron-incremental-reads --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/tron-incremental-reads` into `main` when the owner asks.
- Follow-up: widen the Bybit reference-case window.
