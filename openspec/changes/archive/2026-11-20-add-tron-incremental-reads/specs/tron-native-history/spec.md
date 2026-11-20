# Spec Delta

## ADDED Requirements

### Requirement: A stale native TRX history is extended by time
ChainRecon SHALL record the time of the newest TronGrid transaction each native Tron read covered. When a stored native record is older than the store's freshness limit and has that time, ChainRecon SHALL read only transactions from the next second on, until a request comes back short or the page cap is reached, and SHALL return them together with the stored rows. A record without that time SHALL be read again from the newest transaction.

#### Scenario: Extending a stale TRX history
- **WHEN** a Tron address's native history was read 2 days ago up to a transaction at time T and is traced again without `--fresh`
- **THEN** ChainRecon requests only transactions from T + 1 second on, and the result also contains the rows stored from the earlier read

### Requirement: An extended TRX record stays true
When the increment reached the stored part, the stored record's pages, oldest date and cut mark SHALL still hold, and its transaction, not-counting and contract-call counts SHALL grow by the increment's. When the increment stopped at the page cap, the record SHALL describe the increment and SHALL be cut.

#### Scenario: A stored cut survives an extension
- **WHEN** a native history stored as cut at 5 pages is extended by 40 new transactions
- **THEN** it is still reported as cut back to the same date, and its transaction count is 40 higher

#### Scenario: A cut increment leaves a gap
- **WHEN** every request of the increment is full of new transactions up to the page cap
- **THEN** the record shows the increment's pages and transactions and is reported as cut
