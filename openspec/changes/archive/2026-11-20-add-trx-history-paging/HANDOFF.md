# Handoff — add-trx-history-paging

Follow-up to `add-trc20-history-paging`: TronGrid's native `/transactions` list holds every transaction type, so USDT calls, votes, freezes and 0.000001 TRX dust used up `--limit` and older real TRX transfers were never read. Branch `feat/trx-history-paging` (off `main` 30a7ea9), main checkout, no worktree, not merged.

## State (2026-11-20)

All tasks done, one commit per step (find them by message: "propose add-trx-history-paging", "(task 1.1)" … "(task 3.1)"; 3.2 is the commit that adds this file). `openspec validate add-trx-history-paging --strict` and `openspec validate --specs --strict` pass; selftest **749 passed, 0 failed** (offline, no API keys, `PYTHONPATH=src .venv/bin/python3 selftest.py`; baseline on `main` 732/0).

- Fetcher: `tron.native_page(address, *, fingerprint=None, size=200) -> (items, next_fingerprint)` (first request `{"limit": 200}` as before); `tron.trx_row(item)` (None for other contract types and zero amounts); `_native` (oldest-first path) built on `trx_row`, unchanged in behaviour.
- Reader: `chains._tron_read(fetch, limit, *, key, build, counts)` is the loop `_tron_token` had; `_tron_token` now sits on it (section 88 unchanged). `chains._tron_native(address, limit) -> (rows, History)`: counts with `_counts` (own sends, or ≥ 5 TRX); `History.rows` = transactions read, `dust` = not counting incl. contract calls, new `History.calls` = transactions without a TRX transfer, `oldest_ts` = oldest transaction read.
- Store: version 11 adds `fetched.calls` to `HISTORY_COLUMNS`. `transfers` saves and remembers the native Tron History; `history_cut` answers for every Tron asset key; `cut_summary` carries `calls`, `cut_words` says "dust or contract calls" for a native history with calls.
- Selftest: section 26 stub now also covers `native_page`; new sections 90–92.

## Merging into `main`

`main` has not moved since the branch point; `--no-ff` to match earlier changes; no conflicts expected.

## Not done / next

- Not run against live TronGrid; checked with stubs only.
- Archived 2026-11-20 at the owner's request: new main spec `tron-native-history` (5 requirements); merged into `main` the same day.
- Follow-ups: incremental Tron reads by `min_timestamp`; widen the Bybit reference-case window past 2025-02-22; oldest-first native Tron reads past contract calls (`funder`) if needed.
