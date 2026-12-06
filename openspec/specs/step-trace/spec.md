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
The step graph SHALL hold at most `--graph-nodes` drawn addresses (default 300, 50–1000; a summary node counts as one) and `--graph-transfers` transfers (default 3000, 100–10000). An addition or expansion that would exceed either SHALL be refused whole, leaving the graph unchanged, with a message naming the cap and the current count. `chainrecon serve` SHALL refuse a value outside the range before starting.

#### Scenario: Adding past the address cap
- **WHEN** the graph holds 295 addresses under the default caps and the user adds transfers that would draw 10 new addresses
- **THEN** nothing is added
- **AND** the panel says "the graph holds at most 300 addresses (295 now); nothing added"

#### Scenario: Summaries keep a step within the cap
- **WHEN** the graph holds 270 addresses and a step adds 200 new counterparties with fan-out 20
- **THEN** the step is added with 20 addresses and one summary node (291 drawn)

#### Scenario: Cap out of range
- **WHEN** the user runs `chainrecon serve --graph-nodes 5000`
- **THEN** the command fails naming the range 50–1000 and no server starts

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
*Save investigation* SHALL download a JSON file with format number 2, chain, asset, seed, fan-out, steps (rows or expansions) and notes per address. *Open* SHALL read files of format 1 and 2 without a server request, redraw the same graph with the file's fan-out, and refuse the whole file when its shape is wrong, its chain unknown, a note exceeds 2000 characters, or it exceeds the maximum caps. File text SHALL be escaped.

#### Scenario: Save and open
- **WHEN** the user saves an investigation with an expanded summary and opens the file in a new page
- **THEN** the same nodes, summaries, arrows and notes are shown and no request is made

#### Scenario: Format 1 file
- **WHEN** the user opens a file saved before this change
- **THEN** it is drawn with the server's fan-out

#### Scenario: Tampered file
- **WHEN** the opened file has 20000 transfers
- **THEN** nothing is drawn and the page says the file exceeds the graph caps

### Requirement: Saved file over the server's caps
A saved file within the maximum caps but over the caps the server was started with SHALL be refused whole on *Open* with a message naming the server option and the value that would open it.

#### Scenario: Saved under raised caps
- **WHEN** a file with 450 addresses is opened on a server started with the default caps
- **THEN** nothing is drawn and the page says to start the server with `--graph-nodes 450` or more

### Requirement: Offline listing
When the server runs with `--offline`, the listing SHALL use only stored rows; an address with nothing stored SHALL give an empty listing with a note saying so, not an error.

#### Scenario: Offline, address never read
- **WHEN** the server runs with `--offline` and the user opens *Transfers* for an address never read
- **THEN** the listing is empty and says "offline: nothing stored for this address"

### Requirement: Summary nodes in the step graph
When one step adds more new counterparties in one direction and symbol than the fan-out limit, the graph SHALL draw the largest by total value (ties by address) as addresses and the rest as one summary node labelled with their count, total, symbol and transfer count, joined to the step's address by one arrow. A counterparty already drawn SHALL never be summarised. Summarised transfers SHALL stay in the step, the saved file and the transfer cap.

#### Scenario: Adding all outgoing of a distribution wallet
- **WHEN** the fan-out limit is 20 and the user adds all outgoing ETH transfers of an address that paid 120 counterparties
- **THEN** the graph shows the 20 largest recipients as addresses and one node "+100 addresses" with one arrow from the address
- **AND** the status line counts all 120 counterparties' transfers

#### Scenario: Counterparty already on the graph
- **WHEN** a counterparty ranked below the fan-out limit is already drawn from an earlier step
- **THEN** it is drawn as itself, not counted in the summary

#### Scenario: Undo
- **WHEN** the user presses *Undo* after that step
- **THEN** the addresses and the summary node of the step are gone

### Requirement: Expanding a summary
Clicking a summary node SHALL list its counterparties in the panel with count, total and label, without a request, and SHALL offer *Expand chosen* and *Expand all*. An expansion SHALL draw the chosen counterparties as addresses, be recorded as one step that *Undo* removes, and be refused whole when it would pass the address cap.

#### Scenario: Expanding two addresses
- **WHEN** the user ticks two counterparties of a "+100 addresses" summary and presses *Expand chosen*
- **THEN** the two are drawn as addresses and the summary reads "+98 addresses"
- **AND** no request is made

### Requirement: Auto-trace summaries
`/api/trace` SHALL give each followed node whose counterparties `branching` left out an `others` object with their `count`, total `value` and `tx`, from the same read. The page SHALL draw it as a summary node. Clicking it SHALL offer *Load them*, which makes one `/api/transfers` counterparty request and lists the groups not on the graph for *Add to graph*. The terminal tree, exports and reference-case output SHALL NOT change.

#### Scenario: Recipients left out by branching
- **WHEN** the auto trace follows an address that paid 43 counterparties with `branching` 3
- **THEN** its node has `others.count` 40 and the graph shows "+40 more recipients"
- **AND** *Load them* makes exactly one request to `/api/transfers`

#### Scenario: Reference cases unchanged
- **WHEN** the reference cases are replayed offline
- **THEN** their tree text equals `expected.json` as before this change

### Requirement: Graph limits route
`GET /api/limits` SHALL return the address cap, transfer cap and fan-out limit the server was started with and the maximum caps. The page SHALL use them for new steps and say so in the status line when the route fails and it falls back to 300, 3000 and 20.

#### Scenario: Raised caps
- **WHEN** the server runs with `--graph-nodes 600`
- **THEN** `/api/limits` returns `nodes` 600 and the page refuses additions only past 600 addresses

### Requirement: Axelar legs in the transfer listing
`/api/transfers` SHALL add to each row with an Axelar counterparty a field `axelar`: `state` (`found`, `none` or `unread`), the leg as `trace` names it, Axelarscan's stored line, and `follow` entries (chain, address, direction, source). It SHALL come from the store only, with no Axelar or Axelarscan request. The counterparty, label and type SHALL stay as before; the panel SHALL show both lines under the counterparty, escaped.

#### Scenario: Payment to Axelar already traced
- **GIVEN** `chainrecon trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp` ran online after add-axelarscan-legs
- **WHEN** the page lists the transfers of rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum on xrp
- **THEN** the row of 99FA7EA43B40BE50597B6AA2CC022047C48A39E71BB96EFE4F7BF69CDF6B1E24 shows 12 XRP to 0xd2f641d990a132f5c20a0beacdd989c4a7030e14 on XRPL EVM and that Axelarscan shows it arrived, 11.8 XRP
- **AND** no request is made to the XRP Ledger or api.axelarscan.io

#### Scenario: Gas refund
- **WHEN** a listed row comes from the Axelar Gas Service and its transaction holds no Axelar transfer
- **THEN** its `axelar.state` is `none` and no lookup is offered

### Requirement: Axelar leg looked up on request
An `unread` row SHALL offer *Look up*, and the panel *Look up this page* (at most 50 rows per press, count and time named first). Both SHALL use `GET /api/axelar?address&chain&tx`, which SHALL answer with the same `axelar` field after at most one chain read and three Axelarscan requests, store what it found, and use only the store when offline.

#### Scenario: Looking up one payout
- **GIVEN** a payout row of rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk from rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw with nothing stored
- **WHEN** the user presses *Look up* on it
- **THEN** the row shows the payout and the sender Axelarscan names, and a second listing shows them without a request

### Requirement: Axelar lookup route checks its input
Before any upstream request, `/api/axelar` SHALL refuse with 400 a chain other than `xrp` or `xrplevm`, a malformed hash, or a transaction not in the address's stored history with an Axelar counterparty.

#### Scenario: A transaction the address never made
- **WHEN** the page requests `/api/axelar` for rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk with a hash not in its stored history
- **THEN** the response is 400 and nothing is requested upstream

### Requirement: Continue on the other chain
A `follow` entry whose chain ChainRecon reads and whose address is valid there SHALL be shown as a link that fills in a step-by-step investigation of that address, chain and direction in a new tab and does not start it. An entry on a chain ChainRecon does not read SHALL be named without a link.

#### Scenario: From the XRP Ledger to XRPL EVM
- **WHEN** the user clicks the continue link of the 99FA7EA4…1E24 row
- **THEN** a new tab opens with 0xd2f641d990a132f5c20a0beacdd989c4a7030e14, chain xrplevm and *Step by step* filled in
- **AND** no request is made until the user presses Investigate

### Requirement: Resizable side panel
The side panel SHALL be resizable by dragging its left edge and by the keyboard on that edge, between 300 px and 60% of the window width, and SHALL keep the width in the browser across reloads. Double-clicking the edge SHALL reset it to 352 px. The graph SHALL redraw in the remaining space without changing its zoom.

#### Scenario: Widening the panel
- **WHEN** the user drags the panel's edge 200 px to the left and reloads the page
- **THEN** the panel is 200 px wider than before, within the limits, and the graph fills the rest

#### Scenario: Stored width out of range
- **WHEN** the stored width is not a number or is wider than 60% of the window
- **THEN** the panel opens at the clamped width and no error is shown

### Requirement: Incoming and outgoing flows in Overview
The *Profile* card SHALL show the number of incoming and outgoing transfers and the totals received and sent of the native asset, with USD when priced, and the same per token for token rows already in the store, from the rows `/api/profile` reads. When the read was cut, the card SHALL say the numbers cover the latest transfers only. Overview SHALL start no token read.

#### Scenario: XRP address from the store
- **GIVEN** the owner's store with rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on xrp
- **WHEN** the page opens its Overview offline
- **THEN** Profile shows 480 incoming (203.41 XRP, 477 of them dust) and 421 outgoing (159.58 XRP)

#### Scenario: Tokens not read
- **WHEN** no token rows of the address are stored
- **THEN** Profile says tokens are not read yet and no token request is made

### Requirement: What the flow totals leave out
Fake tokens, lookalike transfers, self-transfers and CoinJoin rows SHALL be left out of the flow totals and their counts named. Dust SHALL stay in the totals and its count SHALL be named.

#### Scenario: Self-transfer
- **WHEN** the address sent 9 ETH to itself
- **THEN** neither total includes it and the card names one self-transfer

### Requirement: Counterparties ring in Overview
Overview SHALL show a *Counterparties (direct)* card with a ring whose left half is received and right half sent, split by counterparty category from `/api/exposure`, sized by USD or by native value when unpriced, with a legend of shares and amounts. Selecting a segment SHALL list its counterparties; selecting one SHALL open its Overview. All chain-derived text SHALL be escaped.

#### Scenario: Label with markup
- **WHEN** a counterparty's label is `<img src=x onerror=alert(1)>`
- **THEN** the ring's list shows it as text and no script runs

### Requirement: Indirect ring in Overview
The counterparties card SHALL offer a *Look further (indirect)* action with a hop count of 1–3 that asks `/api/exposure` with `indirect=1` and draws the answer as an inner ring split by category, unresolved value in grey, marked heuristic pro-rata, with hop counts in the legend. Selecting an indirect segment SHALL list the reached counterparties with their intermediary path and share, and the unresolved reasons; each address SHALL open its Overview. All chain-derived text SHALL be escaped.

#### Scenario: Path with markup in a label
- **WHEN** an intermediary on a path is labelled `<img src=x onerror=alert(1)>`
- **THEN** the path list shows it as text and no script runs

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

### Requirement: USD on the transfer's date
`/api/transfers` with `usd=historical` SHALL give each row `usd_at`, its value at the asset's price on the UTC day of the transfer, and each group the sum of its rows' known `usd_at`; USD sort orders SHALL then use `usd_at`. An unknown price SHALL be `null`, shown "—" and sorted last; a price DefiLlama gives with confidence under 0.9 or from more than a day away SHALL be marked approximate. Any other `usd` value SHALL give HTTP 400.

#### Scenario: Same amount, different days
- **GIVEN** two outgoing 1 ETH transfers, on 2018-01-01 and 2025-02-22
- **WHEN** the listing is sorted by `usd_desc` with `usd=historical`
- **THEN** the 2025 transfer is first, with `usd_at` 2658 (DefiLlama at 2025-02-22 00:00 UTC) and the other 776

#### Scenario: Switch in the panel
- **WHEN** the user switches *USD* to *on the date*
- **THEN** the USD column shows prices of each transfer's day and the note says so
