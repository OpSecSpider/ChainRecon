## ADDED Requirements

### Requirement: UCI only with the BitcoinHeist flag
archive.ics.uci.edu SHALL be contacted only by `update-labels --bitcoinheist` without `--drop`, and only with a GET for the public BitcoinHeist zip; no address, key or user data SHALL be sent to it.

#### Scenario: Other commands
- **WHEN** the user runs `chainrecon update-labels` without `--bitcoinheist`, or any other command
- **THEN** archive.ics.uci.edu is not contacted

#### Scenario: Coinbase rows need no new host
- **WHEN** the user runs `chainrecon profile ADDRESS --chain btc` on an address paid block rewards
- **THEN** history comes from mempool.space only and pools are read from the local labels database
