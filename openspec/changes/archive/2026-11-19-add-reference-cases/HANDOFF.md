# Handoff — add-reference-cases

Phase-4 item 4.18 of the archived change `2026-11-19-add-open-attribution-sources`. Branch `feat/reference-cases` (off `main` b061ea0). Archived 2026-11-19: `openspec/specs/reference-cases/spec.md` created (5 requirements); merged into `main` the same day.

## State (2026-11-19)

All tasks done, one commit per step: proposal a9c1f4a; 1.1 194f985; 1.2 db4d634; 2.1 071cfbb; 2.2 5222ec0; 2.3 af2ed55; 3.1 185a443 (DMM and Bybit fixtures re-frozen there, see decisions 9–10); 3.2 3e025e8; 3.3 in the commit that adds this file. `openspec validate add-reference-cases --strict` passes; selftest **613 passed, 0 failed** (scratch venv with `.[web,pdf,labels]`).

- Replay: `tools/reference_cases.py` (`load`, `problems`, `replayed`, `run`, `facts`, `diff`, `accept`, `MISSING`, `NETWORK_CALLS`). Selftest sections 72 (helper), 73 (refresh tool), 74 (the three cases + `--offline` replay of `dmm-2024`).
- Tool: `tools/refresh_reference_cases.py <case>` (network; Etherscan key for eth) and `--expect <case>` (offline). Refuses a file containing any ChainRecon API key (owner request).
- Cases: `ronin-2022` (window to 2022-04-20; facts root `sanctioned`, reaches `mixer` = Tornado Cash router), `bybit-2025` (window 2025-02-21 only, owner decision; facts 40 × 10,000 ETH, FBI PSA addresses reached), `dmm-2024` (window to 2024-08-31; Beosin's 10 addresses paid; no heuristic fires on the peel chain up to depth 4).
- Code change outside tools: `chains.flows` breaks equal totals by address (decision 9), so `--branching` picks the same counterparties online and `--offline`.

## Not done / next

- Dust spam hides the Bybit fan-out on the full window (982 dust transfers from 2025-02-22 fill the 1000-row limit). Being planned in a separate change on branch `feat/evm-history-dust` (its own worktree `../chainrecon-evm-history-dust`); once it lands, widen `bybit-2025` to 2025-03-04, refresh and re-accept.
- None of the cases reaches a CoinJoin, dead end or off-ramp finding: the mixer / THORChain / eXch steps lie beyond depth 4 or across chains (items 4.13, 4.16). A later case could seed directly at a cited mixer-deposit address.
