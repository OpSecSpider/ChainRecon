# evm-history Specification

## Purpose
How much of an EVM address's native-coin history ChainRecon reads, so that dust sprayed onto an address after a theft cannot hide its earlier outgoing transfers, and how a history that was cut short is reported and cached.

## Requirements

### Requirement: Dust does not use up the history limit
When ChainRecon reads an EVM address's native-coin history (normal and internal transactions), `--limit` SHALL count only rows sent by the address itself and rows carrying at least the chain's dust level (0.002 ETH on Ethereum, Arbitrum, Optimism and Base; 0.005 BNB on BSC; 5 MATIC on Polygon). Incoming dust, failed transactions and zero-value calls SHALL still be returned and stored, but SHALL NOT count toward `--limit`.

#### Scenario: Payouts older than a burst of dust are traced
- **WHEN** an Ethereum address sent 40 transfers of 10,000 ETH and afterwards received 982 incoming transfers of 0.0001 ETH, and `trace` is run on it with the default `--limit 1000` and `--history-pages 5`
- **THEN** the tree lists payout recipients as outflows of the address, and no history-cut note is shown for it

#### Scenario: Dust is kept for the checks that use it
- **WHEN** the same address is checked with `timeline`
- **THEN** the 982 incoming dust transfers are reported as dust ignored

#### Scenario: The address's own small sends count
- **WHEN** the address sent 0.0001 ETH to another address
- **THEN** that row counts toward `--limit` and `trace` can follow it like any other outflow

### Requirement: History is read in pages
ChainRecon SHALL read an EVM address's normal and internal transactions, each list separately, newest first in pages of `--limit` rows (at most 10,000 per page). It SHALL read an older page only while the last page was full and fewer than `--limit` counting rows have been read. A page that brings no row not already read SHALL end that list.

#### Scenario: An ordinary address costs one request per list
- **WHEN** an address has 300 normal and 20 internal transactions
- **THEN** ChainRecon makes one `txlist` and one `txlistinternal` request for it

#### Scenario: A busy address stops at its limit
- **WHEN** the newest page of an exchange wallet holds 1000 rows that count
- **THEN** no further page of that list is read and the history is not marked cut

### Requirement: Page cap
ChainRecon SHALL read at most `--history-pages` pages per list and address: default 5, minimum 1, maximum 20. The CLI SHALL refuse a value outside 1–20 with an error naming the bounds. `/api/trace` and `/api/report` SHALL take a `pages` parameter with the same default and bounds and SHALL answer HTTP 400 with a JSON `error` for a value outside them.

#### Scenario: Page cap out of bounds
- **WHEN** a command is run with `--history-pages 0` or `--history-pages 21`, or `/api/trace` is called with `pages=50`
- **THEN** the command exits with an error naming the bounds 1–20, and the route answers 400 with a JSON `error`

#### Scenario: A higher cap reads further
- **WHEN** an address has 7 full pages of incoming dust before its payouts and is traced with `--history-pages 10`
- **THEN** the payouts are read and the history is not marked cut

### Requirement: A cut history is reported in the trace
When reading stops at the page cap while the last page of a list was full, the address's history SHALL be marked cut. The `trace` tree SHALL show under that address the pages read, the transactions read, how many were dust, the date of the oldest transaction read, that older transfers were not read, and the option `--history-pages`. The note SHALL contain only numbers and dates computed by ChainRecon, no text from the chain.

#### Scenario: Dust beyond the cap
- **WHEN** an address's newest 5 pages of 1000 rows are all incoming dust and `trace` runs with the default cap
- **THEN** the tree shows under the address "history cut: read 5 pages (5000 transactions, 5000 of them dust) back to <date>", that older transfers were not read, and to raise `--history-pages`

### Requirement: A cut history is reported in the web UI and case files
The `/api/trace` JSON SHALL carry a `history_cut` object (`pages`, `rows`, `dust`, `oldest_ts`) on the node of each cut address and a top-level `history_cut` list naming them. Case files written by `report`, `investigate` and `/api/report` SHALL list the cut addresses with the same facts. A trace containing a cut history SHALL NOT be presented as complete.

#### Scenario: The cut reaches the web graph and case files
- **WHEN** the address of the previous scenario is traced through `/api/trace` and written to a case file with `report`
- **THEN** its graph node has `history_cut` with `pages` 5, `rows` 5000 and `dust` 5000, the top-level `history_cut` list names it, and the case file lists it as a cut history

### Requirement: Stored history is reused and extended
ChainRecon SHALL keep, per address and asset in `transfers.sqlite`, the newest and oldest block read, the pages read and whether the history was cut. Within 24 hours the stored rows SHALL be reused without a request. After 24 hours ChainRecon SHALL request only blocks from the stored newest block on, keeping the stored older rows and their cut mark. A history SHALL be recorded as complete only when every list ended on a page that was not full.

#### Scenario: Extending a stale history
- **WHEN** an address was read 2 days ago up to block B and is traced again without `--fresh`
- **THEN** ChainRecon requests only rows from block B on, and the result also contains the rows stored from the earlier read

### Requirement: Offline and fresh reads of paged history
With `--offline` ChainRecon SHALL use stored rows only and report the stored cut mark exactly as a live read would. With `--fresh` it SHALL read again from the newest block down to the cap, bypassing the HTTP cache, and replace the stored record.

#### Scenario: Offline report of a stored cut
- **WHEN** a cut history was stored and `chainrecon --offline trace <address>` is run
- **THEN** no request is made and the tree shows the same history-cut line as the live run

#### Scenario: Fresh read with a higher cap
- **WHEN** a history stored as cut at 5 pages is traced with `--fresh --history-pages 10`
- **THEN** up to 10 pages per list are read from the newest block down and the stored record reflects the new read
