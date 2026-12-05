# counterparty-exposure Specification

## Purpose
Show who an address deals with: its direct counterparties grouped by category (sanctioned, scam, mixer, exchange, bridge, mining, service, unlabelled, none) and direction, read from the rows the profile already reads, with stored cluster attribution on Bitcoin-family chains. Indirect exposure is not covered.

## Requirements

### Requirement: Direct exposure route
`GET /api/exposure?address&chain` SHALL group the address's native transfers (the rows `/api/profile` reads) by counterparty category and direction, giving per group the value, USD when priced, transfer count, counterparty count and at most 10 top counterparties with label and entity. It SHALL check the address before any upstream request, answer offline from the store, and say when the history read was cut.

#### Scenario: Bridge and unknown counterparties
- **GIVEN** the owner's store with rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on xrp
- **WHEN** `/api/exposure` is called offline for it
- **THEN** received is bridge 103.41 XRP and unknown 100.00 XRP, and sent is bridge 107.42 XRP and unknown 52.16 XRP

#### Scenario: Invalid address
- **WHEN** the address is not valid on the chain
- **THEN** the route answers 400 and makes no request

### Requirement: Exposure categories
Each counterparty SHALL fall in one category, in this order: sanctioned (any sanctions listing or sanctions, DPRK or terrorism risk category), scam (scam type, or a scam, hack, ransomware or darknet risk category), mixer, exchange, bridge (bridges, DEXes, IBC transfers), mining (block rewards), service (any other label), unknown (no label), none (rows with no counterparty such as DEX trades, fees, staking). Fake tokens, lookalikes, self-transfers and CoinJoin rows SHALL be left out.

#### Scenario: Sanctioned exchange
- **WHEN** a counterparty is labelled as an exchange and is on a sanctions list
- **THEN** it is counted under sanctioned

### Requirement: Cluster attribution for exposure
On Bitcoin-family chains an unlabelled counterparty in a stored cluster with a labelled member SHALL take that member's category, marked as attributed via cluster and naming the member. Only stored clusters SHALL be used.

#### Scenario: Unlabelled member of an exchange cluster
- **GIVEN** a stored BTC cluster in which one member is labelled as an exchange
- **WHEN** another member of it is a counterparty
- **THEN** it is counted under exchange with `via: "cluster"`
