# Design

## Context

Tables come from `add-tornado-linking` (spec `tornado-linking`). Rows never change once stored; `store clear` leaves them alone. Schema changes in `store.py` are numbered by `PRAGMA user_version` (13 now). Figures below were measured on a copy of the owner's `transfers.sqlite` in the scratchpad on 2026-11-27 (SQLite page size 4,096).

## Decisions

### 1. Drop `note`

The commitment (deposit topic 1) and nullifier hash (withdrawal data) are not read by any method, output or route (`grep` over `src/`, the web UI and selftest). They cannot link a deposit to a withdrawal without the depositor's secret, which is what the pool hides. Dropping the column saves about 40 MB in the table. If a later change needs them, they can be read again from the pool logs; nothing else is lost.

### 2. Key `(chain, tx, log_index)`, no `ix_tornado_tx`

A log index is unique within a transaction (and a block), so `pool` is not needed in the key. With the transaction leading, the primary-key index answers by-transaction lookups (`tornado_events_by(tx=…)`, the join from senders) and `ix_tornado_tx` (46 MB) goes. `INSERT OR IGNORE` keeps its meaning: the same event read twice is stored once.

### 3. Recipient index for withdrawals only

`CREATE INDEX ix_tornado_recipient ON tornado_events(chain, recipient) WHERE kind='withdrawal'`. Both queries that use it (`tornado_events_by(recipient=…)`, `tornado_withdrawals_to`) already say `kind='withdrawal'` as a literal, which SQLite needs to use a partial index. Checked with `EXPLAIN QUERY PLAN` in selftest. 21 MB → 15 MB.

### 4. `WITHOUT ROWID` only for `tornado_senders`

Measured variants of the events table:

| Variant | File |
|---|---|
| now | 478 MB |
| events `WITHOUT ROWID`, key `(chain, tx, log_index)`, no note, full recipient index; senders `WITHOUT ROWID` | 361 MB |
| same, recipient index for withdrawals | 336 MB |
| events rowid, same key and indexes, no note; senders rowid | 335 MB |

`WITHOUT ROWID` gains nothing for events: each secondary index then carries the whole key (about 75 bytes of text) instead of a rowid, and `ix_tornado_events` grew from 40 to 80 MB. For senders the key `(chain, tx)` is the row's identity and the table has one small secondary index: 92 MB → 85 MB. Expected result about 328 MB.

### 5. Upgrade at version 14

On open, version < 14: create the new tables, copy rows (`INSERT … SELECT` without `note`), drop the old ones, rename, create indexes, set `user_version=14`, commit, then `VACUUM` outside the transaction. `tornado_sync` is untouched, so cursors stay. An empty table makes this instant. If the copy fails, the transaction rolls back and the old tables stay; `VACUUM` failing (e.g. disk full) leaves a correct but uncompacted file and is reported once on stderr. Taking about 7 s on the owner's database (rebuild and VACUUM), it runs once, on whatever command opens the store first; that command prints one line saying the store is being compacted.

### 6. Re-count, once, by hand

A tool in the change folder (like `measure_pools.py`) counts each pool's `Deposit`/`Withdrawal` logs up to the stored cursor with `etherscan.log_pages` (which now reads past nearly full pages), and compares with `SELECT COUNT(*)` per pool and kind. Where a pool falls short, the counts per 100,000-block window locate the gap; that pool's events cursor (and senders cursors above it) are set back to the gap's start and `tornado sync` reads it, as done for the 10 ETH pool. Not a CLI command: it is a one-off repair of data synced by older code.

## Risks

- Older ChainRecon opening a version-14 store: it does not downgrade; its `CREATE TABLE IF NOT EXISTS` sees the new tables and its inserts would fail on the missing `note`. Same as every earlier schema step; noted in ЛОКАЛЬНІ-ЗМІНИ.
- Disk: `VACUUM` needs room for a copy of the file while it runs.
