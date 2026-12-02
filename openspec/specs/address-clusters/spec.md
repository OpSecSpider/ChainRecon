# address-clusters Specification

## Purpose
Which addresses ChainRecon groups as one owner's on Bitcoin, Litecoin and Dogecoin by transitive common-input ownership, how a cluster is grown within stated caps, stored and continued across runs, how its method, confidence and completeness are reported in the terminal, JSON and web UI, and that a cluster is a heuristic lead that never becomes a label or risk.

## Requirements

### Requirement: Transitive common-input clusters
`chainrecon cluster ADDRESS` on Bitcoin, Litecoin, Dogecoin and Bitcoin Cash SHALL return the transitive common-input cluster of the address: every address that co-signed inputs of an ordinary (non-CoinJoin) transaction with the address or with another member, found by reading member histories breadth-first from the address. Each member SHALL carry its distance from the seed, the transaction that linked it, the number of linking transactions and whether its history was read.

#### Scenario: Two hops
- **WHEN** address S co-signed a transaction with A, and A co-signed another transaction with B, and the caps are not reached
- **THEN** the cluster of S contains S (distance 0), A (distance 1, via the first transaction) and B (distance 2, via the second)

#### Scenario: Same cluster from any member
- **WHEN** `cluster` runs on B after the cluster of S was stored
- **THEN** it shows the stored cluster with seed S and the same members, without reading any history already read

### Requirement: Growth is capped and the cap is reported
Growth SHALL stop at `--max-addresses` addresses (default 500, maximum 10,000) and after `--max-reads` member histories read in one run (default 25, 5 on Dogecoin, maximum 500); larger values SHALL be refused with an error naming the maximum. A cluster that reached a cap, has an unread member, a member whose history was cut, or a member not expanded SHALL be marked incomplete with its stop reason, in the terminal, the JSON and the web panel alike, and SHALL NOT be presented as complete.

#### Scenario: Read cap
- **WHEN** a stubbed explorer returns an endless supply of new co-signers and `cluster` runs with defaults
- **THEN** it reads 25 histories, stores the cluster as incomplete and prints "stopped after 25 histories read — N members not read yet; run again to grow"

#### Scenario: Address cap
- **WHEN** `cluster --max-addresses 100` reaches 100 members
- **THEN** no further member is added and the output says "stopped at 100 addresses"

#### Scenario: Cap above the maximum
- **WHEN** `cluster --max-reads 1000` runs
- **THEN** it exits with an error that names the maximum of 500 and reads nothing

### Requirement: Services are not expanded
A member whose shown label is of type `exchange`, `service`, `mixer`, `dex` or `bridge` SHALL be kept in the cluster but its history SHALL NOT be read, and the cluster SHALL say which member stopped growth and why. A cluster that passes 2,000 addresses SHALL stop growing with the reason "probably a service's wallet"; this stop SHALL NOT apply to a seeded mixer cluster. The seed's own history SHALL be read once even when it is labelled.

#### Scenario: Exchange hot wallet among the co-signers
- **WHEN** a member is labelled "Binance" (exchange)
- **THEN** its history is not read, the cluster is incomplete and the output says "reaches Binance (exchange) — not expanded"

### Requirement: Ordinary clusters stop at custodial mixers
A seed of a curated custodial mixer and a member of a seeded mixer cluster SHALL stop the growth of an ordinary cluster with the reason "reaches <mixer> (mixer; heuristic cluster) — not expanded", SHALL NOT be added to it, and the cluster SHALL be incomplete. `cluster` asked for such an address SHALL exit with an error naming the mixer.

#### Scenario: Cluster asked for a mixer's address
- **WHEN** `cluster ADDRESS` runs for a member of Blender.io's seeded cluster or one of its seeds
- **THEN** it exits with an error naming Blender.io as a mixer's heuristic cluster and pointing to `mixers show`, and reads nothing

#### Scenario: Ordinary cluster reaches a mixer cluster
- **WHEN** `cluster ADDRESS` grows to an unlabelled address that is a member of Blender.io's seeded cluster
- **THEN** that address is not added or read, the cluster is incomplete and the output says "reaches Blender.io (mixer; heuristic cluster) — not expanded"

### Requirement: Method and confidence
Every cluster SHALL carry `kind: heuristic`, method `common-input`, the method's one-line description and a confidence with its reason: `high` on Bitcoin when every link came from a transaction with fewer than 20 distinct input addresses, `medium` when any link came from a wider transaction not recognised as a CoinJoin, and `medium` on Litecoin and Dogecoin because CoinJoins are not detected there, and `medium` on Bitcoin Cash because CashFusion and other CoinJoins are not detected there.

#### Scenario: Wide transaction
- **WHEN** one member joined through a 35-input transaction that is not a recognised CoinJoin
- **THEN** the confidence is `medium` with the reason "1 link from wide transactions (≥ 20 inputs)" and that member is marked `wide`

#### Scenario: Litecoin
- **WHEN** `cluster --chain ltc` builds a cluster
- **THEN** its confidence is `medium` with the reason that CoinJoins are not detected on Litecoin

#### Scenario: Bitcoin Cash
- **WHEN** `cluster --chain bch` builds a cluster
- **THEN** its confidence is `medium` with the reason that CashFusion and other CoinJoins are not detected on Bitcoin Cash

### Requirement: Clusters are stored and grown incrementally
Clusters SHALL be stored in `~/.chainrecon/transfers.sqlite` with method, parameters, seed, times, stop reason and confidence, and per member its distance, linking transaction and read time. A later run on any member SHALL continue from the unread members within its caps and SHALL NOT re-read a read member unless `--fresh` is given. An interrupted run SHALL keep every member stored before the interruption. The output SHALL state the date of the oldest history read.

#### Scenario: Second run grows
- **WHEN** a cluster stopped after 25 reads and `cluster` runs again on the seed
- **THEN** it reads up to 25 more unread members, none of the first 25, and updates the stored cluster

#### Scenario: Rate limit during growth
- **WHEN** the explorer answers 429 after retries while reading the 7th member
- **THEN** the six members read so far stay stored, the cluster is incomplete and the output says to run again later

### Requirement: Clusters that meet are merged
When growth reaches a member of another stored cluster of the same chain and method, the two clusters SHALL be merged into one, and the output SHALL say so with the other cluster's seed and size. The merged cluster SHALL be complete only if both were.

#### Scenario: Merge
- **WHEN** clusters of S1 and S2 are stored separately and growth from S1 adds a member of S2's cluster
- **THEN** one cluster remains containing both, and the output says it merged a stored cluster with S2's seed and size

### Requirement: Merging with custodial mixer clusters
An ordinary cluster SHALL never absorb a seeded mixer cluster. Growth of a seeded mixer cluster SHALL absorb an ordinary cluster it reaches. Two seeded clusters of different mixers SHALL NOT be merged, and the one that grew into the other SHALL name it at the meeting address.

#### Scenario: Mixer cluster reaches an ordinary cluster
- **WHEN** Blender.io's seeded cluster grows to a member of a stored ordinary cluster seeded at U
- **THEN** the ordinary cluster becomes part of Blender.io's cluster and the output names U and its size

#### Scenario: Two mixers meet
- **WHEN** Sinbad's seeded cluster grows to a member of Blender.io's seeded cluster
- **THEN** both clusters stay separate, and Sinbad's output says "reaches Blender.io (mixer cluster) — not merged"

### Requirement: Offline and fresh modes
Under `--offline` `cluster` SHALL show only the stored cluster and SHALL NOT make any network request; with no stored cluster it SHALL say "offline: no stored cluster for this address". Under `--fresh` it SHALL re-read member histories, closest first, within the run's caps, bypassing the HTTP cache.

#### Scenario: Offline without a stored cluster
- **WHEN** `chainrecon --offline cluster ADDRESS` runs for an address in no stored cluster
- **THEN** it prints "offline: no stored cluster for this address" and makes no request

### Requirement: Cluster output
The terminal report SHALL show the summary (method, confidence and reason, size, histories read, complete or stop reason, as-of date, CoinJoins skipped), the labelled members, members with risk categories as leads, and the closest 50 members (`--show N` for more), then the heuristic caveat. `--json` SHALL print the cluster with every member. Untrusted text SHALL be escaped for the terminal and HTML.

#### Scenario: JSON
- **WHEN** `cluster ADDRESS --json` runs
- **THEN** the output is JSON with `kind` "heuristic", `method` "common-input", `confidence`, `complete`, `stop_reason`, `size` and `members`, each member with `address`, `distance`, `via_tx`, `read_at`, `label` and `risk_categories`

#### Scenario: Hostile label text
- **WHEN** a member's label is `<script>x</script>[bold]`
- **THEN** the terminal shows it as text and the web panel shows it escaped

### Requirement: Stored clusters in the store commands
`store clusters` SHALL list stored clusters (chain, seed, size, confidence, complete or stop reason, updated); `store info` SHALL count them and `store clear` SHALL delete them together with the stored transfers.

#### Scenario: Clear
- **WHEN** `store clear --yes` runs after a cluster was stored
- **THEN** `store clusters` lists nothing and `cluster --offline` on its seed says there is no stored cluster

### Requirement: Web cluster route
`GET /api/cluster?chain=&address=&grow=0|1&offset=` SHALL return the stored cluster (`grow=0`, or `{"cluster": null}` when none) or grow it once reading at most 5 member histories with the default address cap (`grow=1`); members SHALL be paged 200 at a time; a non-UTXO chain or invalid address SHALL give HTTP 400. The route SHALL NOT accept caps above the defaults.

#### Scenario: Page of members
- **WHEN** a stored cluster has 450 members and the page requests `offset=400`
- **THEN** the response has 50 members and `size` 450

#### Scenario: EVM address
- **WHEN** `/api/cluster?chain=eth&address=0x…` is requested
- **THEN** the response is HTTP 400

### Requirement: Cluster card in the side panel
The side panel Overview of a Bitcoin, Litecoin or Dogecoin address SHALL show the stored cluster's size, confidence and completeness with the stop reason, or a button that requests it; it SHALL offer to grow only when one more request can add members, and never offline.

#### Scenario: Offline stored cluster
- **WHEN** the page runs under `--offline` and the address has a stored incomplete cluster
- **THEN** the card shows it with "incomplete:" and its reason, and no grow button

### Requirement: A cluster is never a label or risk
A cluster SHALL NOT write to the label database, SHALL NOT give any member a label, type or risk points, and SHALL NOT change any member's shown label, risk score or assessment.

#### Scenario: Unlabelled member next to an OFAC-listed member
- **WHEN** a cluster contains an OFAC-listed address and an unlabelled address
- **THEN** `chainrecon label` on the unlabelled address still shows no label and risk 0, and the cluster output lists the OFAC member under "Members with risk categories (leads)"
