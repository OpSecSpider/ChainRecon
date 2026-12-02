# flow-patterns Specification

## Purpose
Flag flow shapes that often mean layering — fan-out, fan-in, gather-scatter, scatter-gather and cycles — in the transfers ChainRecon has already read, as heuristic leads that never become labels, risk or trace stops.

## Requirements

### Requirement: Flow patterns are found in payment rows

ChainRecon SHALL find `fan-out`, `fan-in` and `gather-scatter` around an address and `scatter-gather` and `cycle` among the transfers of a drawn graph, with the thresholds of the design. Each result SHALL name its method, centre or members, degree, time span, value, symbol, transactions and confidence. Rows that are not payments, have no time or are hidden as noise SHALL NOT count, and no result SHALL mix symbols.

#### Scenario: Fan-out within a day
- **WHEN** an unlabelled address pays 6 distinct addresses within 5 hours in one symbol
- **THEN** a `fan-out` result names the address as centre, degree 6, the time span and the six transactions

#### Scenario: Below the threshold
- **WHEN** an address pays 4 distinct addresses within a day, or 6 addresses spread over a week with no 24 hours holding 5
- **THEN** no `fan-out` result is given

#### Scenario: Gather then scatter
- **WHEN** an address receives from 5 senders and within 24 hours pays at least half that value to 5 recipients
- **THEN** one `gather-scatter` result is given instead of a fan-in and a fan-out

#### Scenario: Time-respecting cycle
- **WHEN** drawn addresses A → B → C → A pay each other in that time order within 7 days
- **THEN** a `cycle` result lists A, B, C; the same payments in another time order give none

#### Scenario: CoinJoin and dust rows ignored
- **WHEN** an address's fan-out is made of `coinjoin` rows or of rows classified as `dust` or `fake_token`
- **THEN** no pattern result is given for them

### Requirement: Services are not pattern centres

An address whose shown label type is exchange, mixer, bridge, DEX or service, a THORChain, MAYAChain or Chainflip vault or router, or a member of a stored custodial-mixer cluster SHALL NOT be the centre of a fan, gather-scatter or scatter-gather, and a cycle through it SHALL NOT be given. The output SHALL say how many such addresses were not checked.

#### Scenario: Exchange hot wallet
- **WHEN** an address labelled as an exchange pays 50 addresses in an hour
- **THEN** no pattern result is given for it and the output says one service address was not checked

### Requirement: Patterns shown where the rows are already read

`profile`, `investigate` and `/api/profile` SHALL show the address's own fans and gather-scatter. `trace` and `/api/trace` SHALL show those of every expanded address and the scatter-gathers and cycles among drawn addresses, in the tree, findings, graph JSON and web tooltips. `case patterns` and `case export` SHALL show all five over a stored step graph. None SHALL make a request it would not make without patterns.

#### Scenario: Offline trace
- **WHEN** `trace` runs with `--offline` over stored rows that hold a fan-out
- **THEN** the same `fan-out` result is shown as online and no request is made

#### Scenario: Trace drawing unchanged
- **WHEN** a trace finds a cycle among drawn addresses
- **THEN** the drawn nodes and edges are the same as without pattern detection and the cycle is listed under the tree and in the graph JSON

### Requirement: Pattern results are leads, not labels or risk

A pattern result SHALL carry `kind` `heuristic` and its method, SHALL NOT be stored in the label database, SHALL NOT give an address a label, label type or risk points, and SHALL NOT stop or redirect a trace. Case files (Markdown, HTML, JSON, PDF) SHALL list pattern results with the method, the one-line description of what it assumes, the thresholds and the confidence, in the same place as other heuristic findings.

#### Scenario: Risk unchanged
- **WHEN** a report is made for an address with a `fan-out` result
- **THEN** its risk score and labels equal those of the same report without pattern detection, and `labels why` shows nothing from the pattern

### Requirement: Pattern exports

GraphML, GEXF and CSV exports of a traced graph and of a step graph SHALL give each address node a `patterns` attribute listing the methods it is centre or member of, empty when none, escaped for XML and neutralised in CSV.

#### Scenario: Export attribute
- **WHEN** a traced graph with a fan-out centred on address X is exported as GraphML
- **THEN** X's node has `patterns` = `fan-out` and other nodes have it empty

### Requirement: Pattern search is bounded

The cycle search SHALL stop after 200,000 steps and scatter-gather SHALL consider at most 100 recipients per centre; when a limit is reached the output SHALL say that the pattern search was cut. Rows dropped for lacking a time SHALL be counted and said.

#### Scenario: Cut search
- **WHEN** a step graph at its maximum caps makes the cycle search exceed its step limit
- **THEN** the results found so far are shown with a note that the search was cut
