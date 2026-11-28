# HANDOFF — shrink-tornado-tables

Branch `feat/tornado-shrink` off `main` ae9378e.

## Proposal (2026-11-27)

Measured on a copy of the owner's `transfers.sqlite` (478 MB, schema 13): Tornado tables and indexes are about 455 MB of it. Variants built on copies (scratchpad, deleted): see design decision 4; chosen layout ≈ 330 MB, rebuild + VACUUM ≈ 7 s.

Stored vs 1.1 measurement (stored is at a later block): 0.1 ETH 77,996 / 71,393 (measured 77,996 / 71,363); 1 ETH 98,665 / 94,409 (98,662 / 94,397); 10 ETH 80,587 / 78,266 (equal); 100 ETH 50,643 / 47,848 (50,643 / 47,845). No shortfall visible, but the measurement predates `maybe_full`; task 2.3 re-counts.

Approved by the owner 2026-11-27 ("Так, починай").

## 1.1 Schema (2026-11-27)

`store._TORNADO_TABLES` (one DDL for both tables, also used by the upgrade with other names) and `_TORNADO_INDEXES` (created after the migrations, so an old store's indexes are rebuilt with its tables): events without `note`, key `(chain, tx, log_index)`, no `ix_tornado_tx`, `ix_tornado_recipient … WHERE kind='withdrawal'`; `tornado_senders WITHOUT ROWID`. `TORNADO_EVENT_FIELDS`, `_TORNADO_SELECT`, the by-sender query and `tornado.parse_log` without `note`. Selftest 163/164 fixtures lose `note`; new section 185 (7 checks, query plans included). Selftest 1600/0.

## 1.2 Upgrade to version 14 (2026-11-27)

`store._tornado_compact` at `user_version < 14`: a store whose `tornado_events` has no `note` (new, or created in the new layout) only sets the version. Otherwise, in one explicit transaction: build `tornado_events_v14` / `tornado_senders_v14` from `_TORNADO_TABLES`, copy rows (`_TORNADO_V14_COPY`), drop the old tables (their indexes go with them), rename, version 14; then `VACUUM` outside the transaction (a failure there is one stderr line, data intact). One stderr line before, only when there are rows. `tornado_sync` untouched. Section 155's version check is now "13 or later". New section 186 (8 checks: failed copy rolled back to 13 with rows, upgrade keeps counts and cursors, new indexes, message once, silent second open and empty store). Selftest 1608/0.

## Next

2.1 Upgrade the owner's `transfers.sqlite` (copy first).
