# step-trace Specification

## Purpose
How the web UI traces step by step: the graph starts with one address, the side panel lists its transfers from `GET /api/transfers` with noise hidden and counted, the transfers the analyst ticks grow the graph as undoable steps under fixed caps, arrows group transfers per sender, receiver and asset, and an investigation with its notes is saved to and opened from a local file.

## Requirements

### Requirement: Step-by-step mode
The web page SHALL offer a mode switch with *Auto trace* and *Step by step*. In step-by-step mode, `Investigate` SHALL draw the investigated address alone, without calling `/api/trace`. *Auto trace* SHALL behave as before this change.

#### Scenario: Starting a step-by-step investigation
- **WHEN** the user selects *Step by step*, enters an address and presses `Investigate`
- **THEN** the graph shows one node, the investigated address
- **AND** no request to `/api/trace` is made

#### Scenario: Auto trace unchanged
- **WHEN** the user selects *Auto trace* and presses `Investigate`
- **THEN** the graph is the one `/api/trace` returns, as before

### Requirement: Transfer listing route
`GET /api/transfers` SHALL return the transfers of `address` on `chain` for `asset` in both directions, read the same way `trace` reads them (store first, `pages` as on `/api/trace`). The JSON SHALL carry `total`, `page`, `per_page`, `pages_total`, `hidden` counts by noise reason, `history_cut` when the read was cut, and `rows` (view `chronology`, newest first) or `groups` (view `counterparty`).

#### Scenario: First page of a listing
- **WHEN** the page requests `/api/transfers?address=<a>&chain=eth&asset=eth`
- **THEN** the response has at most 50 rows, newest first, and `pages_total` = ceil(`total` / 50)

#### Scenario: Counterparty view
- **WHEN** the page requests the same listing with `view=counterparty`
- **THEN** each group has the counterparty, direction, count, total, symbol, first and last time and the keys of its rows
- **AND** no total adds amounts of different symbols

#### Scenario: Request from another site
- **WHEN** a request to `/api/transfers` carries `Sec-Fetch-Site: cross-site`
- **THEN** the response is 403, as for every API route

### Requirement: Listing rows
Each row of the listing SHALL carry `key`, `hash`, `from`, `to`, `direction`, `counterparty`, `value`, `symbol`, `timestamp`, `noise`, `cp_label` and `cp_type`.

#### Scenario: Outgoing row
- **WHEN** the address sent 2 ETH to B
- **THEN** the row has `direction` `out`, `counterparty` B, `value` 2 and `symbol` `ETH`

### Requirement: Listing parameters checked
`per_page` SHALL default to 50 and be accepted from 1 to 200. Any other `per_page`, an invalid address or an invalid `pages` SHALL give HTTP 400 with a JSON `error` before any upstream request.

#### Scenario: per_page out of range
- **WHEN** the page requests `per_page=500`
- **THEN** the response is 400 with an `error` naming the accepted range

### Requirement: Stable transfer keys
Each listed transfer SHALL have a key built from its hash, normalised sender and receiver, token contract (empty for the native asset) and an index among rows equal in those parts. The same transfer SHALL get the same key in every listing of either of its addresses and on every read of the same stored history.

#### Scenario: Two token moves in one transaction
- **WHEN** one transaction moves the same token twice between the same two addresses
- **THEN** the two rows have keys ending in `:0` and `:1`

#### Scenario: Seen from both ends
- **WHEN** a transfer from A to B is listed for A and later for B
- **THEN** both listings give it the same key

### Requirement: Noise hidden in the panel only
The listing SHALL classify each row as `fake_token`, `lookalike`, `dust` or none, hide classified rows when `noise=hide` (the default) and count them in `hidden` by reason, and return them with their reason when `noise=show`. The classification SHALL NOT change `/api/trace`, graph exports, case files or which transfers can be added.

#### Scenario: Dust received
- **WHEN** an address received 0.00001 ETH from an unknown sender
- **THEN** the row is hidden by default and counted under `hidden.dust`

#### Scenario: Poisoning lookalike
- **WHEN** the address paid B and later received a zero-value transfer from C whose first and last characters match B's
- **THEN** C's row is classified `lookalike`
- **AND** with `noise=show` it is listed with that reason

### Requirement: Address panel with transfers
Clicking an address node SHALL open the side panel with an *Overview* tab (the profile cards shown before this change) and a *Transfers* tab listing the route's rows with paging, the chronology and counterparty views, filters for direction, counterparty and noise, and the counts of hidden rows by reason. When the read was cut, the tab SHALL show the history-cut note. All chain-derived text SHALL be escaped.

#### Scenario: Opening the transfers of a plain address
- **WHEN** the user clicks an unlabelled address and opens *Transfers*
- **THEN** the first page of its transfers is shown with "hidden: N dust, M lookalike" when any were hidden

#### Scenario: Token symbol with markup
- **WHEN** a listed token's symbol is `<img src=x onerror=alert(1)>`
- **THEN** the panel shows it as text and no script runs

### Requirement: Adding chosen transfers
The panel SHALL let the user tick transfers or whole counterparty groups and add them to the graph, and SHALL offer *Add all outgoing* and *Add all incoming* for the listed asset. An addition SHALL add the counterparties as nodes and the chosen transfers as edges, and SHALL be recorded as one step. *Undo* SHALL remove exactly the last step. A transfer already on the graph SHALL NOT be added twice.

#### Scenario: Following one transfer
- **WHEN** the user ticks one outgoing transfer of the seed to B and presses *Add to graph*
- **THEN** the graph shows the seed, B and one arrow from the seed to B

#### Scenario: Undo
- **WHEN** the user then presses *Undo*
- **THEN** the graph shows the seed alone again

#### Scenario: Continuing an auto trace
- **WHEN** an *Auto trace* graph is shown and the user adds a transfer of one of its nodes
- **THEN** the new node joins the existing graph and *Undo* returns to the auto-trace graph

### Requirement: Graph caps
The step graph SHALL hold at most 300 addresses and 3000 transfers. An addition that would exceed either SHALL be refused whole, leaving the graph unchanged, with a message naming the cap and the current count.

#### Scenario: Adding past the address cap
- **WHEN** the graph holds 295 addresses and the user adds transfers to 10 new counterparties
- **THEN** nothing is added
- **AND** the panel says "the graph holds at most 300 addresses (295 now); nothing added"

### Requirement: Parallel transfers as one arrow
Transfers between the same two addresses in the same symbol SHALL be drawn as one arrow labelled with their total, symbol and count. Clicking an arrow that stands for one transaction SHALL open that transaction on the explorer, as before this change. Clicking an arrow that stands for several SHALL list them in the panel with time, value and an explorer link per hash.

#### Scenario: Three payments in one arrow
- **WHEN** three USDT transfers from A to B are on the graph
- **THEN** one arrow from A to B reads "<total> USDT ×3"
- **AND** clicking it lists the three transaction hashes

#### Scenario: Arrow of one transaction
- **WHEN** an arrow stands for one transaction and the user clicks it
- **THEN** the transaction opens on the explorer in a new tab, as before this change

### Requirement: Heavy addresses load on request
For a node of type exchange, mixer or bridge, or with a cut history, the *Transfers* tab SHALL NOT request the listing until the user presses *Load transfers*.

#### Scenario: Clicking an exchange
- **WHEN** the user clicks a node labelled as an exchange and opens *Transfers*
- **THEN** no request to `/api/transfers` is made until *Load transfers* is pressed

### Requirement: Saved investigation file
*Save investigation* SHALL download a JSON file with the format number, chain, asset, seed, steps with their keys and edges, and notes per address. *Open* SHALL read such a file in the browser without a server request, redraw the same graph, and refuse the whole file with a message when its shape is wrong, its chain unknown, or it exceeds the graph caps or 2000 characters in a note. Text from the file SHALL be treated as untrusted and escaped.

#### Scenario: Save and open
- **WHEN** the user saves an investigation and opens the file in a new page
- **THEN** the same nodes, arrows and notes are shown and no request is made

#### Scenario: Tampered file
- **WHEN** the opened file has 5000 transfers
- **THEN** nothing is drawn and the page says the file exceeds the graph caps

### Requirement: Offline listing
When the server runs with `--offline`, the listing SHALL use only stored rows; an address with nothing stored SHALL give an empty listing with a note saying so, not an error.

#### Scenario: Offline, address never read
- **WHEN** the server runs with `--offline` and the user opens *Transfers* for an address never read
- **THEN** the listing is empty and says "offline: nothing stored for this address"
