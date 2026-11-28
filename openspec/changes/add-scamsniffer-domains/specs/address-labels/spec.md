## ADDED Requirements

### Requirement: Frozen upstream lists are described as frozen
The imported ScamSniffer address dataset SHALL be described in its label source and in `update-labels` as not updated upstream since February 2024. Its labels and risk weight SHALL stay as they are.

#### Scenario: Why an address is labelled
- **WHEN** `labels why` runs on an address from ScamSniffer's `address.json`
- **THEN** the source line says the list has not been updated upstream since February 2024, and the label and risk score are the same as before
