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

## 2.1 Owner's database upgraded (2026-11-27)

Copy first: `~/.chainrecon/transfers.sqlite.v13-backup-2026-11-27` (478,691,328 bytes, version 13, `integrity_check` ok, same counts as the store). Kept until the change is merged; it is also the old-schema input for 2.2.

Upgrade by opening the store with this branch's code: one stderr line ("906,436 rows"), 7.8 s wall (user 2.7 s, sys 4.7 s). Size 478,691,328 → 326,877,184 bytes (−31.7 %, −151.8 MB). After: version 14, `integrity_check` ok, indexes `ix_tornado_events`, `ix_tornado_recipient`, `ix_tornado_sender` (no `ix_tornado_tx`).

Rows per pool and kind, before = after:

| Pool | Deposits | Withdrawals |
|---|---:|---:|
| 0.1 ETH `0x12d66f87…` | 77,996 | 71,393 |
| 1 ETH `0x47ce0c6e…` | 98,665 | 94,409 |
| 10 ETH `0x910cbd52…` | 80,587 | 78,266 |
| 100 ETH `0xa160cdab…` | 50,643 | 47,848 |

`tornado_senders` 306,629 = 306,629. All 11 `tornado_sync` cursors identical (block 26,505,220).

Note: after the VACUUM the store has no `-shm` file, so `sqlite3 'file:…?mode=ro'` cannot open it; use `immutable=1` (or a normal open) for read-only checks.

## 2.2 Pairings unchanged (2026-11-27)

Before: `main` ae9378e (detached worktree in the scratchpad) with `CHAINRECON_HOME` on a copy of the v13 backup plus copies of `bulk_labels.sqlite` and `cache.sqlite`; the copy stayed at version 13. After: this branch on the owner's upgraded store (version 14). Both `--offline tornado link <query> --json`, defaults (30-day window, 10 candidates, no history reads).

| Query | JSON | Before (median of 3, warm) | After |
|---|---|---:|---:|
| Ronin exploiter `0x098b…2f96` (no deposits, no withdrawals) | 236 B, byte-equal | 0.99 s | 1.03 s |
| Ronin intermediary `0x1bf5…d8d6` (33 × 100 ETH deposits, FIFO) | 292,545 B, byte-equal | 4.92 s | 4.50 s |
| 10 ETH deposit tx `0xb911…ff1e` (block > 20M, FIFO) | 8,976 B, byte-equal | 1.09 s | 1.12 s |

The by-transaction lookup now uses the primary key instead of `ix_tornado_tx` with no slowdown; the 33-deposit case is about 9 % faster. Scratch worktree and copies deleted afterwards.

## 2.3 Re-count (2026-11-27)

`recount_pools.py` (this folder; owner's key via `zsh -ic`, reads the store with `immutable=1`, writes nothing to it): every pool's Deposit/Withdrawal logs from its first block to the stored events cursor (26,505,220) through `etherscan.log_pages` (reads past 900–999-row pages; logs not cached), de-duplicated by (tx, log_index), counted per kind and per 100,000-block window against `SELECT COUNT(*)`. 603 requests, 950 s. Result in `recount-2026-11-27.json`.

| Pool | Deposits counted / stored | Withdrawals counted / stored |
|---|---:|---:|
| 0.1 ETH | 77,996 / 77,996 | 71,393 / 71,393 |
| 1 ETH | 98,665 / 98,665 | 94,409 / 94,409 |
| 10 ETH | 80,587 / 80,587 | 78,266 / 78,266 |
| 100 ETH | 50,643 / 50,643 | 47,848 / 47,848 |

No window differs, no row read twice. The sync made before `fix-etherscan-page-size` lost nothing besides the 10 ETH gap already repaired in add-tornado-linking; no cursor rewind needed.

## 3.1 Docs (2026-11-27)

`tasks.md` had been emptied by mistake in the 2.2 commit; restored from the 2.1 commit with 2.2 and 2.3 ticked.

Table sizes on the owner's store after the upgrade (`dbstat`, `immutable=1`): events 127.3 MB, primary key 50.2 MB, senders 52.4 MB, `ix_tornado_events` 42.0 MB, `ix_tornado_sender` 37.0 MB, `ix_tornado_recipient` 16.2 MB — 325.1 MB in all.

- `openspec/docs/architecture.md`: schema 14 in the `transfers.sqlite` row (rebuild + one `VACUUM`, older versions cannot open the store), the tables' key and `WITHOUT ROWID`; the Tornado paragraph gives the new sizes instead of 456 MB.
- `README.md`: about 325 MB instead of 450 MB; one-off rebuild on first open, older versions cannot open the store afterwards.
- `ЛОКАЛЬНІ-ЗМІНИ.md`: new section in Ukrainian (what changed, one-off compaction, backup, numbers from 2.1–2.3). The 456 MB in the add-tornado-linking section is left as history.

## 3.2 Checks (2026-11-27)

- `PYTHONPATH=src .venv/bin/python3 selftest.py` without API keys and with `CHAINRECON_HOME` in a scratch folder: 1608 passed, 0 failed (35 s).
- `openspec validate shrink-tornado-tables --strict`: valid.
- `openspec validate --specs --strict`: 22 passed, 0 failed.

## Next

All tasks done. On the owner's word: archive the change (sync the ADDED requirement into `tornado-linking`), merge `feat/tornado-shrink` into `main`, push; then the v13 backup in `~/.chainrecon` can go. Next in the queue: Blockscout fallback.
