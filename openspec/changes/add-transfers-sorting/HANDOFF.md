# HANDOFF — add-transfers-sorting

Branch `feat/transfers-sorting` off `main` 4435a34. Not pushed.

## Proposal (2026-12-05)

Owner asked for sorting in the Transfers tab (USD, crypto amount, newest / oldest) and agreed with the table review (date wraps in three lines, amounts and selects cut, no USD). Server-side sort before paging, USD at today's price, sortable headers, one-line dates, cut-history note for oldest. USD on the transfer's date is the separate `add-historical-usd`. Sibling: `simplify-web-toolbar`. Waiting for the owner's go.
