# tron-native-history Specification

## Purpose
How ChainRecon reads an address's native TRX history on Tron past dust and transactions that move no TRX: paging by TronGrid's cursor with only TRX rows that matter counting toward `--limit`, the `--history-pages` cap, and how a cut history is reported and stored.

## Requirements

### Requirement: Native TRX history is read in pages
ChainRecon SHALL read a Tron address's native history newest first in pages of `--limit` TronGrid transactions, each page made of requests of at most 200 transactions that follow TronGrid's cursor. It SHALL read further only while the last request was full and fewer than `--limit` counting TRX rows have been read, and at most `--history-pages` pages per address.

#### Scenario: A busy TRX wallet costs one page
- **WHEN** the newest 1000 transactions of a Tron address are TRX transfers of 50 TRX each and `--limit` is 1000
- **THEN** ChainRecon makes 5 TronGrid requests and does not mark the history cut

### Requirement: Dust and contract calls do not use up the TRX history limit
A TRX row SHALL count toward `--limit` only when the address sent it or it moves at least 5 TRX. Smaller TRX transfers SHALL still be returned and stored but SHALL NOT count. Transactions that move no TRX SHALL give no row and SHALL NOT count.

#### Scenario: Real TRX outflows older than USDT calls and dust are traced
- **WHEN** a Tron address sent 30 transfers of 1,000 TRX and afterwards made 2,000 USDT contract calls and received 1,000 transfers of 0.000001 TRX from a look-alike address, and `trace --chain tron` is run on it with the defaults
- **THEN** the tree lists the 30 TRX recipients as outflows of the address and no history-cut note is shown for it

#### Scenario: Dust is kept
- **WHEN** the same address is read
- **THEN** the 0.000001 TRX transfers are among the rows returned

### Requirement: A cut native TRX history is reported
When a native Tron history stops at the page cap while its last request was full, ChainRecon SHALL report it as cut wherever a cut EVM native history is reported: the `trace` tree line, `history_cut` on the graph node and in its top-level list, graph exports, case files and the report. The note SHALL contain only numbers and dates computed by ChainRecon.

#### Scenario: Endless contract calls
- **WHEN** every TronGrid request for an address's native history is full of fresh contract calls and `trace --chain tron` runs with the defaults
- **THEN** ChainRecon stops after 25 requests and the tree shows under the address "history cut: read 5 pages (5000 transactions, 5000 of them dust or contract calls)", and its graph node carries `history_cut` with `pages` 5, `rows` 5000 and `dust` 5000

### Requirement: A TRX cut counts TronGrid transactions
The numbers of a native Tron cut SHALL be the TronGrid transactions read and those of them that did not count. When some of them moved no TRX, the note SHALL call the part that did not count "dust or contract calls".

#### Scenario: Contract calls are named
- **WHEN** a native Tron history was cut after reading 5000 transactions that all moved no TRX
- **THEN** the note reads "5000 transactions, 5000 of them dust or contract calls"

### Requirement: Stored native TRX history keeps its cut
ChainRecon SHALL store the pages, transactions read, not-counting count, contract-call count, oldest date and cut mark of each native Tron read with its rows. With `--offline` it SHALL use stored rows only and report the stored cut as the live read did; with `--fresh` it SHALL read again and replace the record.

#### Scenario: Offline report of a stored TRX cut
- **WHEN** a cut native history of a Tron address was stored and `chainrecon --offline trace <address> --chain tron` is run
- **THEN** no request is made and the tree shows the same history-cut line as the live run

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
