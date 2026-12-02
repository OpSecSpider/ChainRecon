# Proposal

## Why

Seen on 2026-12-01 during the add-bch-chain live check: the first investigation after `chainrecon serve` started got HTTP 500 on `GET /api/graph-facts`, and the page said "entity and cluster facts could not be read for 12 addresses (bad parameter or other API misuse)". That text is SQLite's SQLITE_MISUSE. The same request a few seconds later answered 200.

The Flask server handles each request in its own thread. Two lookups share one `sqlite3` connection across threads, opened with `check_same_thread=False`:

- `labels/bulk.py` `_conn` (via `_db()`), used by labels, entities, OpenSanctions, ICIJ, hacks, mixers and graph facts;
- `labels/domains.py` `_cache["conn"]`, used by phishing-domain lookups.

When graph facts run alongside a profile or trace request, two threads drive the same connection at once. Python's `sqlite3` does not serialise that, so statements and cursors collide: `InterfaceError('bad parameter or other API misuse')`, `not an error`, empty or wrong rows. Reproduced offline with 8 threads reading `bulk` lookups: 99 errors in 2,400 rounds. The other stores (`store.py`, `fetchers/http.py`, `fetchers/etherscan.py`) open a connection per call and are not affected.

## What Changes

- **`bulk._db()` returns a connection of the calling thread.** Each thread opens its own connection (default `check_same_thread`), kept in a `threading.local`. `_reset()` bumps a generation number: every thread drops and reopens its connection on its next lookup, so writes stay visible as before. `_upgrade` runs once per generation under a lock, not once per thread.
- **Phishing-domain blocklist lookups use a connection of the calling thread** the same way; the in-memory lists (allow, fuzzy, path, metadata) stay shared, read-only.
- No change to any output, schema, file, or command.

Not in scope: WAL mode or busy timeouts for the labels store (the bug is misuse, not locking); a thread pool for the web server.

**New network host:** none. **No new API key, no new dependency, no new files under `~/.chainrecon`.**

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `local-web-server`: concurrent requests read the local stores without errors.

## Impact

`labels/bulk.py`, `labels/domains.py`, `selftest.py`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
