## MODIFIED Requirements

### Requirement: Only the shown label and official lists give categories
Categories SHALL come from official sanctions rows, the FBI Lazarus list, the law-enforcement citations of the hack catalogue (`hacks-le`), the shown label, and the curated entity of the shown label. Other rows SHALL give no category, and `labels why` SHALL say so for each of them. Heuristic rows SHALL never give a category. A non-hidden `hacks-le` row SHALL give `hack` whatever label is shown, with a basis naming the law-enforcement source, the incident and the role.

#### Scenario: Community tag on an exchange wallet
- **WHEN** an address's shown label is a curated exchange and a community dataset row calls it phishing
- **THEN** the risk score is 20, there is no `scam` category, and `labels why` marks the community row "not the shown label — no risk"

#### Scenario: Law-enforcement citation under another label
- **WHEN** an address is in the FBI block of `bybit-2025` and `known.json` labels it `exchange`
- **THEN** the type stays `exchange` and its categories include `hack` and `dprk` from `hacks-le`

### Requirement: DPRK attribution
`dprk` SHALL be given by OFAC programmes starting `DPRK`, by `os-us_fbi_lazarus_crypto` rows, by any OpenSanctions row whose holder is also a holder in `os-us_fbi_lazarus_crypto`, and by a non-hidden `hacks-le` row whose incident's attribution names DPRK and cites one of the record's law-enforcement or court sources.

#### Scenario: Japan's Lazarus wallet
- **WHEN** an address is in `os-jp_mof_sanctions` with the same holder id as the FBI list's Lazarus Group
- **THEN** its categories are `sanctions` and `dprk`

#### Scenario: Payment to a Bybit PSA address
- **WHEN** an address sent 0.0001 ETH to an address in the FBI block of `bybit-2025`, the 40th recipient by value
- **THEN** the assessment lists the signal "sent to DPRK-attributed" with that counterparty and a basis naming FBI PSA I-022625-PSA

#### Scenario: Non-DPRK attribution
- **WHEN** a record attributed to someone other than DPRK has a law-enforcement address block
- **THEN** its addresses get `hack` and no `dprk`
