# Proposal

## Why

The owner asked on 2026-12-05 to sort the *Transfers* tab by USD amount. `add-transfers-sorting` adds USD at today's price, but within one asset that orders rows exactly like the crypto amount: 1 ETH in 2017 and 1 ETH in 2025 get the same dollars. What an investigator means by "the biggest transfer in dollars" is its value **on the day it moved** — the amount a victim lost, the size of a cash-out at the time.

Checked live on 2026-12-05: DefiLlama's keyless `coins.llama.fi/batchHistorical` returns prices for many coins and many timestamps in one request (ETH on 2025-02-22: $2,724; on 2018-01-01: $776; USDT on a contract key: $1), for native coins under `coingecko:<id>` keys and tokens under `<chain>:<contract>` — the same host and key forms ChainRecon already uses for today's token prices.

## What Changes

- **USD on the date, on request.** The *Transfers* tab gets a switch *USD: today / on the date*. Choosing *on the date* asks `/api/transfers` with `usd=historical`: each row's `usd_at` is its value × the asset's price on the UTC day of the transfer; groups add their rows' `usd_at` within known prices. Sorting by USD then uses `usd_at`.
- **Day prices kept forever.** A day's price does not change, so each (coin, day) answer is kept in a new table `day_prices` in `~/.chainrecon/cache.sqlite` without expiry; a listing asks only for days it lacks. `--fresh` does not re-ask kept days (they are history, not a live quote); a day DefiLlama could not price is asked again after 24 hours.
- **Bounded.** At most 1,000 rows per listing (as today) → at most 1,000 distinct days; up to 100 (coin, day) pairs per request, at most 10 requests per listing (`CHAINRECON_HIST_PRICE_REQUESTS`, 1–50). Days past the cap stay "—" and the panel says how many were not priced. On a 429 no further request is sent for that listing.
- **Said when unsure.** A price with DefiLlama confidence under 0.9, or from a point more than a day away from the transfer, is marked "≈" with the gap in the tooltip. Unknown is `null`, shown "—", never 0, sorted last.
- **Offline:** day prices from `day_prices` only; nothing sent.

Not in scope: historical USD in the CLI, reports, case files, Overview flows and the exposure ring (they stay at today's price; a later change can reuse `day_prices`); prices for tokens DefiLlama does not know.

**Network:** no new host — coins.llama.fi, new path `/batchHistorical`. Sent: coin keys (`coingecko:ethereum`, `ethereum:0x…` contracts) and UTC day timestamps; never the investigated address or any key. The set of days is a weak hint of which address is looked at; days are rounded to midnight and asked in batches. **No API key, no dependency.** New table in an existing file (`cache.sqlite`).

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `step-trace`: USD on the transfer's date in the listing and its sort.
- `network-access`: historical prices from coins.llama.fi — what is sent, caps, offline.

## Impact

- Code: `prices.py` (`day_prices`, batch historical lookup), `steptrace.py` / `webapp.py` (`usd=historical`, `usd_at`), `web/index.html` (switch, ≈ marks, cap note), `selftest.py`.
- Route: `GET /api/transfers` (`usd=today|historical`).
- Docs: README, `openspec/docs/architecture.md` (cache.sqlite table), `openspec/docs/security.md` (what reaches DefiLlama), `ЛОКАЛЬНІ-ЗМІНИ.md`.
- Order: apply after `add-transfers-sorting` is merged (it adds the USD column and the sort this change switches).
