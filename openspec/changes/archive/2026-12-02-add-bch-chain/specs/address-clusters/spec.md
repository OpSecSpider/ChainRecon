## MODIFIED Requirements

### Requirement: Transitive common-input clusters
`chainrecon cluster ADDRESS` on Bitcoin, Litecoin, Dogecoin and Bitcoin Cash SHALL return the transitive common-input cluster of the address: every address that co-signed inputs of an ordinary (non-CoinJoin) transaction with the address or with another member, found by reading member histories breadth-first from the address. Each member SHALL carry its distance from the seed, the transaction that linked it, the number of linking transactions and whether its history was read.

#### Scenario: Two hops
- **WHEN** address S co-signed a transaction with A, and A co-signed another transaction with B, and the caps are not reached
- **THEN** the cluster of S contains S (distance 0), A (distance 1, via the first transaction) and B (distance 2, via the second)

#### Scenario: Same cluster from any member
- **WHEN** `cluster` runs on B after the cluster of S was stored
- **THEN** it shows the stored cluster with seed S and the same members, without reading any history already read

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
