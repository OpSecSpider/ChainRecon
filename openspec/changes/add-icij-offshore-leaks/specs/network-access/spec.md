## ADDED Requirements

### Requirement: ICIJ only with its flag
offshoreleaks-data.icij.org SHALL be contacted only by `update-labels --icij` without `--drop`, and only with a GET for the public Offshore Leaks archive; no address, entity name, key or user data SHALL be sent to it.

#### Scenario: ICIJ only with its flag
- **WHEN** the user runs `chainrecon update-labels` without `--icij`, or any other command
- **THEN** offshoreleaks-data.icij.org is not contacted

#### Scenario: Entity lookup stays local
- **WHEN** the user runs `chainrecon labels entity garantex` with ICIJ matches stored
- **THEN** no request is made to any ICIJ host
