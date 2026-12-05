# Handoff — add-panel-overview-flows

Branch `feat/panel-overview-flows` off main 8308b1b. One commit per task (find them by message).

## State

All tasks done. Not pushed, not archived — waits for the owner.

## Live check (task 3.1), 2026-12-04, browser pane, `chainrecon --offline serve` on the owner's store

- **Panel width** (pane 1024 px wide): drag 352 → 544 px, kept after reload; ← gives 568; double-click resets to 352; `aria-valuemax` 614 (60%).
- **rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk (xrp)**: Profile "incoming 480 · 203.414106 XRP ≈ $165.85 (477 dust)", "outgoing 421 · 159.580494 XRP ≈ $130.11", tokens not read yet. Ring: received bridge 51% (103.414 XRP, 409 tx) / unlabelled 49% (100.000106 XRP, 71 tx); sent bridge 67% / unlabelled 33%. Unlabelled opens 10 linked counterparties.
- **0x16A4E49030E2D07D1D58590533651b761841f316 (xrplevm)**: 156 in (757.93 XRP, 155 dust) / 459 out (275.28 XRP). Ring: received unlabelled 90% / bridge 10%; sent unlabelled 64% / bridge 36%.
- **0x140c9ab92347734641b1a7c124ffdee58c20c3e3 (eth, Bybit hack)**: 44 in / 87 out, ~10 257.7 ETH each way; 87 lookalike rows left out. Ring: received unlabelled 97% / sanctioned 3% (FBI-attributed Bybit addresses, DPRK risk category); sent unlabelled 100%, sanctioned 23.9 ETH — first shown as "0%", now "<1%" (fixed during the check).
- No online check: both routes read the same rows as `/api/profile`, so they add no request of their own.

## Decisions changed on the way

- Task 1.1: dust stays in the totals (design decision 2) — leaving it out showed 3 incoming transfers for rhnu1.
- Task 1.2: no gambling category (labels fold it into service); `mining` is block-reward rows; `none` is rows without a counterparty (design decision 4).

## Checks

selftest (offline, no keys) 2770/0 — sections 316–320; `openspec validate add-panel-overview-flows --strict`; `openspec validate --specs --strict` 34/34.

## Later (not in this change)

- Indirect exposure (follow unlabelled counterparties to the next labelled one) — costs requests per counterparty, on request only.
