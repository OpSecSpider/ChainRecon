# HANDOFF — add-indirect-exposure

Branch `feat/indirect-exposure` off main ee97466. One commit per task.

## Done

- 1.1 `exposure.indirect` (pro-rata walk, time windows, bounds, unresolved reasons); selftest 321.
- 1.2 `indirect=1&hops=N` on `/api/exposure`; selftest 322.
- 1.3 `chainrecon exposure` (direct tables, `--indirect`, `--hops`, `--json` = the route's answer via `exposure.answer`); an offline miss spends no read; selftest 323.
- 2.1 Button with hop choice, inner ring under the Unlabelled segment, indirect legend with unresolved reasons, reached counterparties with their main path ("mostly via … (N paths)"); selftest 324.
  - Found in the browser: the path shown was the one with the largest *single row*, so Axelar was shown via r4iEc… (≈1 XRP) instead of rNz56… (most of 24.7 XRP). Paths are now summed per path; the largest total is shown with the number of paths.
- 3.1 Live check (2026-12-04, online, then `--offline`):

| address | hops | reads | time online / offline | indirect received | indirect sent |
|---|---|---|---|---|---|
| rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk (xrp) | 2 | 8 | ≈50 s / 1.9 s | base 100.00: bridge 3.86 (1 hop, Axelar via rJJAm…); busy 95.71; small 0.42 | base 52.16: bridge 24.74 (1 hop, Axelar mostly via rNz56…, 5 paths); not seen 27.42; small 0.001 |
| 0x16A4E49030E2D07D1D58590533651b761841f316 (xrplevm) | 2 | 3 | 31 s / 1.3 s | base 683.44: all busy (one busy sender) | base 175.06: hop limit 169.64; busy 4.00; small 1.41 |
| same | 3 | — | 134 s | all busy | bridge 49.51 (3 hops, Axelar ITS); not seen 110.38; small 6.69; busy 4.00; loop 3.46; hops 1.02 |
| bc1qc779m8gec84k3t0ffvu0pps94zheht7lr7ueyn (btc, Coldcard collector) | 2 | 18 | 176 s / 1.3 s | base 398.49: mixer (CoinJoin) 100.87 at 2 hops, 502 counterparties; sanctioned 0.018 (OFAC SDN) at 2 hops; small 250.16; hops 40.19; busy 7.25 | nothing unlabelled (sent goes to a scam-labelled address) |

  Browser pane (online, rhnu1, hops 2): the inner ring is drawn under both Unlabelled segments; the sent Bridge row lists Axelar "mostly via rNz56…"; a path address opens its Overview.

  Group values plus unresolved values add up to the base in every run.

## Observations for the owner

- **First runs are slow** where the source is paced: 18 Bitcoin reads took ≈3 min, 25 would take longer; repeat runs come from the store in 1–2 s. The page shows a spinner meanwhile; the request has no timeout.
- **"Too small" can be large** on Bitcoin: the 1% stop is per intermediary, and victims' coins came in many inputs each under 1% of the 398 BTC base, so 250 BTC stops as *small*. A lower stop would hit the 25-read budget instead. Kept as designed; the reason is named in the answer.

- 3.2 Docs: README (exposure command, indirect ring), architecture, ЛОКАЛЬНІ-ЗМІНИ.
- 3.3 selftest (offline, no keys) 2797/0 — sections 321–324; `openspec validate add-indirect-exposure --strict`; `openspec validate --specs --strict` 35/35.

## Next

- Archive, sync specs, merge into main when the owner asks. At archive: update the Purpose of `counterparty-exposure` (it says indirect is not covered).
