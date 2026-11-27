# Handoff — fix-etherscan-page-size

State on 2026-11-27 (all tasks done). Branch `fix/etherscan-page-size` (worktree `../chainrecon-etherscan-page-size`, off main 4047157).

## Done

- 1.1 `etherscan.MAX_OFFSET = 1_000` (dated comment). `_evm_list` passes the page size (not `--limit`) to the fetcher, so stub fetchers see what one real request asks. Selftest installs a guard on `etherscan._call` and on `chains._evm_list`'s fetcher: no request or stub in sections 1–160 asks for more than 1,000 rows. Section 161: `--limit 2500` newest first = 3 pages, complete; `--history-pages 2` = 1,999 rows (one row per block, boundary block kept once), cut, reported by `trace.history_cut`.
- 1.2 `chains._evm_forward`: oldest-first reads page forward over whole blocks (decision 2). Section 162: first 2,500 of 2,600 (3 per block) in 3 pages, exact; cap 2 cut; a full one-block page cut; `funder` still one request per list.
- 2.2 ronin-2022, bybit-2025, dmm-2024 replay unchanged.
- 2.3 architecture.md, ЛОКАЛЬНІ-ЗМІНИ.md; delta spec gains "The start of a history is read in pages". README states no page size.
- 2.4 selftest 1378/0 (1385/0 after 1.3) with no `ETHERSCAN_API_KEY`; `openspec validate fix-etherscan-page-size --strict` and `--specs --strict` (19/19) pass. The worktree has no `.venv`: run with `PYTHONPATH=src ../chainrecon/.venv/bin/python3 selftest.py`.

## Live check 2.1 (2026-11-27, owner's key)

Binance 14 `0x28c6…1d60`, one native read `chains._evm_native(addr, "eth", 3000)` with the store off and each Etherscan request counted (script in the session scratchpad, not shipped):

| Code | Requests | Rows | Pages | Dust | Complete | Cut | Time |
|---|---|---|---|---|---|---|---|
| before (MAX_OFFSET 10,000) | 2 (txlist offset 3000, txlistinternal) | 887 | 1 | 92 | **yes (wrong)** | no | 2.2 s |
| after (MAX_OFFSET 1,000) | 4 (txlist ×3, txlistinternal) | 2,880 | 3 | 92 | **yes (wrong)** | no | 6.2 s |

Before: the 1,000-row page was not "full" against 3,000, so the read stopped and was marked complete — the bug this change fixes. After: three pages, 2,880 rows; but the third `txlist` page (endblock 26,300,195) had **998** rows and ended the list as complete, although the wallet has far more history.

**Finding: a page below 1,000 rows is not always the end.** Repeated fresh, the same request gives 998 rows every time (endblock 26,300,194 also 998; 26,300,100 gives 1,000). The block range of that page (26,299,820–26,300,195) holds 999 rows when read in two halves; the page leaves out one row of its lowest block (`0x6000bd3e…9f2b`, a 0-value call from the wallet). So Etherscan picks 1,000 entries and returns fewer — probably some entries count twice in its index. A short page then ends the list as complete. This also hits the default `--limit 1000` when page 1 comes back short, so it predates this change.

**Fixed in this change (task 1.3, owner's choice):** a page with at least 90 % of the rows asked counts as full (`etherscan.maybe_full`, design decision 5) in `_evm_list`, `_evm_forward` and the freezer. Selftest section 163; 1385/0.

**Re-check 2.5** (same read, same day, fresh home):

| Code | Requests | Rows | Pages | Dust | Complete | Cut | Time |
|---|---|---|---|---|---|---|---|
| after 1.3 | 5 (txlist ×4, txlistinternal) | 3,878 | 4 | 92 | no (correct) | no | 8.1 s |

The fourth `txlist` page starts at block 26,299,820, below the 998-row page; the read stops because 3,000 counting rows are in, so the history is neither complete nor cut — what the spec says for a busy wallet at its limit.

## Open

- Then archive, sync specs, merge into main when the owner asks. After `add-tornado-linking` is also merged: `tornado.TXLIST_PAGE` uses `etherscan.MAX_OFFSET`.
