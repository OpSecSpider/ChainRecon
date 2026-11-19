## ADDED Requirements

### Requirement: Freeze facts travel with their list
Stablecoin-blacklist facts that an imported list carries SHALL be stored with that list and replaced together with it by `chainrecon update-labels`. The list's line SHALL state how many it kept per issuer, and they SHALL NOT be counted as labels.

#### Scenario: Freeze facts reported apart from labels
- **WHEN** the wallet-attribution download contains 9,000 Tether and 500 Circle blacklist rows on traced chains
- **THEN** its line prints the number of labelled addresses, then "kept 9000 Tether and 500 Circle blacklist entries as facts (not labels)", and the label count does not include them

#### Scenario: Unfrozen address dropped on refresh
- **WHEN** an address listed as blacklisted by Circle is absent from the next wallet-attribution download
- **THEN** after `update-labels` no stored freeze fact for it remains
