# Spec Delta

## ADDED Requirements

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
