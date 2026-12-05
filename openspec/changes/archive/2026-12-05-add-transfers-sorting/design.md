# Design

## Decisions

### 1. Sort on the server, then page

`steptrace.listing` already holds the whole classified listing (≤ 1,000 rows) before `_page`. A `sort` key function per order is applied there; `chronology` and `groups` keep their current order as the defaults. Sorting 1,000 rows costs nothing next to the read.

Stable ties: amount and USD orders break ties by newest time, then key, so paging never repeats or skips a row.

### 2. One symbol per comparison

A listing can hold more than one symbol (an XRP or Tron address with issued tokens, a counterparty view of several tokens). `amount_*` never compares amounts of different symbols: rows are ordered by symbol first only when several are present, and the panel shows the symbol divider. `usd_*` compares across symbols, which is what USD is for.

### 3. Today's price

Native: `prices.native_price(chain)`; tokens: `prices.token_prices` for the contracts on the listing (batch, cap 2,000, cache); stablecoins $1 as elsewhere. `usd` = value × price, `null` when unknown; `null` sorts last in both directions. `--offline`: cache only, any age, nothing sent (network-access "Prices offline" holds unchanged). The response carries `price_note` when prices are missing, as the profile does.

### 4. Table cells

Date cell: `DD.MM HH:MM` in UTC, `title` with the full ISO time; a divider row with the year when it differs from the row above (only in time orders). Value cell: up to 6 significant decimals, `title` with the full value. USD cell: `fmtUsd`. Header buttons carry `aria-sort`.

### 5. Kept choice

The chosen sort is kept in the panel state like view and direction; it is not saved in investigation files.

### 6. Cut histories

`history_cut` already reaches the listing. With `oldest`, the note above the table names how many rows were read and offers the existing "read more pages" control.
