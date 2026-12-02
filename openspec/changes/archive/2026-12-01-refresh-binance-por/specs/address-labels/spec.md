## ADDED Requirements

### Requirement: Exchange reserve labels follow the published lists
When the shipped label file is refreshed from an exchange's published reserve-wallet list with `tools/refresh_por.py`, every listed wallet on a chain ChainRecon reads SHALL be stored with the exchange's reserve-wallet name, type `exchange`, the exchange's entity, source kind `self-published`, and a source naming the list and the date it was read. Wallets on networks ChainRecon does not read SHALL NOT be added.

#### Scenario: Newly listed wallet
- **WHEN** Binance's feed lists a TON wallet that the shipped label file does not have, and the file is refreshed
- **THEN** the wallet looks up as "Binance reserve wallet" on `ton`, with the feed, its listing date and the fetch date as its source

#### Scenario: Network not read
- **WHEN** the feed lists an address only on a network ChainRecon does not read, such as `AVAXC`
- **THEN** the refresh does not add it

### Requirement: Delisted reserve wallets keep their label
A wallet labelled from an exchange's reserve-wallet list that is missing from the latest list SHALL keep its label, and its source SHALL say it was not in the latest list and is possibly retired.

#### Scenario: Wallet no longer listed
- **WHEN** a wallet labelled from Binance's feed is missing from the latest feed, and the file is refreshed
- **THEN** it keeps the label "Binance reserve wallet", and its source adds that it was not in the latest list, so possibly retired
