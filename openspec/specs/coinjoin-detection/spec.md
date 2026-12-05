# coinjoin-detection Specification

## Purpose
Which Bitcoin and Bitcoin Cash transactions ChainRecon calls CoinJoins, how it marks them in transfers, traces, clusters and case files, and that the result is a heuristic that obscures the trail, never a label or a risk score.

## Requirements

### Requirement: CoinJoin transactions are recognised on Bitcoin

ChainRecon SHALL check every Bitcoin transaction it reads against CoinJoin rules and SHALL name the protocol and a confidence for each one it recognises: `whirlpool`, `wasabi1`, `wasabi2` with confidence `high`, and `equal-output` (JoinMarket-like and others) with confidence `medium`. A transaction with a coinbase input SHALL never be a CoinJoin. A transaction that matches no rule SHALL be treated as before. Litecoin and Dogecoin transactions SHALL NOT be checked.

#### Scenario: Whirlpool round
- **WHEN** a Bitcoin transaction has five inputs and five outputs, all native SegWit, every output pays the same amount equal to a Whirlpool pool size, and every input is that amount or slightly more
- **THEN** it is recognised as a CoinJoin with protocol `whirlpool`, confidence `high`, and the pool amount as its denomination

#### Scenario: Wasabi 2 round
- **WHEN** a Bitcoin transaction mined after Wasabi 2 started has at least 50 inputs, all native SegWit or Taproot, and more than 80% of its outputs are standard Wasabi 2 denominations
- **THEN** it is recognised as a CoinJoin with protocol `wasabi2` and confidence `high`

#### Scenario: Generic equal-output CoinJoin
- **WHEN** a transaction matches no protocol rule but has one group of at least three equal outputs, as many other outputs as that group at most, at least as many distinct input and output scripts as the group, and no single input that could pay an equal output and a change output by itself
- **THEN** it is recognised as a CoinJoin with protocol `equal-output` and confidence `medium`

#### Scenario: Ordinary payment with two equal outputs
- **WHEN** a transaction pays two equal amounts to two addresses from one input
- **THEN** it is not recognised as a CoinJoin

#### Scenario: Known false positives
- **WHEN** the offline fixtures include transactions listed in crocs-muni `false_cjtxs.json`
- **THEN** none of them is recognised as a CoinJoin of the protocol the list belongs to

### Requirement: CoinJoin transfers are not payments

Transfer rows built from a recognised CoinJoin SHALL carry `kind` `coinjoin`, the protocol and the confidence, and SHALL NOT count as value sent to, or received from, any counterparty in counterparty totals, profiles, assessments, funder search and drain detection. They SHALL stay in the local store, in transfer exports (CSV/JSON, with the `kind` column) and in balance checks against the chain's totals, which SHALL reconcile as before.

#### Scenario: Address mixes its coins
- **WHEN** an address spends 0.0105 BTC into a Whirlpool round and the store is read for its counterparties
- **THEN** none of the round's other output addresses appears as a recipient of the address
- **AND** the transfers export lists the rows with `kind` `coinjoin`

#### Scenario: Balance check after mixing
- **WHEN** `verify` checks an address whose history contains CoinJoin rows
- **THEN** the reconciliation against the chain's totals passes as it did before the change

#### Scenario: Stored history from before the change
- **WHEN** a store written by an earlier version is opened
- **THEN** its Bitcoin rows are read again from the network on next use so they carry CoinJoin marks, and rows of other chains are kept

### Requirement: Trace stops at a CoinJoin and says so

`trace`, `/api/trace` and graph exports SHALL show where traced funds entered (direction `out`) or came out of (direction `in`) a CoinJoin as a terminal step marked `heuristic: coinjoin` with protocol, denomination, transaction count and value, and SHALL NOT follow the trail through it. Other flows SHALL be traced as before. Findings SHALL include one `heuristic` entry per address and protocol with method `coinjoin`, confidence, value and transaction ids.

#### Scenario: Funds go into Whirlpool
- **WHEN** `chainrecon trace` follows an address that sent funds into two Whirlpool rounds and paid one ordinary address
- **THEN** the tree shows one step "CoinJoin (Whirlpool, 0.01 BTC, 2 tx) — trail obscured, not followed [heuristic: coinjoin]" with no children
- **AND** the ordinary address is followed as before

#### Scenario: Graph JSON
- **WHEN** `/api/trace` builds the graph for the same address
- **THEN** the response contains a node of type `coinjoin` marked terminal with protocol and confidence, and an edge from the address to it with the value and transaction count

#### Scenario: Backward trace
- **WHEN** `chainrecon trace --direction in` follows an address that received a CoinJoin output
- **THEN** the round's other participants are not listed as funders and the tree shows the CoinJoin as where the trail ends

#### Scenario: Offline
- **WHEN** `trace --offline` runs over stored history that contains CoinJoin rows
- **THEN** the same CoinJoin steps are shown without any network request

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

### Requirement: CoinJoin results are leads, not labels or risk

A CoinJoin result SHALL NOT be stored in the label database, SHALL NOT give any address (participants or coordinator) a label, a label type or risk points, and SHALL NOT change which label is shown. Case files (Markdown, HTML, JSON) SHALL list CoinJoin findings with the method, the one-line description of what it assumes, the protocol and the confidence, in the same place as other heuristic findings. Text shown in them comes from the rules, not from chain data.

#### Scenario: Case file
- **WHEN** `chainrecon report` is written for an address whose trace reached a Wasabi 2 round
- **THEN** the case file lists "CoinJoin (Wasabi 2.x, confidence high) — heuristic: coinjoin" with its description and transaction ids
- **AND** the address's risk score and labels are the same as when the round is ignored

#### Scenario: Label lookup
- **WHEN** `chainrecon labels why` runs for any participant of a recognised round
- **THEN** it shows no CoinJoin label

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
