## ADDED Requirements

### Requirement: Token holdings say why none are shown
When `tokens` has no holding to show, it SHALL say which case applies: no token transfer was read; token transfers were read but none leaves a positive balance in the part read, with the number of transfers and tokens read; or the chain has no tokens (Bitcoin, Litecoin, Dogecoin), in which case nothing is read. The line SHALL contain only ChainRecon's own counts, no token name or symbol from the chain.

#### Scenario: Only outgoing transfers read
- **WHEN** `tokens` runs on an address whose read token history holds 1,000 outgoing USDT0 transfers and no incoming one
- **THEN** the output says 1,000 token transfers of 1 token were read and none leaves a positive balance, and does not say that no token transfers were found

#### Scenario: No token transfers
- **WHEN** `tokens` runs on an address with no token transfer
- **THEN** the output says no token transfers were found for the address on that chain

#### Scenario: A chain without tokens
- **WHEN** `tokens --chain btc` runs
- **THEN** the output says the chain has no tokens and no history request is made
