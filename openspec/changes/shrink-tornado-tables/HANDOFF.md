# HANDOFF — shrink-tornado-tables

Branch `feat/tornado-shrink` off `main` ae9378e.

## Proposal (2026-11-27)

Measured on a copy of the owner's `transfers.sqlite` (478 MB, schema 13): Tornado tables and indexes are about 455 MB of it. Variants built on copies (scratchpad, deleted): see design decision 4; chosen layout ≈ 330 MB, rebuild + VACUUM ≈ 7 s.

Stored vs 1.1 measurement (stored is at a later block): 0.1 ETH 77,996 / 71,393 (measured 77,996 / 71,363); 1 ETH 98,665 / 94,409 (98,662 / 94,397); 10 ETH 80,587 / 78,266 (equal); 100 ETH 50,643 / 47,848 (50,643 / 47,845). No shortfall visible, but the measurement predates `maybe_full`; task 2.3 re-counts.

All tasks open; waiting for the owner's approval.

## 1.1 Schema (2026-11-27)

`store._TORNADO_TABLES` (one DDL for both tables, also used by the upgrade with other names) and `_TORNADO_INDEXES` (created after the migrations, so an old store's indexes are rebuilt with its tables): events without `note`, key `(chain, tx, log_index)`, no `ix_tornado_tx`, `ix_tornado_recipient … WHERE kind='withdrawal'`; `tornado_senders WITHOUT ROWID`. `TORNADO_EVENT_FIELDS`, `_TORNADO_SELECT`, the by-sender query and `tornado.parse_log` without `note`. Selftest 163/164 fixtures lose `note`; new section 185 (7 checks, query plans included). Selftest 1600/0.
