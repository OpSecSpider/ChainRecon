# Tasks

## 1. Tools

- [x] 1.1 `tools/refresh_reference_cases.py`: `eth_fetcher` pages each list by the `endblock` cursor, 1000 rows a page, at most `PAGE_CAP = 5` pages; truncated only when the last page is full or the cursor does not move (decision 2). Verify: selftest with a stubbed `etherscan._call` — 2 full pages and a short one give all rows once; a 5th full page marks the address truncated; the boundary block is not doubled. Done: `eth_list(call, action, address, first, last)`, selftest section 104 (859 passed).
- [x] 1.2 `tools/reference_cases.py`: replay stubs take `startblock`/`endblock`, return at most `min(limit, etherscan.MAX_OFFSET)` rows (decision 3). Verify: selftest — a frozen list of 1500 rows with dust on top is read past the dust through `chains`; `ronin-2022`, `bybit-2025` (old window) and `dmm-2024` replay unchanged. Done: `_page()` in reference_cases.py, selftest section 105 (865 passed).

## 2. Bybit case

- [x] 2.1 Freeze `bybit-2025` with the window 2025-02-21 … 2025-03-03 (by hand, `ETHERSCAN_API_KEY`); case.json notes, `truncated`, facts (decisions 1, 4, 5). Verify: the tool reports pages, caps and size ≤ 3 MB; the window check and the cited facts pass. Done 2026-11-20: 12 addresses, 1547 kB, nothing truncated (seed 4,410 txlist rows); fan-out 40 and reaches-any hold; no new fact (decision 5: no source states the convergence on 0x1f9b…87ce). Until 2.2 selftest fails only on the accepted-output check of bybit-2025.
- [x] 2.2 Accept `expected.json` with `--expect bybit-2025` after showing the owner the new tree (decision 6). Verify: selftest passes for all three cases, also with `--offline` from the store. Done 2026-11-20: owner accepted the tree; the `--offline` replay of bybit-2025 found the checksummed-address store bug (design decision 7), fixed in `chains.py`; selftest sections 74 (bybit offline) and 106, 870 passed.

## 3. Checks and docs

- [x] 3.1 `openspec/docs/architecture.md` (Reference cases: paged freeze, the Bybit window; drop the note that the live CLI can show less), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs match the tool. Done 2026-11-20: Reference cases describe the paged freeze and replay stubs, the Bybit window and the per-list cap of 5 pages; the 'live CLI can show less' note is gone; the EVM history paragraph says rows and records are filed under the lowercase address; ЛОКАЛЬНІ-ЗМІНИ.md has a new section (incl. the checksum fix).
- [x] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate widen-bybit-case-window --strict`; HANDOFF.md. Verify: both pass. Done 2026-11-20: selftest 870 passed, 0 failed; change and `--specs` validate --strict pass; HANDOFF.md written.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/bybit-case-window` into `main` when the owner asks.
