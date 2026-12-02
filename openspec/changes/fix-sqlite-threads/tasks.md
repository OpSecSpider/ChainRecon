# Tasks

## 1. Code

- [x] 1.1 `bulk._db()`: one connection per thread (`threading.local`), generation bumped by `_reset()`, `_upgrade` once per generation under a lock. Verify: offline repro (8 threads on `bulk` lookups) gives 0 errors; selftest 0 failed.
- [ ] 1.2 `domains`: blocklist lookups on a connection of the calling thread; `_reset()` drops them by generation. Verify: selftest phishing-domain sections unchanged.

## 2. Checks and docs

- [ ] 2.1 Selftest section: concurrent `/api/graph-facts` and `/api/entity`, `/api/domain` requests (Flask test client, threads) all answer 200 with the same JSON as a lone request; lookups from many threads give no SQLite error. Verify: section passes, and fails on the old `_db()`.
- [ ] 2.2 Full checks: selftest (offline, no keys, 0 failed), `openspec validate fix-sqlite-threads --strict`, `openspec validate --specs --strict`; `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
