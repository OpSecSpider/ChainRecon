# Tasks

## 1. Schema

- [x] 1.1 New schema in `store.py`: `tornado_events` without `note`, key `(chain, tx, log_index)`, no `ix_tornado_tx`, recipient index for withdrawals; `tornado_senders WITHOUT ROWID`; `TORNADO_EVENT_FIELDS`, `_TORNADO_SELECT` and the sender query without `note`; `tornado.py` event parsing without `note` (decisions 1–4). Verify: selftest — Tornado sections pass unchanged; `EXPLAIN QUERY PLAN` uses the primary key for a by-transaction lookup and `ix_tornado_recipient` for withdrawals to a recipient; the same event stored twice is one row.
- [ ] 1.2 Upgrade to version 14 (decision 5): copy rows, keep cursors, compact once, one line on stderr. Verify: selftest — a version-13 store with events (including `note`), senders and cursors opens as version 14 with the same rows (minus `note`), the same cursors and the new indexes; a failure in the copy leaves version 13 and the old tables; an empty store upgrades without the message.

## 2. Owner's database

- [ ] 2.1 Upgrade the owner's `transfers.sqlite` (copy first): size before and after, time, row counts per pool and kind before and after. Verify: numbers in HANDOFF.md; counts equal.
- [ ] 2.2 Pairings unchanged: `tornado link` on the Ronin case addresses and one 10 ETH deposit, JSON before (old schema) and after, and timing. Verify: equal JSON; timing in HANDOFF.md.
- [ ] 2.3 Re-count (owner's key, decision 6): stored vs counted per pool and kind to the stored cursor; repair any gap with a cursor rewind and `tornado sync`. Verify: table in HANDOFF.md; every pool matches.

## 3. Checks and docs

- [ ] 3.1 Docs: `openspec/docs/architecture.md` (schema version 14, tables, measured size), `README.md` where it states the store size, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian (one-off compaction, older versions cannot open the store). Verify: no "note" column or 456 MB figure left in docs.
- [ ] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate shrink-tornado-tables --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/tornado-shrink` into `main` when the owner asks.
- Next in the owner's queue: Blockscout fallback.
