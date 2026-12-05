# evm-history Specification

## Purpose
How much of an EVM address's native-coin history ChainRecon reads, so that dust sprayed onto an address after a theft cannot hide its earlier outgoing transfers, and how a history that was cut short is reported and cached.

## Requirements

### Requirement: Dust does not use up the history limit
When ChainRecon reads an EVM address's native-coin history (normal and internal transactions), `--limit` SHALL count only rows sent by the address itself and rows carrying at least the chain's dust level (about USD 3 of its native coin; the levels are listed in the scenario below). Incoming dust, failed transactions and zero-value calls SHALL still be returned and stored, but SHALL NOT count toward `--limit`.

#### Scenario: Dust level per chain
- **WHEN** an incoming native transfer is smaller than its chain's dust level: 0.002 ETH on Ethereum, Arbitrum, Optimism, Base, Linea, Unichain, Abstract and World Chain; 0.005 BNB on BSC; 5 MATIC on Polygon; 10 MNT on Mantle; 100 S on Sonic; 50 CELO on Celo; 40 BERA on Berachain; 80 SEI on Sei; 0.05 HYPE on HyperEVM; 300 MON on Monad; 70 XPL on Plasma; 1 USDT0 on Stable; 0.5 AVAX on Avalanche; 3 XRP on XRPL EVM
- **THEN** it is stored and returned but does not count toward `--limit`
#### Scenario: Payouts older than a burst of dust are traced
- **WHEN** an Ethereum address sent 40 transfers of 10,000 ETH and afterwards received 982 incoming transfers of 0.0001 ETH, and `trace` is run on it with the default `--limit 1000` and `--history-pages 5`
- **THEN** the tree lists payout recipients as outflows of the address, and no history-cut note is shown for it

#### Scenario: Dust is kept for the checks that use it
- **WHEN** the same address is checked with `timeline`
- **THEN** the 982 incoming dust transfers are reported as dust ignored

#### Scenario: The address's own small sends count
- **WHEN** the address sent 0.0001 ETH to another address
- **THEN** that row counts toward `--limit` and `trace` can follow it like any other outflow

#### Scenario: Dust level on a newly added chain
- **WHEN** a Sonic address received 300 incoming transfers of 1 S and earlier sent 5 transfers of 50,000 S, and `trace` is run with `--limit 100`
- **THEN** the 300 transfers of 1 S do not count toward the limit and the 5 outgoing transfers are traced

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
ChainRecon SHALL read an EVM address's ERC-20 history newest first in pages of `--limit` rows (at most 1,000 per page, the most Etherscan returns in one call). It SHALL read an older page only while the last page was full and fewer than `--limit` counting rows have been read, and at most `--history-pages` pages per address and asset.

#### Scenario: A busy token wallet costs one request
- **WHEN** the newest page of a token history holds `--limit` rows that count
- **THEN** no further page is read and the history is not marked cut

#### Scenario: A token limit above one page
- **WHEN** a token history has 1,800 transfers that count and is read with `--limit 1800`
- **THEN** ChainRecon reads two `tokentx` pages and the history is not marked cut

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

### Requirement: A native coin that is also a token is read once as native
On a chain whose native coin is also a token contract (Celo's CELO, Stable's USDT0, Polygon's POL at 0x…1010, XRPL EVM's XRP at 0xEeee…EEeE), native history SHALL include that contract's token transfers, each kept only when no normal or internal row has the same hash, sender, receiver and amount at the token's precision, and shown as the native coin. The all-token history SHALL leave the contract out.

#### Scenario: CELO sent through the token interface
- **WHEN** a Celo address calls a contract with transaction value 0 that moves 80 CELO from it through the CELO token contract
- **THEN** its native history shows 80 CELO sent in that transaction

#### Scenario: CELO seen in both lists
- **WHEN** a Celo address sends 120 CELO in a transaction that Etherscan lists both as a native transaction and as a CELO token transfer
- **THEN** its native history shows 120 CELO sent once and its token holdings do not list the CELO contract

#### Scenario: USDT0 on Stable seen in both lists
- **WHEN** a Stable address sends 25 USDT0 natively, which Etherscan lists as a native transaction of 25 and as a USDT0 token transfer of 25 (6 decimals)
- **THEN** its native history shows 25 USDT0 sent once and its token holdings do not list USDT0

#### Scenario: POL sent through the system contract
- **WHEN** a Polygon address A calls `transfer(B, 79)` on 0x…1010 with 79 POL as transaction value, which Etherscan lists as A → 0x…1010 for A, as an internal 0x…1010 → B for B, and as a POL token transfer A → B
- **THEN** the native history of A and of B each shows 79 POL from A to B once, no row to or from 0x…1010, and their token holdings do not list 0x…1010

#### Scenario: XRP bridged to XRPL EVM
- **WHEN** an XRPL EVM address received 11.8 XRP through Axelar, which the explorer lists only as an XRP token transfer from 0x0000000000000000000000000000000000000000 in a transaction that calls `execute` on Axelar's ITS contract
- **THEN** its native history shows 11.8 XRP received from Axelar's ITS contract (0xB5FB4BE02232B1bBA4dC8f81dc24C26980dE9e3C), and its token holdings do not list the XRP contract

#### Scenario: XRP minted outside Axelar
- **WHEN** an XRPL EVM address received XRP as a token transfer from 0x0000000000000000000000000000000000000000 in a transaction not sent to Axelar's ITS contract
- **THEN** its native history shows that XRP received from 0x0000000000000000000000000000000000000000 and the trace line says it was minted by the chain

### Requirement: A move through the coin contract shows its real counterpart
When the coin's token contract carries a move, normal or internal rows of the same hash and amount that go from the token row's sender to the contract or from the contract to its receiver SHALL be replaced by the token row.

#### Scenario: A contract sends POL through the system contract
- **WHEN** contract C sends 3 POL to B by calling `transfer(B, 3)` on 0x…1010 inside another call, which Etherscan lists as internal C → 0x…1010 and 0x…1010 → B and as a POL token transfer C → B
- **THEN** the native history of C shows one row, 3 POL from C to B

#### Scenario: A half of another amount
- **WHEN** a Polygon transaction holds an internal 0x…1010 → D of 1 POL and a POL token transfer A → D of 2 POL
- **THEN** both rows are kept

### Requirement: Token holdings say why none are shown
When `tokens` has no holding to show, it SHALL say which case applies: no token transfer was read; token transfers were read but none leaves a positive balance in the part read, with the number of transfers and tokens read; or the chain has no tokens (Bitcoin, Litecoin, Dogecoin), in which case nothing is read. The line SHALL contain only ChainRecon's own counts, no token name or symbol from the chain.

#### Scenario: Only outgoing transfers read
- **WHEN** `tokens` runs on an address whose read token history holds 1,000 outgoing USDT0 transfers and no incoming one
- **THEN** the output says 1,000 token transfers of 1 token were read and none leaves a positive balance, and does not say that no token transfers were found

#### Scenario: No token transfers
- **WHEN** `tokens` runs on an address with no token transfer
- **THEN** the output says no token transfers were found for the address on that chain

#### Scenario: A chain without tokens
- **WHEN** `tokens --chain btc` runs
- **THEN** the output says the chain has no tokens and no history request is made

### Requirement: Token holdings say when the read stopped at the limit
When the token read for `tokens` stopped at `--limit` (not at the history's end, not cut at the page cap), `tokens` SHALL first warn that only the latest N token transfers back to a date were read and older ones were not, naming `--limit`. A cut read SHALL show only the history-cut line. The warning SHALL hold only ChainRecon's own counts and date.

#### Scenario: Read stopped at the limit
- **WHEN** `tokens` runs on an address whose token history has more than 1,000 transfers and the read stops at 1,000 under the page cap
- **THEN** the output warns that the latest 1,000 token transfers were read back to the oldest date read, that older ones were not read, and names `--limit`

#### Scenario: Whole history read
- **WHEN** `tokens` runs on an address whose whole token history fits in the read
- **THEN** no limit warning and no history-cut line are printed

#### Scenario: Read cut at the page cap
- **WHEN** the token history read for `tokens` is cut at `--history-pages`
- **THEN** only the history-cut line is printed, not the limit warning

### Requirement: Token holdings read up to --limit transfers
`tokens` SHALL take `--limit` (default 1,000): how many token transfers that count are read. Pages stay capped by `--history-pages`.

#### Scenario: A larger limit
- **WHEN** `tokens --limit 5000` runs
- **THEN** the token history read asks for up to 5,000 transfers that count

### Requirement: A token named after its chain's coin is a counterfeit
On every chain ChainRecon reads, a token whose symbol (look-alike letters folded) equals the ticker of that chain's own coin SHALL be marked a counterfeit and hidden from `tokens` holdings, unless it comes from a contract that is the coin's own token on that chain.

#### Scenario: A fake BNB on BSC
- **WHEN** `tokens` runs on a BSC address that received a token with symbol "BNB" from an unknown contract
- **THEN** the token is hidden as a counterfeit BNB and kept out of the total

#### Scenario: A fake ETH on an Ethereum L2
- **WHEN** `tokens` runs on a Base address that received a token with symbol "ETH"
- **THEN** the token is hidden as a counterfeit ETH

#### Scenario: The coin's own token contract
- **WHEN** `tokens` runs on a Celo address holding CELO from the CELO token contract
- **THEN** CELO is shown as a holding, not as a counterfeit

#### Scenario: Every chain has its coin
- **WHEN** a chain is added to ChainRecon's EVM chains
- **THEN** the selftest fails until the chain's coin ticker is listed

### Requirement: A coin contract that only mirrors native moves is left out of tokens
On Abstract, whose ETH L2BaseToken 0x000000000000000000000000000000000000800a emits a token event for every ETH move that the native lists already hold, the all-token history (read or stored) SHALL leave the contract out, and native history SHALL be read from the normal and internal lists only.

#### Scenario: ETH on Abstract
- **WHEN** `tokens` runs on an Abstract address whose token history holds 438 L2BaseToken rows
- **THEN** no ETH token is listed next to the native balance, and its native history read makes no request for the L2BaseToken list

#### Scenario: The contract asked for by name
- **WHEN** the token history of an Abstract address is read for the token 0x…800a
- **THEN** its rows are returned

### Requirement: An explorer that has not finished indexing does not give a complete history
When an explorer answers a list request with rows but says some of them are not yet processed (Blockscout's `status: "2"` for internal transactions), ChainRecon SHALL keep the rows, SHALL mark that list cut with a note that the explorer has not finished indexing, SHALL NOT cache that answer in `cache.sqlite`, and SHALL NOT store the history as complete. Pages SHALL still ask for at most 1,000 rows whichever source serves the chain.

#### Scenario: Recent internal transactions on Optimism
- **WHEN** explorer.optimism.io answers `txlistinternal` with status 2 and 40 rows for an address
- **THEN** the 40 rows are used, the trace shows the history-cut note with the indexing reason, and a later read asks the explorer again

#### Scenario: Same page size on Blockscout
- **WHEN** an Optimism address is read from explorer.optimism.io with `--limit 5000`
- **THEN** every `txlist` request asks for at most 1,000 rows
