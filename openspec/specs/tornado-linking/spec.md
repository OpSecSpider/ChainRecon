# tornado-linking Specification

## Purpose
How ChainRecon reads the deposit and withdrawal events of the Tornado Cash ETH pools on Ethereum into a local table within stated request caps, resumably and without losing rows on short or empty Etherscan pages, how it scores possible deposit ↔ withdrawal pairs by named methods from published research with evidence and confidence, and how a candidate is shown in the terminal, trace, profile and web UI as a heuristic lead that never becomes a label, type or risk score.

## Requirements

### Requirement: Pool catalogue
ChainRecon SHALL know the Tornado Cash ETH pools on Ethereum (0.1, 1, 10 and 100 ETH) and the routers that deposit into them, each with its denomination and deployment block. Every pool and router SHALL have a `known.json` label of type `mixer` with a source.

#### Scenario: 1 ETH pool
- **WHEN** `label 0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936` runs
- **THEN** it shows a Tornado Cash 1 ETH pool label of type `mixer` with its source

### Requirement: Pool events are synced into a local table
`tornado sync` SHALL read each pool's `Deposit` and `Withdrawal` logs from Etherscan into `transfers.sqlite`, with the deposit's sender, the withdrawal's recipient, relayer and fee, and each transaction's gas price. A later run SHALL continue from the last stored block. No other command and no web route SHALL read pool events from the network.

#### Scenario: Second sync
- **WHEN** `tornado sync` ran to completion and runs again
- **THEN** it requests only blocks after the last stored block of each pool

#### Scenario: Trace does not sync
- **WHEN** `trace` reaches a pool and the table is empty
- **THEN** no `getLogs` request is made and the finding says "pool events not synced: run chainrecon tornado sync"

### Requirement: Sync is capped, resumable and reports progress
A sync run SHALL make at most `--max-requests` Etherscan calls (default 500, maximum 5,000), print progress per pool, and store each page with its last block before the next request, never splitting a block across pages. A run stopped by the cap, an error or an interrupt SHALL keep every whole page and say where it stopped.

#### Scenario: Stopped by the cap
- **WHEN** a sync reaches 500 requests before the newest block
- **THEN** it prints "stopped after 500 requests at block N; run again to continue", and the next run starts at block N + 1

#### Scenario: Cap above the maximum
- **WHEN** the user runs `tornado sync --max-requests 9000`
- **THEN** it is refused before any request

#### Scenario: Error mid-sync
- **WHEN** Etherscan returns an error on page 7
- **THEN** pages 1–6 stay stored, the error is shown without the API key, and the next run starts after page 6

### Requirement: Only a clearly short page ends a stream
A sync SHALL ask for at most 1,000 rows a call and SHALL end a stream only on a clearly short page: an empty page SHALL be asked again once, and a page with at least 90 % of the rows asked SHALL be read on from.

#### Scenario: A nearly full page
- **WHEN** Etherscan answers 998 rows for a page of 1,000 while the pool's history goes on
- **THEN** the sync reads the next page from that page's last block and stores every row once

#### Scenario: An empty page mid-range
- **WHEN** Etherscan answers an empty page for a range that holds events
- **THEN** the page is asked again once before the stream is taken as ended

### Requirement: Deposits and withdrawals are linked by named methods
`tornado link` SHALL return candidates scored by the methods `tornado-address-match` (high), `tornado-gas-price` (medium, blocks before London only), `tornado-linked-addresses` (medium with at least 3 transfers, low with fewer), `tornado-multi-denomination` (medium) and `tornado-fifo` (low). Each candidate SHALL carry `kind` heuristic, every matched method with its evidence, and a confidence. A candidate matched only by `tornado-fifo` SHALL be shown as having no linking evidence.

#### Scenario: Address match
- **WHEN** an address deposits into the 10 ETH pool and later the same address receives a withdrawal from it
- **THEN** that withdrawal is the first candidate with method `tornado-address-match` and confidence high

#### Scenario: Only time order
- **WHEN** no method other than `tornado-fifo` matches a deposit
- **THEN** the output says "no linking evidence; nearest withdrawals by time order" and every candidate is low

### Requirement: Linking is capped and local
Linking SHALL read only the local event table and stored histories. Per deposit it SHALL look at withdrawals within `--window` days (default 30, maximum 365), score at most 1,000 of them (the nearest in time, saying so when more exist) and return at most `--max-candidates` (default 10, maximum 50). History fetches SHALL happen only with `--read-histories N` (maximum 25).

#### Scenario: No fetch by default
- **WHEN** `tornado link ADDRESS` runs
- **THEN** no request is made

#### Scenario: Many withdrawals
- **WHEN** 1,400 withdrawals follow a deposit within the window
- **THEN** 1,000 are scored and the output says 400 were not scored

### Requirement: Candidates in trace, profile and the web
A trace that reaches a pool deposit SHALL add a heuristic finding with the top 3 candidates and SHALL NOT follow them. `profile` SHALL list the address's deposits and withdrawals with candidates. `/api/tornado-links` SHALL return the same as `link --json` from the local table, and the side panel SHALL let the investigator add a candidate as a dashed edge marked with its method and confidence, kept as such in the saved investigation file.

#### Scenario: Trace into a pool
- **WHEN** a traced address sends 10 ETH to the 10 ETH pool
- **THEN** the trace stops at the pool as before and shows "deposited 10 ETH into Tornado Cash: 10 ETH; N candidate withdrawals (heuristic)" with the top candidates

#### Scenario: Saved heuristic edge
- **WHEN** the investigator adds a candidate to the graph, saves the investigation and loads it again
- **THEN** the edge is dashed and carries its method and confidence

### Requirement: Candidates are leads, never labels
A candidate SHALL NOT create or change a label, a label type, an entity or a risk category of any address, and SHALL be worded as "possible withdrawal of this deposit", never as ownership or identity.

#### Scenario: High-confidence candidate
- **WHEN** a withdrawal recipient is a high-confidence candidate for a deposit from a sanctioned address
- **THEN** the recipient's label, type and risk score stay what they were without the link

### Requirement: Pool event tables are compact
The local Tornado Cash tables SHALL store only what sync, status and linking read: no commitment or nullifier hash, one index serving lookups by transaction, and a recipient index over withdrawals only. Opening a store made with the earlier layout SHALL rebuild the tables from the stored rows once, without any network request, keeping every event, depositor and sync cursor.

#### Scenario: Upgrade keeps the synced data
- **WHEN** a store synced with the earlier layout (schema version 13) is opened
- **THEN** it has the same number of events per pool and kind, the same depositors and the same cursors, no `note` column, and a following `tornado sync` requests only blocks after the stored cursors

#### Scenario: Pairings unchanged
- **WHEN** `tornado link` runs on the same deposit before and after the upgrade
- **THEN** it returns the same candidates, scores and evidence

#### Scenario: Interrupted upgrade
- **WHEN** copying the rows fails during the upgrade
- **THEN** the old tables and schema version stay, and the next open tries again
