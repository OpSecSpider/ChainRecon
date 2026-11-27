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
- **WHEN** the same address is read with `--limit 2500` and `--history-pages 2`
- **THEN** ChainRecon reads two pages, the history holds 2,000 rows and it is marked cut

### Requirement: Token history is read in pages
ChainRecon SHALL read an EVM address's ERC-20 history newest first in pages of `--limit` rows (at most 1,000 per page, the most Etherscan returns in one call). It SHALL read an older page only while the last page was full and fewer than `--limit` counting rows have been read, and at most `--history-pages` pages per address and asset.

#### Scenario: A busy token wallet costs one request
- **WHEN** the newest page of a token history holds `--limit` rows that count
- **THEN** no further page is read and the history is not marked cut

#### Scenario: A token limit above one page
- **WHEN** a token history has 1,800 transfers that count and is read with `--limit 1800`
- **THEN** ChainRecon reads two `tokentx` pages and the history is not marked cut
