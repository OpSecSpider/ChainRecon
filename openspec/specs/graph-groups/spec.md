# graph-groups Specification

## Purpose
What this machine knows about the addresses drawn on a graph, and how the graph uses it: `GET /api/graph-facts` gives each address's label, entity, risk and stored common-input cluster from local databases only; node tooltips show the entity and cluster; *Group by entity / cluster* draws addresses of one entity or one stored cluster as one node, derived at draw time and never saved; and GraphML, GEXF and CSV exports carry the same facts and the counterparties a trace left out as summary nodes.

## Requirements

### Requirement: Graph facts route
`GET /api/graph-facts?chain=C&addresses=A,B,…` SHALL return, for each listed address, its shown label and type, entity (`{id, name, how}` or null), risk score and categories, and stored common-input cluster (`{id, size, confidence, complete}` or null; Bitcoin, Litecoin and Dogecoin only), plus the date of the label database.

#### Scenario: Known exchange address
- **WHEN** the page asks for an Ethereum address labelled "Binance 14" whose entity is `binance`
- **THEN** the answer for it has type `exchange`, entity name "Binance" and `cluster` null

#### Scenario: Stored cluster member
- **WHEN** the page asks for a Bitcoin address that is a member of stored cluster 12 (500 members, `high`, incomplete)
- **THEN** its `cluster` is `{id: 12, size: 500, confidence: "high", complete: false}`

### Requirement: Graph facts are local and bounded
`/api/graph-facts` SHALL read only the local label database and `transfers.sqlite` and SHALL NOT make any network request, in every mode. More than 100 addresses, an unknown chain or an address invalid for the chain SHALL give 400 before any read.

#### Scenario: Offline
- **WHEN** the server runs with `--offline` and the page asks for 40 addresses
- **THEN** the route answers from the local databases with no network request, as without `--offline`

#### Scenario: Too many addresses
- **WHEN** a request lists 101 addresses
- **THEN** the response is 400 "at most 100 addresses a request" and nothing is read

### Requirement: Entity and cluster on graph nodes
In the auto trace and the step graph, a drawn address's tooltip SHALL show its entity name and, where one is stored, its cluster (id, size, confidence, complete or not). Entity names and labels SHALL be escaped like chain text.

#### Scenario: Tooltip
- **WHEN** a step adds a counterparty whose entity is Binance
- **THEN** hovering its node shows "entity: Binance"

#### Scenario: Hostile entity name
- **WHEN** an imported entity name is `<img src=x onerror=alert(1)>`
- **THEN** the tooltip shows the text literally and no element is created

### Requirement: Facts stay out of saved files
The page SHALL request facts in batches of at most 100 for drawn addresses it has none for and keep them until reload. Facts, groups and the grouping mode SHALL NOT be written into the journal or a saved investigation file.

#### Scenario: Saved file unchanged
- **WHEN** the user saves an investigation after facts were loaded and groups drawn
- **THEN** the file is format 2 with the same fields as before this change

### Requirement: Grouping drawn addresses
The page SHALL offer *Group by: none / entity / cluster*, default none. Two or more drawn addresses, not the seed and not summary nodes, that share an entity from their shown label's source, or a stored common-input cluster, SHALL be drawn as one group node. Groups SHALL be derived at draw time, so *Undo* stays exact.

#### Scenario: Seven deposit addresses
- **WHEN** the graph draws seven addresses whose entity is Binance and the user picks *Group by: entity*
- **THEN** one node "Binance · 7 addresses" replaces them

#### Scenario: One member only
- **WHEN** only one drawn address has the entity Kraken
- **THEN** it is drawn as before, not as a group

#### Scenario: Seed in a cluster
- **WHEN** the seed belongs to a stored cluster with three other drawn addresses
- **THEN** the seed stays its own node and the other three form a group

#### Scenario: Disputed label
- **WHEN** an address's shown label is disputed
- **THEN** it has no entity and is not grouped by entity

#### Scenario: Undo after grouping
- **WHEN** the user groups by entity and then presses *Undo*
- **THEN** the last step is removed and the groups are recomputed from the remaining journal

### Requirement: Group nodes and arrows
A group node SHALL be labelled with the entity name or cluster id and the number of members on the graph; a cluster group SHALL also show method, confidence, size, "incomplete" when incomplete, the word "heuristic" and a dashed border. Arrows to and from members SHALL be joined per other end and symbol; arrows between members SHALL NOT be drawn and SHALL be counted as internal transfers.

#### Scenario: Joined arrow
- **WHEN** the seed sent to each of seven grouped Binance addresses
- **THEN** one arrow from the seed to the group shows the summed value and ×7

#### Scenario: Cluster group label
- **WHEN** four drawn addresses belong to stored cluster 12 (500 members, `high`, incomplete)
- **THEN** the group reads "Cluster 12 · common-input, high · 4 of 500 on graph · incomplete · heuristic"

### Requirement: Group panel and ungrouping
Clicking a group node SHALL open a panel listing its members with label and totals (each opening its own address panel), its internal transfers, and *Ungroup*, which SHALL draw that group's members separately until reload or a mode change. Caps SHALL be counted on the ungrouped drawing.

#### Scenario: Ungroup
- **WHEN** the user opens "Binance · 7 addresses" and presses *Ungroup*
- **THEN** the seven addresses are drawn separately and other groups stay grouped

#### Scenario: Caps counted without groups
- **WHEN** the graph draws 300 addresses with grouping on, shown as 120 nodes, and the user adds a step with a new counterparty
- **THEN** the addition is refused as "the graph holds at most 300 addresses"

### Requirement: Export node attributes
GraphML, GEXF and CSV exports of a traced graph (`trace --export`, `/api/trace?format=…`) and of a step graph (`case export --format`) SHALL give each address node `entity_id`, `entity_name`, `cluster_id`, `cluster_confidence`, `risk` and `risk_categories`, empty when unknown. Text attributes SHALL be escaped for XML and neutralised in CSV.

#### Scenario: Gephi import
- **WHEN** the user exports a trace whose node 0xabc… is a Binance deposit address as GEXF
- **THEN** the node has `entity_name` "Binance" and `risk` 20

#### Scenario: Formula in an entity name
- **WHEN** an entity name is `=HYPERLINK("http://x")`
- **THEN** the CSV cell reads `'=HYPERLINK("http://x")`

### Requirement: Summary nodes in exports
A traced node with counterparties left out by branching, and a step graph summary, SHALL be exported as one node of kind `summary` with its counterparty count, value and transfer count, joined to its address by one edge.

#### Scenario: Others in the export
- **WHEN** a followed node had 17 counterparties left out by `--branching 3`
- **THEN** the export has a node of kind `summary` labelled "+17 recipients" joined to it
