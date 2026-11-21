## MODIFIED Requirements

### Requirement: Common-input clustering skips CoinJoins

`cluster` on Bitcoin SHALL NOT link addresses through inputs of a recognised CoinJoin in the history of any member it reads, and SHALL say how many CoinJoin transactions it skipped over the whole cluster. On Litecoin and Dogecoin it SHALL say that CoinJoins are not detected there.

#### Scenario: Address that mixed once
- **WHEN** `chainrecon cluster` runs on an address that co-signed one ordinary transaction with address A and one Wasabi 2 round with 80 other inputs, and A co-signed nothing else
- **THEN** the cluster is the address and A, and the output says "skipped 1 CoinJoin transaction (heuristic: coinjoin)"

#### Scenario: CoinJoin in a member's history
- **WHEN** member A, reached through an ordinary transaction, took part in a Whirlpool round
- **THEN** none of the round's other inputs join the cluster and the skipped count includes the round

#### Scenario: Litecoin
- **WHEN** `chainrecon cluster --chain ltc` runs
- **THEN** the output says CoinJoin transactions are not detected on Litecoin
