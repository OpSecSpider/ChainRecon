## ADDED Requirements

### Requirement: A token named after its chain's coin is a counterfeit
On every chain ChainRecon reads, a token whose symbol (look-alike letters folded) equals the ticker of that chain's own coin SHALL be marked a counterfeit and hidden from `tokens` holdings, unless it comes from a contract that is the coin's own token on that chain.

#### Scenario: A fake BNB on BSC
- **WHEN** `tokens` runs on a BSC address that received a token with symbol "BNB" from an unknown contract
- **THEN** the token is hidden as a counterfeit BNB and kept out of the total

#### Scenario: A fake ETH on an Ethereum L2
- **WHEN** `tokens` runs on a Base address that received a token with symbol "ETH"
- **THEN** the token is hidden as a counterfeit ETH

#### Scenario: The coin's own token contract
- **WHEN** `tokens` runs on a Celo address holding CELO from the CELO token contract
- **THEN** CELO is shown as a holding, not as a counterfeit

#### Scenario: Every chain has its coin
- **WHEN** a chain is added to ChainRecon's EVM chains
- **THEN** the selftest fails until the chain's coin ticker is listed
