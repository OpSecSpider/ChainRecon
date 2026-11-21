# Handoff — widen-bybit-case-window

Follow-up of `add-reference-cases` and `add-evm-history-paging`: the `bybit-2025` reference case now covers 2025-02-21 … 2025-03-03 (the theft and the emptying of the 10,000 ETH wallets), frozen and replayed page by page past the dust on the seed. Branch `feat/bybit-case-window` (off `main` d9b87fa), main checkout, no worktree, not pushed, not merged.

## State (2026-11-20)

All tasks done, one commit per step (find them by message: "propose widen-bybit-case-window", "(widen-bybit-case-window 1.1)" … "(widen-bybit-case-window 3.1)"; 3.2 is the commit that adds this file). `openspec validate widen-bybit-case-window --strict` and `openspec validate --specs --strict` pass; selftest **870 passed, 0 failed** (offline, no API keys, `PYTHONPATH=src .venv/bin/python3 selftest.py`; baseline on `main` 849/0).

- Refresh tool (`tools/refresh_reference_cases.py`): `eth_list()` pages each Etherscan list by the `endblock` cursor, `ITEM_CAP` = 1000 rows a page, `PAGE_CAP` = 5; the lowest block of a full page is dropped and read whole on the next page (no hash de-dup); truncated at the 5th full page or when the cursor cannot move. Selftest section 104.
- Replay (`tools/reference_cases.py`): `_page()` — Etherscan stubs take `startblock`/`endblock` (inclusive), sort by block then time, return at most `min(limit, etherscan.MAX_OFFSET)` rows. Selftest section 105; Ronin and DMM unchanged.
- Case `bybit-2025`: 12 addresses, 1547 kB, nothing truncated; seed 4,410 `txlist` rows in the window (close to the 5000 cap); facts `fan-out` and `reaches-any` hold; no new fact (no source states the convergence on 0x1f9b…87ce); `expected.json` accepted by the owner.
- Bug fixed (design decision 7): a checksummed EVM address missed its stored history (rows are lowercase), so a second read went incremental and rewrote the record with one row and `--offline` was empty. `chains.transfers` and `history_cut` lowercase EVM addresses; `store.py` unchanged. New `evm-history` requirement; selftest section 106; section 74 also replays `bybit-2025` with `--offline`.
- Docs: `openspec/docs/architecture.md` (Reference cases; EVM history store keys), `ЛОКАЛЬНІ-ЗМІНИ.md`.

## Merging into `main`

`main` (= `origin/main`, d9b87fa) has not moved since the branch point; `--no-ff` to match earlier changes; no conflicts expected.

## Not done / next

- Archive the change and sync the specs; merge into `main` and push when the owner asks.
- Out of scope: ERC-20 legs of the Bybit theft (stETH, mETH, cmETH), the trail after 2025-03-03 (THORChain, eXch, OTC).
- The seed's 4,410 rows are near the 5-page cap: a later refreeze with more dust may mark it truncated.
- Still pending from earlier: 4.7 follow-ups of the step trace UI.
