# Tasks

## 1. Data

- [x] 1.1 Research and measurement (network, owner's key): re-read the heuristics in Tutela (arXiv 2201.06811) and UZH (arXiv 2510.09433) and record each rule and parameter used, with the paper section. Confirm the four ETH pool addresses, their deployment blocks and the routers from their first events. Check what `getLogs` returns (fields, gas price for type-2 transactions). Count each pool's deposits and withdrawals and estimate a full first sync in requests and time. Verify: numbers and sources in HANDOFF.md; design decisions 2 and 4 updated where the papers or data differ.
- [x] 1.2 `known.json`: the 1 ETH pool as `mixer`, entity `tornado`, with the own-check source. `tornado.POOLS` / `ROUTERS` (decision 1). Verify: selftest — the 1 ETH pool is type `mixer`; every catalogue address has a `known.json` label.
- [x] 1.3 `etherscan.get_logs(address, topic0, from_block, to_block)` with whole-block paging (decision 3). Verify: selftest with a stub — 1,000-row pages split at a block, no row twice or lost, key redacted on error.
- [x] 1.4 `store.py` tables and `tornado.sync()` with the sender join, progress, `--max-requests` cap, resume and the stop text (decisions 2, 3). Verify: selftest with stubs — a sync stopped by the cap resumes at the next block; an error mid-page keeps earlier pages; unknown senders counted; `--offline` makes no request; a cap above the maximum is refused before any request.

## 2. Linking

- [x] 2.1 `heuristics.METHODS` gains the five methods. `tornado.link()` scores and ranks candidates per decisions 4–6. Verify: selftest on a fixture table — each method fires on its case and not on a near miss; ranking; window and candidate caps; 1,001 candidates scored as 1,000 with the note; only-FIFO wording.
- [x] 2.2 `link --read-histories N` (decision 6). Verify: selftest — default fetches nothing (stubs raise); N=2 reads two histories and finds a linked-addresses match.

## 3. Output

- [x] 3.1 CLI `tornado sync|status|link` with `--json`; `render` text (decision 9). Verify: selftest — text and JSON; unknown address or tx; "not synced" hint.
- [x] 3.2 Trace finding and `profile` section (decision 7). Verify: selftest — a trace into a pool has the finding with 3 candidates and the same followed edges as before; no table gives the hint; a deposit after the last block says so.
- [x] 3.3 Web: `/api/tornado-links`, side panel list, dashed heuristic edge, saved file round trip (decision 8). Verify: selftest — route JSON with stubs that raise; the saved file keeps `kind`/`method`/`confidence`. By hand: panel and edge in the browser.

## 4. Checks and docs

- [x] 4.1 Live check (network, owner's machine): `tornado sync` to completion over as many runs as needed, recording requests, time, rows and table size; `tornado link` on one public case (a deposit of a known exploiter cited in a post-mortem) and on one address with an address match. Verify: numbers in HANDOFF.md.
- [x] 4.2 Docs: `openspec/docs/architecture.md` (`tornado.py`, the tables, caps under Resource limits 4.13), `README.md` (Tornado Cash linking: what a candidate claims, privacy, usage policy line), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: the docs name the caps, the methods and that a candidate is never a label.
- [x] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-tornado-linking --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.
- [x] 4.4 After merging `main` (fix-etherscan-page-size): `tornado.TXLIST_PAGE` is `etherscan.MAX_OFFSET`, and a getLogs or `txlist` page with at least 90 % of the rows asked is read on from (`etherscan.maybe_full`); selftest sections renumbered 164–171 after main's 161–163. Verify: selftest 172 — a 998-row getLogs page and a 9-of-10 `txlist` page lose nothing (both fail without the change); full selftest 0 failed.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/tornado-linking` into `main` when the owner asks.
- Later: ERC-20 pools and other chains as catalogue entries.
