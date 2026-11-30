## ADDED Requirements

### Requirement: XRP addresses from existing lists
Lists ChainRecon already imports SHALL keep their XRP addresses as `xrp` labels once XRP is traced: the 0xB10C OFAC `XRP` ticker, GraphSense TagPacks with currency `XRP`, OpenSanctions wallets with currency XRP, and XRP entries of the Binance and HTX proof-of-reserves lists in the shipped label file. Each address SHALL pass the classic-address checksum; X-addresses SHALL be stored as their classic address. Destination tags in a list SHALL NOT be stored as part of the key.

#### Scenario: Sanctioned XRP address
- **WHEN** `update-labels` runs and the OFAC XRP list holds `rnXyVQzgxZe7TR1EPzTkGj2jxH4LMJYh66`
- **THEN** that address is `sanctioned` on `xrp`, and the summary no longer counts the XRP ticker as skipped

#### Scenario: Exchange reserve wallet
- **WHEN** the shipped label file is refreshed with `tools/refresh_por.py` and Binance's feed lists an address on network `XRP`
- **THEN** it is stored as "Binance reserve wallet" on `xrp` with the feed as its source

#### Scenario: Invalid address under XRP
- **WHEN** a list holds a string under XRP that fails the checksum
- **THEN** it is skipped and counted, never stored
