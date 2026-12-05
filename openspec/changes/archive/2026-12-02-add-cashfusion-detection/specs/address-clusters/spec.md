## MODIFIED Requirements

### Requirement: Method and confidence
Every cluster SHALL carry `kind: heuristic`, method `common-input`, the method's one-line description and a confidence with its reason: `high` on Bitcoin and Bitcoin Cash when every link came from a transaction with fewer than 20 distinct input addresses, `medium` when any link came from a wider transaction not recognised as a CoinJoin, and `medium` on Litecoin and Dogecoin because CoinJoins are not detected there.

#### Scenario: Wide transaction
- **WHEN** one member joined through a 35-input transaction that is not a recognised CoinJoin
- **THEN** the confidence is `medium` with the reason "1 link from wide transactions (≥ 20 inputs)" and that member is marked `wide`

#### Scenario: Litecoin
- **WHEN** `cluster --chain ltc` builds a cluster
- **THEN** its confidence is `medium` with the reason that CoinJoins are not detected on Litecoin

#### Scenario: Bitcoin Cash
- **WHEN** `cluster --chain bch` builds a cluster whose every link came from a transaction with fewer than 20 distinct input addresses
- **THEN** its confidence is `high` with the same reason as on Bitcoin
