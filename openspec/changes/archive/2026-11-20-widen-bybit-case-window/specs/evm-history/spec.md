## ADDED Requirements

### Requirement: A stored EVM history is found whatever the address's case

ChainRecon SHALL file and look up an EVM address's stored history and its fetch record under the lowercase address, so that a checksummed (mixed-case) address given to `trace`, the web UI or a case is served from the store when it is current, read from the store under `--offline`, and extended from its newest block when it is stale, keeping its stored rows.

#### Scenario: Checksummed address read twice
- **WHEN** a checksummed EVM address is traced twice within a day
- **THEN** the second trace is served from the store with every stored row and makes no request

#### Scenario: Checksummed address offline
- **WHEN** a checksummed EVM address whose history is stored is traced with `--offline`
- **THEN** the trace shows the stored transfers, the same as the run that stored them

#### Scenario: Checksummed address extended
- **WHEN** the stored record of a checksummed EVM address is stale
- **THEN** only blocks from its newest block on are read, and the stored rows stay in the history
