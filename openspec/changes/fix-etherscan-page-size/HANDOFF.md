# Handoff — fix-etherscan-page-size

State on 2026-11-27. Branch `fix/etherscan-page-size` (worktree `../chainrecon-etherscan-page-size`, off main 4047157).

## Done

- 1.1 `etherscan.MAX_OFFSET = 1_000` (dated comment). `_evm_list` passes the page size (not `--limit`) to the fetcher, so stub fetchers see what one real request asks. Selftest installs a guard on `etherscan._call` and on `chains._evm_list`'s fetcher: no request or stub in sections 1–160 asks for more than 1,000 rows. Section 161: `--limit 2500` newest first = 3 pages, complete; `--history-pages 2` = 1,999 rows (one row per block, boundary block kept once), cut, reported by `trace.history_cut`.
- 1.2 `chains._evm_forward`: oldest-first reads page forward over whole blocks (decision 2). Section 162: first 2,500 of 2,600 (3 per block) in 3 pages, exact; cap 2 cut; a full one-block page cut; `funder` still one request per list.
- 2.2 ronin-2022, bybit-2025, dmm-2024 replay unchanged.
- 2.3 architecture.md, ЛОКАЛЬНІ-ЗМІНИ.md; delta spec gains "The start of a history is read in pages". README states no page size.
- 2.4 selftest 1378/0 with no `ETHERSCAN_API_KEY`; `openspec validate fix-etherscan-page-size --strict` and `--specs --strict` (19/19) pass. The worktree has no `.venv`: run with `PYTHONPATH=src ../chainrecon/.venv/bin/python3 selftest.py`.

## Open

- 2.1 Live check (owner's key, network): `poisoning --limit 3000` or `verify --limit 3000` on a busy Ethereum wallet on main (before) and on this branch (after) — rows read, requests, complete or cut. Not run on 2026-11-27: a live `tornado sync` was running from the main checkout on the same key.
- Then archive, sync specs, merge into main when the owner asks. After `add-tornado-linking` is also merged: `tornado.TXLIST_PAGE` uses `etherscan.MAX_OFFSET`.
