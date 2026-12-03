# mining-pools Specification

## Purpose
Mining pools from mempool's community list and the block rewards they explain: `update-labels` stores pool payout addresses as weak `miner` labels and the pools' coinbase tags; a coinbase transaction on Bitcoin, Litecoin, Dogecoin or Bitcoin Cash paying an address is shown as a block reward naming its pool (tag compared as literal text, else, on Bitcoin only, payout address), counts in balances and `verify`, and is never a counterparty, graph node, cluster member or funder.

## Requirements

### Requirement: Mining pool list is imported with the labels
`chainrecon update-labels` SHALL download mempool's `pools-v2.json` and store its pools (name, link, coinbase tags, payout addresses) and, for each payout address valid on Bitcoin and listed under one pool only, an imported label "<Pool> mining pool" of type `service`, category `miner`, strength weak, licence MIT. A failed or empty download SHALL keep the previous pools and labels.

#### Scenario: Pools imported
- **WHEN** the user runs `chainrecon update-labels` and the list holds a pool "BlockFills" with payout address `1PzVut5X6Nx7Mv4JHHKPtVM9Jr9LJ4Rbry`
- **THEN** `chainrecon labels why 1PzVut5X6Nx7Mv4JHHKPtVM9Jr9LJ4Rbry` shows "BlockFills mining pool" from dataset `mempool-mining-pools` with licence MIT, marked weak

#### Scenario: Address claimed by two pools
- **WHEN** one payout address is listed under two pools
- **THEN** it gets no mining-pool label and the update line counts it as skipped

#### Scenario: List unreachable
- **WHEN** raw.githubusercontent.com does not answer for the pool list
- **THEN** the previous pools and labels stay and the update line shows the error

### Requirement: Coinbase transactions are shown on Bitcoin
A coinbase transaction on Bitcoin, Litecoin, Dogecoin or Bitcoin Cash paying the address SHALL appear in its transfers as an incoming row: `from` `coinbase`, `kind` `coinbase`, the value paid to the address, and `pool` naming the pool whose coinbase tag occurs in the coinbase script, else (on Bitcoin only) the pool one of whose payout addresses the transaction pays, else empty. Tags SHALL be compared as literal text, case-insensitively, never as patterns.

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

### Requirement: Coinbase rows are not payments
Coinbase rows SHALL count in balances, in the local store and in the `GET /api/transfers` JSON (with `kind` `coinbase` and `pool`), and SHALL NOT make `coinbase` a counterparty, a trace or graph node, a cluster member or a funder. Funder search SHALL report newly mined coins with the pool when the earliest incoming row is a coinbase row.

#### Scenario: Balance check of a miner's address
- **WHEN** `chainrecon verify` checks an address that was paid block rewards
- **THEN** the received total includes the coinbase rows and reconciles with the chain's totals

#### Scenario: Counterparties
- **WHEN** the top counterparties of an address with coinbase rows are listed by `chainrecon profile` or the web side panel
- **THEN** no counterparty named `coinbase` appears and the block rewards are listed as "Block reward (<pool>)"

#### Scenario: First funding was a block reward
- **WHEN** `chainrecon funder ADDRESS --chain btc` runs and the earliest incoming row is a coinbase row from pool "BlockFills"
- **THEN** it prints "newly mined coins (block reward, BlockFills)" and names no funder address

#### Scenario: Transfers JSON
- **WHEN** the web UI asks `GET /api/transfers` for an address with a coinbase row
- **THEN** the row has `from` `coinbase`, `kind` `coinbase` and `pool`, and the side panel shows the pool name as text, not HTML
