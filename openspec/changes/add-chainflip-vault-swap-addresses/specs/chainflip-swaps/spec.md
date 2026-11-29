## MODIFIED Requirements

### Requirement: Chainflip transactions recognised from chain data
ChainRecon SHALL treat as a Chainflip deposit a transfer to a Chainflip Vault in the shipped list (eth, arbitrum, bsc, tron), a transfer into an address whose history read in the same run passes that asset on to a Vault (channel deposit), and a btc transaction whose output 1 is an `OP_RETURN` with Chainflip's version byte and no THORChain-style memo. The shipped list's Bitcoin entries SHALL include each epoch's vault and its vault-swap address (the address Bitcoin vault swaps are paid into). A transfer from a Vault, a Bitcoin vault or a Bitcoin vault-swap address SHALL be a Chainflip payout. No extra history SHALL be fetched to find channel deposits.

#### Scenario: Vault swap on Ethereum
- **GIVEN** an address's history has a transfer to `0xf5e10380213880111522dd0efd3dbb45b9f62bcc`
- **WHEN** the user runs `chainrecon trace 0x… --chain eth`
- **THEN** that transfer is treated as a Chainflip deposit and its hash is looked up

#### Scenario: Channel deposit seen through the next hop
- **GIVEN** a traced address sent 5,000 USDT to address X and X's history read by the trace passes 5,000 USDT to the Ethereum Vault afterwards
- **WHEN** the trace is shown
- **THEN** the transfer to X is treated as a Chainflip channel deposit and its hash is looked up

#### Scenario: Pass-on elsewhere
- **WHEN** X passes the funds to an address that is not a Chainflip Vault
- **THEN** the transfer to X is not treated as a Chainflip deposit

#### Scenario: THORChain memo is not Chainflip
- **WHEN** a btc transaction's `OP_RETURN` is a THORChain-style memo
- **THEN** Chainflip is not asked about it

#### Scenario: Payout from a vault-swap address
- **GIVEN** a traced Bitcoin address received funds in a transaction whose only input is a Chainflip vault-swap address in the shipped list
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc --direction in`
- **THEN** the line says it is a Chainflip payout whose source swap cannot be looked up by payout hash, the vault-swap address is not followed, and nothing is sent to Chainflip
