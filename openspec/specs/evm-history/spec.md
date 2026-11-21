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

### Requirement: Token history is read in pages
ChainRecon SHALL read an EVM address's ERC-20 history newest first in pages of `--limit` rows (at most 10,000 per page). It SHALL read an older page only while the last page was full and fewer than `--limit` counting rows have been read, and at most `--history-pages` pages per address and asset.

#### Scenario: A busy token wallet costs one request
- **WHEN** the newest page of a token history holds `--limit` rows that count
- **THEN** no further page is read and the history is not marked cut

### Requirement: One-token reads are filtered by Etherscan
A read of one token's history (`--asset` naming a token or a contract) SHALL ask Etherscan for that contract only, so transfers of other tokens are not returned.

#### Scenario: The request names the contract
- **WHEN** `trace --asset usdt` reads an Ethereum address
- **THEN** the `tokentx` request carries the real USDT contract as `contractaddress`

### Requirement: Spam does not use up the token history limit
A token row SHALL count toward `--limit` only when it carries a positive amount of a token that ChainRecon does not mark as junk, and either the address sent it (any amount) or, for a stablecoin, it moves at least 1 unit. Zero-value transfers and transfers of junk tokens SHALL still be returned and stored but SHALL NOT count, also when they name the address as the sender (poisoning `transferFrom` calls and fake-token events do).

#### Scenario: Real USDT outflows older than poisoning spam are traced
- **WHEN** an Ethereum address sent 30 transfers of 10,000 USDT and afterwards received 2,500 zero-value USDT transfers and 1,500 transfers of a fake token named "USDT", and `trace --asset usdt` is run on it with the defaults
- **THEN** the tree lists the USDT recipients as outflows of the address and no history-cut note is shown for it

#### Scenario: Zero-value transfers sent in the address's name do not count
- **WHEN** the newest page of a USDT history is full of zero-value transfers from the address to look-alike addresses (third-party `transferFrom` calls) and `trace --asset usdt` is run on it
- **THEN** ChainRecon reads older pages and lists the real USDT recipients

#### Scenario: Spam is kept for the poisoning check
- **WHEN** `poisoning` is run on the same address
- **THEN** the zero-value and fake-token transfers read are reported by the check as before

### Requirement: A cut token history is reported
When a token history stops at the page cap while its last page was full, ChainRecon SHALL report it as cut wherever a cut native history is reported: the `trace` tree line, `history_cut` on the `/api/trace` graph node and in its top-level list, graph exports, and the "History cut" list of case files. The tree line SHALL give the pages, the token transfers read, how many were dust or fake tokens, the oldest date read and the option `--history-pages`.

#### Scenario: Endless token spam
- **WHEN** every page of an address's USDT history is full of fresh zero-value transfers and `trace --asset usdt` runs with the default cap
- **THEN** the tree shows under the address "history cut: read 5 pages (5000 token transfers, 5000 of them dust or fake tokens) back to <date>", its graph node carries `history_cut` with `pages` 5, `rows` 5000 and `dust` 5000, and a case file written by `report --asset usdt` lists it as a cut history

### Requirement: Token holdings say when they come from a cut history
`tokens` (the command that shows token holdings) SHALL print a history-cut line when the token history its holdings are computed from was cut.

#### Scenario: Holdings from a cut history
- **WHEN** an address's all-token history stops at the page cap and `tokens` is run on it
- **THEN** the output contains the history-cut line next to the token holdings

### Requirement: Token cut notes carry no chain text
The token cut note, the graph `history_cut` object and the case-file entry SHALL contain only numbers and dates computed by ChainRecon, no token name or symbol from the chain.

#### Scenario: A junk symbol with a link
- **WHEN** the spam in a cut history comes from a token whose symbol contains a link
- **THEN** none of the cut note, the graph `history_cut` object and the case-file entry contains text of that symbol

### Requirement: Stored token history is reused and extended
ChainRecon SHALL keep the newest and oldest block read, the pages, the dust count, the oldest date and the cut mark of each token read with its stored rows, per address and asset (one contract, or all tokens). Within 24 hours stored rows SHALL be reused without a request; after 24 hours only blocks from the stored newest block on SHALL be requested and the stored rows kept.

#### Scenario: Extending a stale token history
- **WHEN** an address's USDT history was read 2 days ago up to block B and is traced again without `--fresh`
- **THEN** ChainRecon requests only USDT transfers from block B on, and the result also contains the rows stored from the earlier read

### Requirement: Offline and fresh token reads
With `--offline` ChainRecon SHALL use stored token rows only and report the stored cut as a live read would. With `--fresh` it SHALL read again from the newest block down and replace the stored record.

#### Scenario: Offline report of a stored token cut
- **WHEN** a cut USDT history was stored and `chainrecon --offline trace <address> --asset usdt` is run
- **THEN** no request is made and the tree shows the same history-cut line as the live run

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
