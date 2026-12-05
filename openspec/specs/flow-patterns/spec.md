# flow-patterns Specification

## Purpose
Flag flow shapes that often mean layering — fan-out, fan-in, gather-scatter, scatter-gather, cycles, bipartite blocks and stacks — in the transfers ChainRecon has already read, as heuristic leads that never become labels, risk or trace stops.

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

`profile`, `investigate` and `/api/profile` SHALL show the address's own fans and gather-scatter. `trace` and `/api/trace` SHALL show those of every expanded address and the scatter-gathers, cycles, bipartite blocks and stacks among drawn addresses, in the tree, findings, graph JSON and web tooltips. `case patterns` and `case export` SHALL show all seven over a stored step graph. None SHALL make a request it would not make without patterns.

#### Scenario: Offline trace
- **WHEN** `trace` runs with `--offline` over stored rows that hold a fan-out
- **THEN** the same `fan-out` result is shown as online and no request is made

#### Scenario: Trace drawing unchanged
- **WHEN** a trace finds a cycle among drawn addresses
- **THEN** the drawn nodes and edges are the same as without pattern detection and the cycle is listed under the tree and in the graph JSON

#### Scenario: Block among drawn addresses
- **WHEN** a trace draws a 3 × 3 bipartite block
- **THEN** the block is listed under the tree, in the graph JSON and in the tooltips of its six addresses, and the drawing and risk are the same as without pattern detection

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

### Requirement: Bipartite blocks are found on graphs

With graph shapes, ChainRecon SHALL find a `bipartite` block: at least 3 senders and at least 3 other recipients within 24 hours in one symbol, every sender paying at least 2 of the recipients and every recipient paid by at least 2 of the senders. Each result SHALL name its senders, recipients, payment count, time span, value, transactions and confidence, and SHALL be a lead as in "Pattern results are leads, not labels or risk".

#### Scenario: Complete block within a day
- **WHEN** three unlabelled addresses each pay the same three other unlabelled addresses within 10 hours in one symbol
- **THEN** a `bipartite` result lists the three senders and the three recipients, 9 payments, confidence `medium`

#### Scenario: Fan-out next to fan-in is not a block
- **WHEN** one address pays five addresses and five other addresses pay a sixth within a day
- **THEN** no `bipartite` result is given

#### Scenario: Too slow
- **WHEN** the payments of a 3 × 3 block are spread over 30 hours with no 24 hours holding a block
- **THEN** no `bipartite` result is given

### Requirement: Stacks are found on graphs

With graph shapes, ChainRecon SHALL give a `stack` when at least 3 recipients of one bipartite block are senders of a second, the second starts no later than 24 hours after the first ends, and that middle sends at least half the value it received. A stack SHALL be given instead of its two blocks and of the scatter-gathers that run from its senders through its middle to its recipients, and SHALL name senders, middle and recipients.

#### Scenario: Two layers
- **WHEN** a 3 × 3 block pays three middle addresses and within 20 hours those three pay three further addresses as a block, moving most of the value
- **THEN** one `stack` result lists senders, middle and recipients, and neither block is listed as `bipartite` nor any sender-to-recipient path as `scatter-gather`

#### Scenario: Second layer too late
- **WHEN** the second block starts 30 hours after the first ends
- **THEN** two `bipartite` results are given and no `stack`

### Requirement: Block search leaves out services and is bounded

Service addresses, as in "Services are not pattern centres", SHALL be removed before blocks are searched and counted in the not-checked note. The block search SHALL share the cycle search's step limit and SHALL say when it was cut.

#### Scenario: Exchange in the block
- **WHEN** a block's recipients include an address labelled as an exchange and the others do not form a block without it
- **THEN** no `bipartite` result is given and the output counts the exchange as not checked
