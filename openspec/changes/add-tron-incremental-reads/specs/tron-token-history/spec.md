# Spec Delta

## ADDED Requirements

### Requirement: A stale TRC-20 history is extended by time
ChainRecon SHALL record the time of the newest TronGrid item each TRC-20 read covered, per address and asset. When a stored TRC-20 record is older than the store's freshness limit and has that time, ChainRecon SHALL read only items from the next second on (still filtered by contract for one token), until a request comes back short or the page cap is reached, and SHALL return them together with the stored rows. A record without that time SHALL be read again from the newest item.

#### Scenario: Extending a stale USDT history on Tron
- **WHEN** a Tron address's USDT history was read 2 days ago up to an item at time T and is traced again with `--asset usdt` and without `--fresh`
- **THEN** ChainRecon requests only USDT transfers from T + 1 second on, and the result also contains the rows stored from the earlier read

### Requirement: An extended TRC-20 record stays true
When the increment reached the stored part, the stored record's pages and cut mark SHALL still hold. When the increment stopped at the page cap, the record SHALL describe the increment and SHALL be cut.

#### Scenario: A stored TRC-20 cut survives an extension
- **WHEN** a USDT history stored as cut at 5 pages is extended by a short increment
- **THEN** it is still reported as cut with 5 pages
