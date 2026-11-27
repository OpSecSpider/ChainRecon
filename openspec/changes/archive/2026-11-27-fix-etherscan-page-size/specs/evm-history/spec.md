## ADDED Requirements

### Requirement: The start of a history is read in pages
When the first transfers of an EVM address are asked for (oldest first), ChainRecon SHALL read each list from its start in pages of at most 1,000 rows, each from the highest block of the last page, until `--limit` entries, a page that is not full, or `--history-pages` pages. A full page's highest block SHALL be read again whole from the next page. A read that stops on a full page before `--limit` entries SHALL be marked cut.

#### Scenario: The first 2,500 transfers
- **WHEN** an address has 2,600 normal transactions, three to a block, and its first 2,500 are asked for
- **THEN** ChainRecon reads three `txlist` pages oldest first and returns exactly the first 2,500, none twice

#### Scenario: A full page in one block
- **WHEN** the first 1,000 entries of a list are all in one block and more follow
- **THEN** ChainRecon returns those 1,000 and marks the read cut

#### Scenario: A small limit costs one request
- **WHEN** `funder` asks for the first 200 transfers
- **THEN** ChainRecon makes one `txlist` and one `txlistinternal` request

### Requirement: A nearly full page is not the end of a list
ChainRecon SHALL treat an Etherscan page that holds at least 90 % of the rows it asked for as full, and SHALL read the next page of that list, newest first or oldest first, within `--history-pages`. Only a page with fewer rows SHALL end a list as complete.

#### Scenario: Etherscan leaves rows out of a page
- **WHEN** a `txlist` page asked for 1,000 rows returns 998 and older transactions exist below it
- **THEN** ChainRecon reads the next page and the history holds the older transactions

#### Scenario: A history that ends just below a page
- **WHEN** an address has 950 normal transactions
- **THEN** ChainRecon makes two `txlist` requests and marks that list complete

#### Scenario: An ordinary address still costs one request
- **WHEN** an address has 300 normal transactions
- **THEN** ChainRecon makes one `txlist` request for it

## MODIFIED Requirements

### Requirement: History is read in pages
ChainRecon SHALL read an EVM address's normal and internal transactions, each list separately, newest first in pages of `--limit` rows (at most 1,000 per page, the most Etherscan returns in one call). It SHALL read an older page only while the last page was full and fewer than `--limit` counting rows have been read. A page that brings no row not already read SHALL end that list.

#### Scenario: An ordinary address costs one request per list
- **WHEN** an address has 300 normal and 20 internal transactions
- **THEN** ChainRecon makes one `txlist` and one `txlistinternal` request for it

#### Scenario: A busy address stops at its limit
- **WHEN** the newest page of an exchange wallet holds 1000 rows that count
- **THEN** no further page of that list is read and the history is not marked cut

#### Scenario: A limit above one page
- **WHEN** an address has 2,500 normal transactions that count and is read with `--limit 2500` and the default page cap
- **THEN** ChainRecon reads three `txlist` pages, the history holds 2,500 rows and it is not marked cut

#### Scenario: A limit above the page cap
- **WHEN** the same address, one transaction per block, is read with `--limit 2500` and `--history-pages 2`
- **THEN** ChainRecon reads two pages, the history holds 1,999 rows (the boundary block is read twice and kept once) and it is marked cut

### Requirement: Token history is read in pages
ChainRecon SHALL read an EVM address's ERC-20 history newest first in pages of `--limit` rows (at most 1,000 per page, the most Etherscan returns in one call). It SHALL read an older page only while the last page was full and fewer than `--limit` counting rows have been read, and at most `--history-pages` pages per address and asset.

#### Scenario: A busy token wallet costs one request
- **WHEN** the newest page of a token history holds `--limit` rows that count
- **THEN** no further page is read and the history is not marked cut

#### Scenario: A token limit above one page
- **WHEN** a token history has 1,800 transfers that count and is read with `--limit 1800`
- **THEN** ChainRecon reads two `tokentx` pages and the history is not marked cut
