## MODIFIED Requirements

### Requirement: Updating imported lists
`chainrecon update-labels` SHALL download each public list, and SHALL print per list the number of addresses or the error. A list that fails to download or comes back empty SHALL leave its previous copy in place. A list that downloads SHALL replace its previous copy, so an address removed from it loses that label. When two lists name the same address, the sanctions list SHALL win over the phishing list. Each imported label SHALL record its list and the download date. Stablecoin-blacklist facts that a list carries SHALL be stored with that list and replaced together with it, and the list's line SHALL state how many it kept per issuer; they SHALL NOT be counted as labels.

#### Scenario: One list unreachable
- **WHEN** the OFAC list cannot be downloaded and ScamSniffer can
- **THEN** ScamSniffer's labels are refreshed, the previous OFAC labels remain, and the OFAC line shows the error

#### Scenario: False positive removed upstream
- **WHEN** an address is no longer in the latest ScamSniffer list
- **THEN** after `update-labels` it no longer carries the phishing label

#### Scenario: Freeze facts reported apart from labels
- **WHEN** the wallet-attribution download contains 9,000 Tether and 500 Circle blacklist rows on traced chains
- **THEN** its line prints the number of labelled addresses, then "kept 9000 Tether and 500 Circle blacklist entries as facts (not labels)", and the label count does not include them

#### Scenario: Unfrozen address dropped on refresh
- **WHEN** an address listed as blacklisted by Circle is absent from the next wallet-attribution download
- **THEN** after `update-labels` no stored freeze fact for it remains
