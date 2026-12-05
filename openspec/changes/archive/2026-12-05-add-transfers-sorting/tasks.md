# Tasks

## 1. Listing

- [x] 1.1 `sort` in `steptrace.listing` for rows and groups, stable ties, symbol grouping for amount orders (decisions 1, 2); `webapp` checks `sort` (400 before any read). Verify: selftest — every order over a fixed listing, page 2 has no repeat, mixed symbols not compared, 400 on a bad value.
- [x] 1.2 `usd` per row and group at today's price, `null` sorted last, `price_note` (decision 3). Verify: selftest — stubbed prices, stablecoin $1, offline with and without a cached price sends nothing.

## 2. Panel

- [x] 2.1 Sortable headers with `aria-sort`, kept choice (decisions 4, 5); USD column and the "today's price" note. Verify: selftest on the header builder through node; browser pane — each order on 0xfa3f…6c49 from the store.
- [x] 2.2 Date on one line with year dividers, amounts not cut, compact filters (decision 4). Verify: browser at the default 352 px panel — no wrapped date, no cut select or amount; light and dark.
- [x] 2.3 Cut-history line for `oldest` (decision 6). Verify: selftest on the note; browser on an address with a cut history.

## 3. Checks and docs

- [x] 3.1 README *Step by step*, `ЛОКАЛЬНІ-ЗМІНИ.md`.
- [x] 3.2 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-transfers-sorting --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks. `add-historical-usd` builds on this change.
