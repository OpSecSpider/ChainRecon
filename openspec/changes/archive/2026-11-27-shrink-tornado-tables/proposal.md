# Proposal

## Why

`tornado sync` filled the owner's `transfers.sqlite` to 478 MB (2026-11-27), and almost all of it is the Tornado Cash tables: 599,807 pool events and 306,629 depositors. Measured with `dbstat` on a copy of the owner's database:

| Object | MB |
|---|---|
| `tornado_events` | 163.1 |
| its primary-key index `(chain, pool, tx, log_index)` | 83.0 |
| `ix_tornado_tx (chain, tx)` | 46.0 |
| `ix_tornado_events (chain, pool, kind, block)` | 44.2 |
| `ix_tornado_recipient (chain, recipient)` | 21.3 |
| `tornado_senders` | 52.1 |
| its primary-key index `(chain, tx)` | 26.3 |
| `ix_tornado_sender (chain, sender)` | 18.6 |
| everything else | about 2 |

Three things cost space and give nothing:

- **`note`** (the deposit's commitment or the withdrawal's nullifier hash, 66 characters per row) is stored and returned but never read: no method, output or route uses it, and by Tornado's design a commitment cannot be matched to a nullifier.
- **Two indexes on the transaction.** The primary key starts with `pool`, so lookups by transaction need `ix_tornado_tx` as well. A log index is unique within a transaction, so `(chain, tx, log_index)` alone identifies an event and serves both.
- **Deposits in the recipient index.** Only withdrawals have a recipient, and every query that uses the index asks for withdrawals; half its rows are `NULL` deposits.

Also open from `add-tornado-linking` (HANDOFF, task 4.4): the owner's 0.1, 1 and 100 ETH streams were synced before the sync read on past a nearly full page (`etherscan.maybe_full`). Stored counts are at or above the 1.1 measurement for every pool, but the measurement itself predates that fix, so a stream that ended a page at 900–999 rows could still miss events. Only the 10 ETH pool was checked against a second count.

## What Changes

- **Smaller event table.** `tornado_events` loses `note`; its primary key becomes `(chain, tx, log_index)`; `ix_tornado_tx` is dropped; `ix_tornado_recipient` covers withdrawals only. `tornado_senders` becomes `WITHOUT ROWID` (its key is its only lookup besides the sender index). Measured on a copy of the owner's database: 478 MB → about 330 MB, with every row kept.
- **Upgrade in place.** Schema version 14 rebuilds the two tables from the stored rows (no download), keeps the sync cursors, and compacts the file once. On the owner's database the rebuild takes about 7 seconds and needs free disk space about the size of the file for that moment.
- **Re-count of the owner's streams.** A one-off check with the owner's key counts each pool's events to the stored block with the current paging and compares with the store; missing ranges are read again by rewinding that pool's cursor. Results in HANDOFF.

Event and pairing output stays the same: no command, JSON field or route shows `note`, and linking results on the owner's database are compared before and after.

Not in scope: storing hashes or addresses as binary; replacing the pool address with a short id; an index on `time` for window queries; other chains or ERC-20 pools.

Affected: `store.py` schema and Tornado queries, `tornado.py` event parsing; `transfers.sqlite` on upgrade. No CLI flag or output changes.
