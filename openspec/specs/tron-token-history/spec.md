# tron-token-history Specification

## Purpose
How ChainRecon reads an address's TRC-20 history on Tron past address-poisoning spam: one-token reads filtered by TronGrid, paging by TronGrid's cursor with spam not counting toward `--limit`, the `--history-pages` cap, and how a cut history is reported and stored.

## Requirements

### Requirement: TRC-20 history is read in pages
ChainRecon SHALL read a Tron address's TRC-20 history newest first in pages of `--limit` rows, each page made of TronGrid requests of at most 200 rows that follow TronGrid's cursor. It SHALL read further only while the last request was full and fewer than `--limit` counting rows have been read, and at most `--history-pages` pages per address and asset.

#### Scenario: A busy Tron token wallet costs one page
- **WHEN** the newest 1000 TRC-20 rows of an address all count and `--limit` is 1000
- **THEN** ChainRecon makes 5 TronGrid requests and does not mark the history cut

### Requirement: One-token TRC-20 reads are filtered by TronGrid
A read of one token's history on Tron SHALL ask TronGrid for that contract only, naming the contract in its base58 spelling.

#### Scenario: The request names the contract
- **WHEN** `trace --chain tron --asset usdt` reads an address
- **THEN** every TRC-20 request carries `contract_address` TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t

### Requirement: Spam does not use up the TRC-20 history limit
A TRC-20 row SHALL count toward `--limit` only when it carries a positive amount of a token that ChainRecon does not mark as junk, and either the address sent it or, for a stablecoin, it moves at least 1 unit. Zero-value rows, stablecoin dust and junk tokens SHALL still be returned and stored but SHALL NOT count, also when they name the address as the sender.

#### Scenario: Real USDT outflows older than poisoning spam are traced
- **WHEN** a Tron address sent 30 transfers of 10,000 USDT and afterwards received 2,000 zero-value or 0.01 USDT transfers from look-alike addresses and 1,000 transfers of a fake token named "USDT", and `trace --chain tron --asset usdt` is run on it with the defaults
- **THEN** the tree lists the USDT recipients as outflows of the address and no history-cut note is shown for it

#### Scenario: Spam is kept for the poisoning check
- **WHEN** an all-token read of the same address is made
- **THEN** the zero-value, dust and fake-token transfers are among the rows returned

### Requirement: A cut TRC-20 history is reported
When a TRC-20 history stops at the page cap while its last request was full, ChainRecon SHALL report it as cut wherever a cut ERC-20 history is reported: the `trace` tree line, `history_cut` on the graph node and in its top-level list, graph exports, case files and the `tokens` output. The note SHALL contain only numbers and dates computed by ChainRecon, no token name or symbol from the chain.

#### Scenario: Endless TRC-20 spam
- **WHEN** every TronGrid request for an address's USDT history is full of fresh zero-value transfers and `trace --chain tron --asset usdt` runs with the defaults
- **THEN** ChainRecon stops after 25 requests and the tree shows under the address "history cut: read 5 pages (5000 token transfers, 5000 of them dust or fake tokens)", and its graph node carries `history_cut` with `pages` 5, `rows` 5000 and `dust` 5000

### Requirement: Stored TRC-20 history keeps its cut
ChainRecon SHALL store the pages, rows, dust count, oldest date and cut mark of each TRC-20 read with its rows, per address and asset. With `--offline` it SHALL use stored rows only and report the stored cut as the live read did; with `--fresh` it SHALL read again and replace the record.

#### Scenario: Offline report of a stored TRC-20 cut
- **WHEN** a cut USDT history of a Tron address was stored and `chainrecon --offline trace <address> --chain tron --asset usdt` is run
- **THEN** no request is made and the tree shows the same history-cut line as the live run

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
