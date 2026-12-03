## ADDED Requirements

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

## MODIFIED Requirements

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
