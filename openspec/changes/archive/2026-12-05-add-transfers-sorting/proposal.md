# Proposal

## Why

The owner asked on 2026-12-05 for sorting in the side panel's *Transfers* tab — by USD amount, by crypto amount, by date, oldest or newest first — and agreed with the review of the table itself.

Today `/api/transfers` reads up to 1,000 rows and serves them 50 a page, always newest first (view *By time*) or most transfers first (view *By counterparty*); there is no other order, and because the list is paged on the server, the page cannot re-sort it by itself. Looked at in the browser pane on 2026-12-05 (0xfa3f…6c49, Bybit hack, 140 transfers):

- the date column wraps into three lines ("25- / 02- / 23") and shows no time of day, which matters in an investigation;
- amounts are cut at the column edge; there is no USD column;
- the filter selects are cut ("In and o", "Hide noi").

Reactor and TRM sort their transfer tables by clicking a column header and show the date with the time on one line.

## What Changes

- **Sort parameter.** `/api/transfers` gains `sort`: `newest` (default, today's order), `oldest`, `amount_desc`, `amount_asc`, `usd_desc`, `usd_asc`; the counterparty view gains `count` (default, today's order), `total`, `usd`, `last`, each with an `_asc` reverse. The whole read listing is sorted, then paged. Ties keep a stable order (time, then key).
- **USD at today's price.** Each row and group gets `usd` from the price the page already uses for the asset (native via CoinGecko, tokens via DefiLlama, stablecoins $1; cached; offline only from the cache). An unknown price is `null`, shown "—", sorted last. Because one listing is one asset, sorting by today's USD orders rows like sorting by amount; the panel says so under the table ("USD at today's price"). USD on the transfer's own date is the next change, `add-historical-usd`.
- **Header sorting.** The table headers *date*, *value* and *USD* sort on click (▾ / ▴ shows the order; a second click reverses it). In the counterparty view the headers are *transfers*, *total*, *USD*, *last*. The choice is kept while the user moves between addresses.
- **Readable table.** Date and time on one line (`23.02 06:48`; the year in a divider row when it changes, full UTC time in the tooltip); amounts never cut (narrower decimals, full value in the tooltip); filters in one compact row whose selects are not cut at the default panel width.
- **Honest ends.** When the read was cut (the address has more than the rows read), sorting by `oldest` shows a line above the table: "oldest of the N latest transfers read — the history goes further back", with the existing way to read more.

Not in scope: USD at the transfer's date (`add-historical-usd`), the toolbar above the graph (`simplify-web-toolbar`), CLI listings.

**Network, keys, files, dependencies:** no new host or key; today's prices come from the hosts already used (api.coingecko.com, coins.llama.fi) and their cache. No store change. Caps unchanged: at most 1,000 rows read per listing (`pages` as today), at most 2,000 tokens priced per request, 50 rows a page.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `step-trace`: listing sort orders, USD at today's price in the listing, sortable and readable transfers table.

## Impact

- Code: `steptrace.py` (sorting, `usd`), `webapp.py` (`sort` checked, prices), `web/index.html` (headers, date cell, filters, note), `selftest.py`.
- Route: `GET /api/transfers` (new optional `sort`; responses gain `usd` and `sort`).
- Docs: README *Step by step*, `ЛОКАЛЬНІ-ЗМІНИ.md`.
