## ADDED Requirements

### Requirement: Bitcoin vault-swap addresses count as Chainflip vaults
The shipped list's Bitcoin entries SHALL include, besides each epoch's vault, that epoch's vault-swap addresses (the addresses Bitcoin vault swaps are paid into, each naming its vault). A transfer from a vault-swap address SHALL be a Chainflip payout, the address SHALL NOT be followed, and `labels why` SHALL say it is a vault-swap address and name its vault.

#### Scenario: Payout from a vault-swap address
- **GIVEN** a traced Bitcoin address received funds in a transaction whose only input is a Chainflip vault-swap address in the shipped list
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc --direction in`
- **THEN** the line says it is a Chainflip payout whose source swap cannot be looked up by payout hash, the vault-swap address is not followed, and nothing is sent to Chainflip
