# Tasks

## 1. Page size

- [ ] 1.1 `etherscan.MAX_OFFSET = 1_000` with the dated comment (decision 1). Verify: selftest — a stub that fails on `offset` above 1,000 sees no such request in any existing section; a newest-first read of 2,500 rows with `--limit 2500` makes 3 requests per list and is complete; with `--history-pages 2` it is 2,000 rows and cut, and the trace says so.
- [ ] 1.2 `_oldest` pages forward over whole blocks within the page cap (decision 2). Verify: selftest — the first 2,500 rows oldest first in 3 pages, no row twice, none lost at a block boundary; 1,000 rows in one block end the read as cut; `funder` (limit 200) still makes one request per list.

## 2. Checks and docs

- [ ] 2.1 Live check (owner's key): `poisoning --limit 3000` (or `verify --limit 3000`) on a busy Ethereum wallet, before and after: rows read, requests, complete or cut. Verify: numbers in HANDOFF.md.
- [ ] 2.2 Reference cases replay unchanged with `PYTHONPATH=src .venv/bin/python3 selftest.py`; if one changes, find why before accepting it.
- [ ] 2.3 Docs: `openspec/docs/architecture.md` (EVM paging page size, reference-case stubs), `README.md` where it states a page size, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian with the `--fresh` note (decision 3). Verify: no "10,000 per page" left in docs or specs.
- [ ] 2.4 Full checks: selftest (offline, no API keys, 0 failed), `openspec validate fix-etherscan-page-size --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `fix/etherscan-page-size` into `main` when the owner asks.
- When `add-tornado-linking` is also merged: `tornado.TXLIST_PAGE` uses `etherscan.MAX_OFFSET`.
