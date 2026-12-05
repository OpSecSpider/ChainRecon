# script-outputs Specification

## Purpose
UTXO inputs and outputs whose script has no address (P2PK, bare multisig, nonstandard, OP_RETURN carrying value) are kept as rows to or from `script:<type>`, with shares and fees over the whole transaction. They count in balances, the store and `verify`, and are never a counterparty, trace or graph node, cluster member or funder.

## Requirements

### Requirement: Inputs and outputs without an address are kept
On UTXO chains (btc, ltc, bch, doge), an input or output with a value above zero and no address (P2PK, bare multisig, nonstandard, or an OP_RETURN carrying value) SHALL appear in the address's transfers as a row whose counterparty is `script:<type>` (`p2pk`, `multisig`, `op_return`, `nonstandard`), with `kind` `script` and `script_type`. The address's share of a transaction, each funder's share and the fee SHALL be computed over all inputs and outputs, including those without an address.

#### Scenario: Received from a P2PK output only
- **WHEN** an address received 10 BTC in a transaction whose only input is a P2PK output
- **THEN** its transfers hold an incoming row of 10 BTC from `script:p2pk`

#### Scenario: Paid only to P2PK outputs
- **WHEN** an address spent its coins in a transaction that pays only P2PK outputs and change back to itself
- **THEN** its transfers hold an outgoing row to `script:p2pk` with the paid value, and its fee share is the transaction's real fee

#### Scenario: Mixed inputs
- **WHEN** an address received 1 BTC from a transaction funded 3 BTC by a P2PK input and 1 BTC by address A
- **THEN** the row from A is 0.25 BTC and the row from `script:p2pk` is 0.75 BTC

#### Scenario: Memo without value
- **WHEN** a transaction carries an OP_RETURN output of value 0
- **THEN** no row is made for that output, and THORChain or Chainflip marks are read as before

### Requirement: Script rows reconcile and are not payments
Script rows SHALL count in balances, the local store, `verify` and `GET /api/transfers` (with `kind` and `script_type`), and SHALL NOT make `script:<type>` a counterparty, a trace or graph node (so not a row of the CSV edge list either), a cluster member or a funder. Profiles and the web side panel SHALL list them on their own line per type and direction. Funder search SHALL say the first funds came from an output without an address when the earliest incoming row is a script row.

#### Scenario: Verify an address funded from P2PK outputs
- **WHEN** `chainrecon verify 15kDhRAcpgsugmh6mQsTcCHdvbsuYncEEV --chain btc` runs with the full history read
- **THEN** the computed received total includes the P2PK rows, matches the chain's 104.63018456 BTC, and the status is VERIFIED

#### Scenario: Counterparties
- **WHEN** the top counterparties of an address with P2PK rows are listed
- **THEN** no counterparty named `script:p2pk` appears, and the rows are listed as "From P2PK outputs"

#### Scenario: Stored by an earlier version
- **WHEN** a store written before this change is opened
- **THEN** its btc, ltc, bch and doge rows are read again from the network on next use, and rows of other chains are kept
