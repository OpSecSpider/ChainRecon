# Tasks

## 1. Page size

- [x] 1.1 `etherscan.MAX_OFFSET = 1_000` with the dated comment (decision 1). Verify: selftest — a stub that fails on `offset` above 1,000 sees no such request in any existing section; a newest-first read of 2,500 rows with `--limit 2500` makes 3 requests per list and is complete; with `--history-pages 2` it is 2,000 rows and cut, and the trace says so.
- [x] 1.2 `_oldest` pages forward over whole blocks within the page cap (decision 2). Verify: selftest — the first 2,500 rows oldest first in 3 pages, no row twice, none lost at a block boundary; 1,000 rows in one block end the read as cut; `funder` (limit 200) still makes one request per list.
- [x] 1.3 A nearly full page is not the end (decision 5, found in 2.1): `etherscan.maybe_full(n, asked)` — at least 90 % of the rows asked; `_evm_list`, `_evm_forward` and `tools/refresh_reference_cases.eth_list` read one more page after such a page. Verify: selftest — a stub that returns 998 of 1,000 rows on a page with more below: the next page is read and the history is complete with every row; a real 950-row history costs 2 requests and is complete; a 300-row history still costs 1; the freezer reads on past a 998-row page.

## 2. Checks and docs

- [x] 2.1 Live check (owner's key): `poisoning --limit 3000` (or `verify --limit 3000`) on a busy Ethereum wallet, before and after: rows read, requests, complete or cut. Verify: numbers in HANDOFF.md.
- [x] 2.2 Reference cases replay unchanged with `PYTHONPATH=src .venv/bin/python3 selftest.py`; if one changes, find why before accepting it.
- [x] 2.3 Docs: `openspec/docs/architecture.md` (EVM paging page size, reference-case stubs), `README.md` where it states a page size, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian with the `--fresh` note (decision 3). Verify: no "10,000 per page" left in docs or specs.
- [x] 2.4 Full checks: selftest (offline, no API keys, 0 failed), `openspec validate fix-etherscan-page-size --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.
- [ ] 2.5 Live re-check of 1.3 (owner's key): the Binance 14 read with limit 3000 goes past the 998-row page. Verify: numbers in HANDOFF.md.

## Workflow follow-up

- Archive the change and sync the specs. Merge `fix/etherscan-page-size` into `main` when the owner asks.
- When `add-tornado-linking` is also merged: `tornado.TXLIST_PAGE` uses `etherscan.MAX_OFFSET`.
