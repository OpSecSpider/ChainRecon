## MODIFIED Requirements

### Requirement: A native coin that is also a token is read once as native
On a chain whose native coin is also a token contract (Celo's CELO 0x471EcE3750Da237f93B8E339c536989b8978a438, Stable's USDT0 0x779Ded0c9e1022225f8E0630b35a9b54bE713736, Polygon's POL 0x0000000000000000000000000000000000001010), native history SHALL include that contract's token transfers, each kept only when no normal or internal row has the same hash, sender, receiver and amount at the token's precision, and shown as the native coin. The all-token history SHALL leave the contract out.

#### Scenario: CELO sent through the token interface
- **WHEN** a Celo address calls a contract with transaction value 0 that moves 80 CELO from it through the CELO token contract
- **THEN** its native history shows 80 CELO sent in that transaction

#### Scenario: CELO seen in both lists
- **WHEN** a Celo address sends 120 CELO in a transaction that Etherscan lists both as a native transaction and as a CELO token transfer
- **THEN** its native history shows 120 CELO sent once and its token holdings do not list the CELO contract

#### Scenario: USDT0 on Stable seen in both lists
- **WHEN** a Stable address sends 25 USDT0 natively, which Etherscan lists as a native transaction of 25 and as a USDT0 token transfer of 25 (6 decimals)
- **THEN** its native history shows 25 USDT0 sent once and its token holdings do not list USDT0

#### Scenario: POL sent through the system contract
- **WHEN** a Polygon address A calls `transfer(B, 79)` on 0x…1010 with 79 POL as transaction value, which Etherscan lists as A → 0x…1010 for A, as an internal 0x…1010 → B for B, and as a POL token transfer A → B
- **THEN** the native history of A and of B each shows 79 POL from A to B once, no row to or from 0x…1010, and their token holdings do not list 0x…1010

## ADDED Requirements

### Requirement: A move through the coin contract shows its real counterpart
When the coin's token contract carries a move, normal or internal rows of the same hash and amount that go from the token row's sender to the contract or from the contract to its receiver SHALL be replaced by the token row.

#### Scenario: A contract sends POL through the system contract
- **WHEN** contract C sends 3 POL to B by calling `transfer(B, 3)` on 0x…1010 inside another call, which Etherscan lists as internal C → 0x…1010 and 0x…1010 → B and as a POL token transfer C → B
- **THEN** the native history of C shows one row, 3 POL from C to B

#### Scenario: A half of another amount
- **WHEN** a Polygon transaction holds an internal 0x…1010 → D of 1 POL and a POL token transfer A → D of 2 POL
- **THEN** both rows are kept

### Requirement: A coin contract that only mirrors native moves is left out of tokens
On Abstract, whose ETH L2BaseToken 0x000000000000000000000000000000000000800a emits a token event for every ETH move that the native lists already hold, the all-token history (read or stored) SHALL leave the contract out, and native history SHALL be read from the normal and internal lists only.

#### Scenario: ETH on Abstract
- **WHEN** `tokens` runs on an Abstract address whose token history holds 438 L2BaseToken rows
- **THEN** no ETH token is listed next to the native balance, and its native history read makes no request for the L2BaseToken list

#### Scenario: The contract asked for by name
- **WHEN** the token history of an Abstract address is read for the token 0x…800a
- **THEN** its rows are returned
