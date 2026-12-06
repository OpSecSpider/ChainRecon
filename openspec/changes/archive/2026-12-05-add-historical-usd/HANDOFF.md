# HANDOFF — add-historical-usd

Branch `feat/historical-usd` off `main` 4435a34. Not pushed. Apply after `add-transfers-sorting` is merged (task 0.1).

## Proposal (2026-12-05)

Owner wants Transfers sorted by USD; today's price orders rows like the amount, so this adds USD on the transfer's day. Live probe 2026-12-05: `coins.llama.fi/batchHistorical` keyless, many coins and timestamps per request (ETH 2025-02-22 $2,724, 2018-01-01 $776; USDT contract $1). Day prices kept in cache.sqlite `day_prices`, ≤ 10 requests per listing. Waiting for the owner's go.

## Apply (2026-12-05)

- 0.1 — `main` dc21f59 merged.
- 1.1 + 1.2 (0e0ca9d) — `prices.day_prices(chain, [(contract, day)], symbols)`: table `day_prices` in cache.sqlite (design 3 gained `approx`, so ≈ survives offline), kept prices read also with `--fresh`, NULL asked again after 24 h, offline reads only; `batchHistorical` with `coins` + `searchWidth` only, 100 pairs a request, `hist_cap()` (env 1–50, default 10), newest days first, missed days asked 6 h wide and marked ≈, confidence < 0.9 ≈, 429 blocks DefiLlama for the command; `HIST` and `hist_note()` per command (reset by `reset_status`). Selftest 335.
- 2.1 (5369e8c) — `listing(day_pricer=…)` → `usd_at`, `usd_at_approx`; groups sum known rows (≈ when one is ≈ or unknown); `sort_rows`/`sort_groups` take the USD field; `/api/transfers?usd=today|historical` (400 otherwise), answer `usd`, `hist_note`. Scenario price corrected to 2658: the proposal's 2724 was not the UTC-midnight price. Selftest 336.
- 2.2 (09c671e) — `txUsd` switch (*USD: today* / *USD: on the date*), `txUsdPref` kept like the sort, `usd=historical` in the URL only when chosen; `usdCell` with ≈ and tooltip; note line with the cap. Selftest 337; sections 100/101/332–334 got `usdCell` in their node definitions.
  Browser pane, 0xfa3f…6c49 (eth): online server once — one batchHistorical request, two days kept (2025-02-21 $2,739.53, 2025-02-23 $2,763.64); then an offline server (port 8767; 8765 was held by an older offline server): *USD: on the date*, USD ▾ → 10,000 ETH $27.40M (today's price $12.96M), then 285.16 ETH $788.1K; counterparty view kept the switch; no console errors.
- 2.3 — live, one request each: DefiLlama's own `/prices/historical/<ts>/coingecko:ethereum` gives 2739.53 (2025-02-21) and 2763.64 (2025-02-23), the same as `batchHistorical`; through `day_prices` on a scratch home: WETH 2025-02-21 $2,740.17, ETH $2,739.53, WETH 2024-01-18 $2,517.31 — one request, nothing over the cap.
- 3.2 — selftest without keys 2917/0 (sections 335–337 new); `openspec validate add-historical-usd --strict` valid; specs 36/36. Not pushed; archive and merge on the owner's word.
