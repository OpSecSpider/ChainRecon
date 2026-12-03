## ADDED Requirements

### Requirement: CoinJoin transactions are recognised on Bitcoin Cash
ChainRecon SHALL check every Bitcoin Cash transaction it reads against `cashfusion` (confidence `high`, no denomination) and then the generic `equal-output` rule (confidence `medium`). A CashFusion round SHALL be a transaction with at least two inputs and an output of value 0 whose script is exactly `OP_RETURN`, a 4-byte push of `46555a00` (`FUZ\0`) and a 32-byte push. The Bitcoin-only rules SHALL NOT be applied to Bitcoin Cash, and a recognised round SHALL be treated as a Bitcoin one is.

#### Scenario: CashFusion round
- **WHEN** a Bitcoin Cash transaction has 63 inputs, 80 outputs with no two equal amounts, and output 0 of value 0 with script `6a0446555a0020` followed by 32 bytes
- **THEN** it is recognised as a CoinJoin with protocol `cashfusion`, confidence `high` and no denomination

#### Scenario: Marker of the wrong shape
- **WHEN** a Bitcoin Cash transaction carries `FUZ\0` followed by a 33-byte push, or a different 4-byte prefix, or the marker in an output of value above 0
- **THEN** it is not recognised as a CashFusion round

#### Scenario: Equal-output round on Bitcoin Cash
- **WHEN** a Bitcoin Cash transaction without the marker has ten inputs from five addresses, five equal outputs and five change outputs of different amounts, and no input could pay an equal output and a change output by itself
- **THEN** it is recognised as a CoinJoin with protocol `equal-output` and confidence `medium`

#### Scenario: Trace reaches a fusion
- **WHEN** `chainrecon trace --chain bch` follows an address that spent into a CashFusion round
- **THEN** the tree shows a terminal step "CoinJoin (CashFusion, 1 tx) — trail obscured, not followed [heuristic: coinjoin]" and the round's other outputs are not followed

### Requirement: Stored Bitcoin Cash data is refreshed
Bitcoin Cash transfer rows and common-input clusters stored before this change SHALL NOT be used again: rows SHALL be read again from the network on next use so they carry CoinJoin marks, and clusters SHALL be dropped so a later run rebuilds them without CoinJoin links.

#### Scenario: Stored Bitcoin Cash history from before the change
- **WHEN** a store written by an earlier version is opened
- **THEN** its Bitcoin Cash rows are read again from the network on next use, its Bitcoin Cash common-input clusters are dropped, and rows and clusters of other chains are kept

## MODIFIED Requirements

### Requirement: Common-input clustering skips CoinJoins

`cluster` on Bitcoin and Bitcoin Cash SHALL NOT link addresses through inputs of a recognised CoinJoin in the history of any member it reads, and SHALL say how many CoinJoin transactions it skipped over the whole cluster. On Litecoin and Dogecoin it SHALL say that CoinJoins are not detected there.

#### Scenario: Address that mixed once
- **WHEN** `chainrecon cluster` runs on an address that co-signed one ordinary transaction with address A and one Wasabi 2 round with 80 other inputs, and A co-signed nothing else
- **THEN** the cluster is the address and A, and the output says "skipped 1 CoinJoin transaction (heuristic: coinjoin)"

#### Scenario: CoinJoin in a member's history
- **WHEN** member A, reached through an ordinary transaction, took part in a Whirlpool round
- **THEN** none of the round's other inputs join the cluster and the skipped count includes the round

#### Scenario: Bitcoin Cash address that fused
- **WHEN** `chainrecon cluster --chain bch` runs on an address that co-signed one ordinary transaction with address A and one CashFusion round with 62 other inputs
- **THEN** the cluster is the address and A, and the output says "skipped 1 CoinJoin transaction (heuristic: coinjoin)"

#### Scenario: Litecoin
- **WHEN** `chainrecon cluster --chain ltc` runs
- **THEN** the output says CoinJoin transactions are not detected on Litecoin
