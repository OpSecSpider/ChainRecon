# HANDOFF — add-historical-usd

Branch `feat/historical-usd` off `main` 4435a34. Not pushed. Apply after `add-transfers-sorting` is merged (task 0.1).

## Proposal (2026-12-05)

Owner wants Transfers sorted by USD; today's price orders rows like the amount, so this adds USD on the transfer's day. Live probe 2026-12-05: `coins.llama.fi/batchHistorical` keyless, many coins and timestamps per request (ETH 2025-02-22 $2,724, 2018-01-01 $776; USDT contract $1). Day prices kept in cache.sqlite `day_prices`, ≤ 10 requests per listing. Waiting for the owner's go.
