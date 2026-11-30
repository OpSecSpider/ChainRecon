## MODIFIED Requirements

### Requirement: Swap legs shown as THORChain's record
For a recognised THORChain transaction, ChainRecon SHALL show the swap's other side as read from Midgard (chain, address, amount, transaction hash, status) and name it as THORChain's record with the host used. It SHALL NOT call it a heuristic nor add a label or risk score. For a destination ChainRecon reads, it SHALL give the command to trace there.

#### Scenario: ETH to BTC swap in a trace
- **GIVEN** the traced ETH address deposited 15.92 ETH to the router and Midgard records a successful swap paying 0.43816827 BTC to `bc1q…` in transaction `D2CF…`
- **WHEN** the user runs `chainrecon trace 0x… --chain eth`
- **THEN** under that edge a line shows 15.92 ETH → 0.43816827 BTC to `bc1q…`, the transaction hash and status success
- **AND** a line gives `chainrecon trace bc1q… --chain btc`
- **AND** the trace does not continue on Bitcoin by itself

#### Scenario: Payout seen from the receiving side
- **GIVEN** a Bitcoin address received a payout whose OP_RETURN is `OUT:<inbound hash>`
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc --direction in`
- **THEN** that edge shows the source chain, address, amount and transaction of the swap

#### Scenario: Pending swap
- **WHEN** Midgard records the swap as pending with no payout
- **THEN** the line says the swap is pending and no destination is shown

#### Scenario: Refunded swap
- **WHEN** Midgard records a refund for the deposit
- **THEN** the line says the funds were refunded to the sender and gives Midgard's reason as quoted text

#### Scenario: Funds stay on THORChain
- **WHEN** the swap's payout is a trade or secured asset to a `thor1…` address with no outbound transaction
- **THEN** the line says the funds stay on THORChain at that address and gives no trace command

#### Scenario: Destination on a chain ChainRecon does not read
- **WHEN** the payout is on Cosmos (GAIA)
- **THEN** the leg is shown with its chain name and a note that ChainRecon does not read that chain, and no trace command is given

#### Scenario: Payout on XRP
- **WHEN** Midgard records a successful swap paying XRP to `r…`
- **THEN** a line gives `chainrecon trace r… --chain xrp`

#### Scenario: XRP payment with a THORChain memo
- **WHEN** a traced XRP account paid THORChain's XRP vault with the memo `=:BTC.BTC:bc1q…`
- **THEN** gateway.liquify.com is asked about that transaction hash only, and the swap is shown under the edge as on Bitcoin

#### Scenario: Findings in a report
- **WHEN** a report's trace passes a THORChain swap
- **THEN** the case JSON holds a finding of kind `link` with method `thorchain-midgard`, the legs and the status, and no risk score

