## ADDED Requirements

### Requirement: An explorer that has not finished indexing does not give a complete history
When an explorer answers a list request with rows but says some of them are not yet processed (Blockscout's `status: "2"` for internal transactions), ChainRecon SHALL keep the rows, SHALL mark that list cut with a note that the explorer has not finished indexing, SHALL NOT cache that answer in `cache.sqlite`, and SHALL NOT store the history as complete. Pages SHALL still ask for at most 1,000 rows whichever source serves the chain.

#### Scenario: Recent internal transactions on Optimism
- **WHEN** explorer.optimism.io answers `txlistinternal` with status 2 and 40 rows for an address
- **THEN** the 40 rows are used, the trace shows the history-cut note with the indexing reason, and a later read asks the explorer again

#### Scenario: Same page size on Blockscout
- **WHEN** an Optimism address is read from explorer.optimism.io with `--limit 5000`
- **THEN** every `txlist` request asks for at most 1,000 rows
