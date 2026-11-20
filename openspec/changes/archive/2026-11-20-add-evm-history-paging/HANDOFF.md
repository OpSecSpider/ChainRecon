# Handoff — add-evm-history-paging

Follow-up to phase-4 item 4.18 (`add-reference-cases`): the Bybit exploiter's 40 × 10,000 ETH payouts were hidden by 982 later dust rows on the first Etherscan page. Branch `feat/evm-history-dust` (off `main` b061ea0), worktree `../chainrecon-evm-history-dust`, not merged.

## State (2026-11-19)

All tasks done, one commit per step: proposal 43485f9; 1.1 bf2b841; 1.2 e37b944; 1.3 68a6b18; 2.1 a6a0c96; 2.2 249463e; 3.1 d293b78; 3.2 a77efdc; 3.3 538b224; 4.1 3c6aa26; 4.2 in the commit that adds this file. `openspec validate add-evm-history-paging --strict` and `openspec validate --specs --strict` pass; selftest **639 passed, 0 failed** (offline, API-key variables unset, project `.venv` from the main checkout with `PYTHONPATH=src`; PyYAML ≥ 6.0 from the `labels` extra was installed into that venv for this run — without it the TagPack checks are skipped and one check fails).

- Dust: `spam.DUST`, `spam.dust_threshold` (moved from `analysis`, which re-exports them).
- Fetcher: `etherscan.get_txs` / `get_internal_txs` take `startblock` / `endblock`; page 1 query is unchanged, so HTTP cache keys stay valid; `offset` clamped to 10,000.
- Reader: `chains._evm_native` pages newest first by block cursor while a page is full and counting rows < `limit`, up to `chains.HISTORY_PAGES` (`chains.pages_cap` contextvar per web request); returns rows plus a `History` record. A row counts when the address sent it or its value ≥ the dust threshold; all rows are returned and stored.
- Store: `user_version` 10, `fetched` gains `newest_block, oldest_block, pages, cut, dust, oldest_ts`; `store.history()`, `save(history=)`; stale records extend from `newest_block`, `--fresh` re-reads whole, `--offline` gives stored rows and the cut.
- Cut: `chains.history_cut`, `cut_summary`, `cut_note`; in-process `chains._READS` answers first. Shown in the trace tree, graph node and top-level `history_cut`, web banner `#cutBanner`, GEXF/GraphML/CSV attribute, case files (MD/HTML/JSON) "History cut".
- Caps: global `--history-pages` (default 5, 1–20); web `pages` on `/api/trace` and `/api/report`, 400 outside 1–20.
- Selftest sections 72–78.

## Merging into `main`

`main` has moved on (c8215ae, reference cases merged), so this is a merge, not a fast-forward, and it conflicts in two files where both branches appended at the end:

- `selftest.py`: `main` already has sections 72–74 (reference cases). Keep both; renumber this change's sections to 75–81.
- `ЛОКАЛЬНІ-ЗМІНИ.md`: keep both sections (reference cases first); update "розділи 72–78" here to the new numbers.

After merging, run the full selftest: the reference-case replays should be unchanged (design.md decision 7 — their stubs return short pages or end by de-duplication).

## Not done / next

- Not run against live Etherscan in this change; everything is checked with stubbed fetchers.
- ERC-20 (`tokentx`) histories are still read as one page: separate follow-up change (open question: reuse `--history-pages`).
- After merge: consider widening the Bybit reference-case window past 2025-02-21 and re-freezing it with paging.
- Archived 2026-11-20 at the owner's request: `openspec/specs/evm-history/spec.md` created (7 requirements); merged into `main` the same day.
