## MODIFIED Requirements

### Requirement: Coinbase transactions are shown on Bitcoin
A coinbase transaction on Bitcoin, Litecoin, Dogecoin or Bitcoin Cash that pays the address SHALL appear in its transfers as an incoming row with `from` `coinbase`, `kind` `coinbase`, the value paid to the address, and `pool` naming the pool whose coinbase tag occurs in the coinbase script, else (on Bitcoin only) the pool one of whose payout addresses the transaction pays, else empty. Tags SHALL be compared as literal text, case-insensitively, never as patterns. Payout addresses SHALL NOT name a pool on any chain but Bitcoin.

#### Scenario: Block reward tagged by its pool
- **WHEN** an address received an output of a coinbase transaction whose script contains `/BlockfillsPool/` and the pools are stored
- **THEN** its transfers hold a "Block reward" row with pool "BlockFills" and that value

#### Scenario: Unknown miner
- **WHEN** a coinbase transaction carries no known tag and pays no known payout address
- **THEN** the row is shown with pool empty, displayed as "unknown miner"

#### Scenario: Tag with pattern characters
- **WHEN** a stored tag is `.*`
- **THEN** it matches only a script containing the two characters `.*`

#### Scenario: Offline
- **WHEN** the history with a coinbase row was stored and the user runs `chainrecon profile ADDRESS --chain btc --offline`
- **THEN** the row is shown with the same pool and no host is contacted

#### Scenario: History stored by an earlier version
- **WHEN** a store written before this change is opened
- **THEN** its Litecoin, Dogecoin and Bitcoin Cash rows are read again from the network on next use, and rows of other chains are kept

#### Scenario: Bitcoin Cash block reward
- **WHEN** `chainrecon verify bitcoincash:qpsjfuc0kk2rl87psshthfn8c4p8kml0lczcghr586 --chain bch` runs and the address was paid 3.09455851 BCH by coinbase tx `4755fd97…`
- **THEN** its transfers hold a "Block reward" row of 3.09455851 BCH and the received total reconciles with the chain

#### Scenario: Dogecoin coinbase from BlockCypher
- **WHEN** BlockCypher returns a transaction whose input has `output_index` −1 and no address
- **THEN** it is read as a coinbase transaction and the address it pays gets a "Block reward" row, not a payment from a script

#### Scenario: Payout address on another chain
- **WHEN** a Litecoin coinbase transaction carries no known tag and pays an address equal in text to a Bitcoin pool's payout address
- **THEN** the row's pool is empty
