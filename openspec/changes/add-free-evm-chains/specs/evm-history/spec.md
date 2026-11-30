## MODIFIED Requirements

### Requirement: Dust does not use up the history limit
When ChainRecon reads an EVM address's native-coin history (normal and internal transactions), `--limit` SHALL count only rows sent by the address itself and rows carrying at least the chain's dust level (0.002 ETH on Ethereum, Arbitrum, Optimism, Base, Linea and Unichain; 0.005 BNB on BSC; 5 MATIC on Polygon; 10 MNT on Mantle; 100 S on Sonic; 50 CELO on Celo). Incoming dust, failed transactions and zero-value calls SHALL still be returned and stored, but SHALL NOT count toward `--limit`.

#### Scenario: Payouts older than a burst of dust are traced
- **WHEN** an Ethereum address sent 40 transfers of 10,000 ETH and afterwards received 982 incoming transfers of 0.0001 ETH, and `trace` is run on it with the default `--limit 1000` and `--history-pages 5`
- **THEN** the tree lists payout recipients as outflows of the address, and no history-cut note is shown for it

#### Scenario: Dust is kept for the checks that use it
- **WHEN** the same address is checked with `timeline`
- **THEN** the 982 incoming dust transfers are reported as dust ignored

#### Scenario: The address's own small sends count
- **WHEN** the address sent 0.0001 ETH to another address
- **THEN** that row counts toward `--limit` and `trace` can follow it like any other outflow

#### Scenario: Dust level on a newly added chain
- **WHEN** a Sonic address received 300 incoming transfers of 1 S and earlier sent 5 transfers of 50,000 S, and `trace` is run with `--limit 100`
- **THEN** the 300 transfers of 1 S do not count toward the limit and the 5 outgoing transfers are traced

## ADDED Requirements

### Requirement: Celo's native coin is not counted twice
On Celo, token history rows of the CELO token contract (0x471EcE3750Da237f93B8E339c536989b8978a438) SHALL NOT be added to token holdings or flows, because the same transfers are read as native CELO history.

#### Scenario: CELO sent once
- **WHEN** a Celo address sends 100 CELO in one transaction, which Etherscan lists both as a native transaction and as a token transfer of the CELO contract
- **THEN** the address's flows show 100 CELO sent once and its token holdings do not list the CELO contract
