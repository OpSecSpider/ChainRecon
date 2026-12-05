## ADDED Requirements

### Requirement: Listing sort orders
`/api/transfers` SHALL accept `sort`: for rows `newest` (default), `oldest`, `amount_desc`, `amount_asc`, `usd_desc`, `usd_asc`; for counterparty groups `count` (default), `total`, `usd`, `last`, each also with `_asc` for the reverse. The whole listing SHALL be sorted before it is paged, ties by newest time then key. Any other `sort` SHALL give HTTP 400 with an `error` before any upstream request.

#### Scenario: Largest first across pages
- **GIVEN** a listing of 120 rows
- **WHEN** the page requests `sort=amount_desc&page=2`
- **THEN** rows 51–100 of the whole listing by amount are returned, and no row of page 1 repeats

#### Scenario: Unknown order
- **WHEN** the page requests `sort=random`
- **THEN** the response is 400 with an `error` naming the accepted orders

### Requirement: Amounts of different symbols not compared
Sorting by amount SHALL NOT order amounts of different symbols against each other; when a listing holds several symbols, rows SHALL be grouped by symbol first. Sorting by USD SHALL compare across symbols.

#### Scenario: XRP and an issued token
- **GIVEN** a listing with 5 XRP and 1000 of an issued token
- **WHEN** it is sorted by `amount_desc`
- **THEN** the two symbols are listed apart, each largest first

### Requirement: USD at today's price in the listing
Each listed row and group SHALL carry `usd` at today's price of its asset, `null` when the price is unknown; unknown prices SHALL sort last in both directions and show "—". With `--offline` no price request SHALL be sent and prices SHALL come from the cache only. The panel SHALL say that USD is at today's price.

#### Scenario: Offline with no cached price
- **GIVEN** `--offline` and no cached ETH price
- **WHEN** the listing is sorted by `usd_desc`
- **THEN** every `usd` is `null`, the rows keep the newest-first order, and no request is sent

### Requirement: Sortable transfers table
The *Transfers* tab SHALL sort by clicking the date, value or USD header (counterparty view: transfers, total, USD, last); the header SHALL show the order, a second click SHALL reverse it, and the choice SHALL stay while other addresses are opened. Dates SHALL show day, month and time on one line with the full UTC time in the tooltip, and amounts SHALL NOT be cut.

#### Scenario: Oldest first
- **WHEN** the user clicks the date header twice
- **THEN** the oldest transfer read is listed first and the header shows ascending order

### Requirement: Oldest of a cut history said
When the read was cut and the listing is sorted oldest first, the panel SHALL say that these are the oldest of the latest N transfers read and that the history goes further back.

#### Scenario: Cut history
- **GIVEN** an address whose read stopped at 1,000 rows
- **WHEN** the user sorts oldest first
- **THEN** a line above the table says the history goes further back than the rows shown
