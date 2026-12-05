# HANDOFF — add-transfers-sorting

Branch `feat/transfers-sorting` off `main` 4435a34. Not pushed.

## Proposal (2026-12-05)

Owner asked for sorting in the Transfers tab (USD, crypto amount, newest / oldest) and agreed with the table review (date wrapped in three lines, amounts and selects cut, no USD). USD on the transfer's date is the separate `add-historical-usd`. Owner said go on 2026-12-05.

## Done (2026-12-05), one commit per task

- 1.1 + 1.2 (7a0aeb1) — `steptrace.sort_rows` / `sort_groups`, `ROW_SORTS` / `GROUP_SORTS` (group orders also have `_asc`; the delta spec says so); whole listing sorted before `_page`; amount orders group by symbol when several; `usd` per row (pricer asked once for the listed contracts) and per group (None when its price is unknown); `/api/transfers` checks `sort` per view (400 before any read), returns `sort` and `price_note`. Selftest 331.
- 2.1 (40ed173) — `TX_SORT_COLS`, `nextSort`, `sortHead` (aria-sort, ▾/▴); header clicks keep `txSortPref` for the next addresses; USD column and "USD at today's price" note; pager says Newer/Older only in time orders. Selftest 332; the older listing tests (sections 100, 101, Axelar) were given the new helpers in their node definitions.
- 2.2 (5dc2992) — `fmtDay` (UTC, 'DD.MM HH:MM' + year divider rows in time orders, 'DD.MM.YY' otherwise), `fmtAmt` (full value in the tooltip), nowrap cells and counterparty, compact filter selects; table padding and pill width trimmed. Selftest 333.
- 2.3 (3ac752a) — "Oldest of the N latest … read (back to DATE) — the history goes further back" above the table when a cut read is sorted oldest first (or groups `last_asc`). Selftest 334.
- 3.1 (9f01e9b) — README, architecture.md, ЛОКАЛЬНІ-ЗМІНИ.md.
- 3.2 — selftest without keys 2892/0; `openspec validate add-transfers-sorting --strict` valid; specs 36/36.

## Browser check (preview `chainrecon-offline`)

- 0xfa3f…6c49 (eth, from the store, ETH price from cache): every row order and every group order checked; USD ▾ starts at the 10,000 ETH transfer ($14.08M); USD ▴ at $23.85.
- At the default 352 px panel: table 289 px in a 308 px card, no wrapped date, amount or counterparty, selects not cut; light and dark.
- Cut Mantle history 0x7819…2866 (980 rows, all dust; noise shown), date ▴: "Oldest of the 980 latest transactions read (back to 2026-11-23) — the history goes further back.", year divider 2026.

## Next

Archive, sync the step-trace spec, merge into `main` and push when the owner asks. Then `add-historical-usd` (merge main first, task 0.1).
