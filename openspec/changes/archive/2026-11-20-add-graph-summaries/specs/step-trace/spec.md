## ADDED Requirements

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

## MODIFIED Requirements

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

### Requirement: Saved investigation file
*Save investigation* SHALL download a JSON file with format number 2, chain, asset, seed, fan-out, steps (rows or expansions) and notes per address. *Open* SHALL read files of format 1 and 2 without a server request, redraw the same graph with the file's fan-out, and refuse the whole file when its shape is wrong, its chain unknown, a note exceeds 2000 characters, or it exceeds the maximum caps; a file within the maximum but over the server's caps SHALL be refused with a message naming the option to raise. File text SHALL be escaped.

#### Scenario: Save and open
- **WHEN** the user saves an investigation with an expanded summary and opens the file in a new page
- **THEN** the same nodes, summaries, arrows and notes are shown and no request is made

#### Scenario: Format 1 file
- **WHEN** the user opens a file saved before this change
- **THEN** it is drawn with the server's fan-out

#### Scenario: Tampered file
- **WHEN** the opened file has 20000 transfers
- **THEN** nothing is drawn and the page says the file exceeds the graph caps

#### Scenario: Saved under raised caps
- **WHEN** a file with 450 addresses is opened on a server started with the default caps
- **THEN** nothing is drawn and the page says to start the server with `--graph-nodes 450` or more
