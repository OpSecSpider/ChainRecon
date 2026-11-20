# Handoff — add-tron-incremental-reads

Follow-up to `add-trc20-history-paging` and `add-trx-history-paging`: a stale Tron record (older than 24 h) used to be read again from the top — up to 25 TronGrid requests per address and asset every day, and a stored cut lost its older part. Now it is extended by time, as EVM records are by block. Branch `feat/tron-incremental-reads` (off `main` 7c0ca10), main checkout, no worktree, merged into `main` 2026-11-20.

## State (2026-11-20)

All tasks done, one commit per step (find them by message: "propose add-tron-incremental-reads", "(task 1.1)" … "(task 3.1)"; 3.2 is the commit that adds this file). `openspec validate add-tron-incremental-reads --strict` and `openspec validate --specs --strict` pass; selftest **766 passed, 0 failed** (offline, no API keys, `PYTHONPATH=src .venv/bin/python3 selftest.py`; baseline on `main` 749/0).

- Fetchers: `tron.native_page` and `tron.token_page` take `min_timestamp` (ms), sent only when given; plain first requests unchanged.
- Reader: `chains._tron_read(..., since=None)` records `newest_item_ts`; with `since` it does not stop at `limit` counting rows, reads until a short request, cut only at the cap. `_min_ms(since) = (since + 1) * 1000`; `_since_kw`. `History.newest_ts`. `_tron_native`/`_tron_token` take `since`.
- Store: version 12 adds `fetched.newest_ts` to `HISTORY_COLUMNS`.
- Join: `_extend` handles Tron — native sums transactions, dust and calls and keeps pages, oldest date, cut, complete; TRC-20 uses the EVM path (dust recomputed from rows); a cut increment becomes the record (gap). `newest_ts` = max of both.
- `transfers`: for Tron, a stale record with `newest_ts` is extended; without it (older records), `--fresh`, or never read → from the top.
- Selftest: section 92 version check now `>= 11`; new sections 93–95.

## Choices made without asking the owner

- A new column `newest_ts` rather than the newest stored row's time (a native record's newest item is often a contract call without a row).
- Exclusive boundary (next second) so native counts can be summed without double counting; rows are still de-duplicated against the store.

## Merging into `main`

`main` has not moved since the branch point; `--no-ff` to match earlier changes; no conflicts expected.

## Not done / next

- Not run against live TronGrid; checked with stubs only (TronGrid documents `min_timestamp` on both endpoints).
- Archived 2026-11-20 at the owner's request: two requirements added to each of `tron-native-history` and `tron-token-history`; merged into `main` the same day.
- Follow-up: widen the Bybit reference-case window past 2025-02-21.
