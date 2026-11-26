# csv-export Specification

## Purpose

CSV files are what victims attach to exchange and police requests and what analysts import into Maltego, Neo4j or a spreadsheet. ChainRecon writes three of them: the traced graph's edge list, the victim list from the CLI, and the victim list from the web UI. They must open as plain data in any spreadsheet, even though labels and memos in them come from people who control the addresses.

## Requirements

### Requirement: No formulas from chain data
In every CSV ChainRecon writes, a text cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return SHALL be written with a leading apostrophe (`'`). Numeric cells (amounts, USD values, hop and transfer counts) SHALL be written unchanged, including negative numbers.

#### Scenario: Explorer tag that is a formula
- **WHEN** a node's label in the traced graph is `=HYPERLINK("http://x")`
- **THEN** the graph CSV cell reads `'=HYPERLINK("http://x")`

#### Scenario: TON memo that is a formula
- **WHEN** an edge's deposit memo is `@SUM(1+1)`
- **THEN** the `memo` cell reads `'@SUM(1+1)`

#### Scenario: Label in the victim list
- **WHEN** a sender's label is `+cmd|' /C calc'!A0`
- **THEN** the `label` cell in the CLI victim-list CSV reads `'+cmd|' /C calc'!A0`

#### Scenario: Amounts stay numbers
- **WHEN** an edge's amount is `-1.5`
- **THEN** the `amount` cell reads `-1.5`

#### Scenario: Victim list downloaded from the web UI
- **WHEN** the user presses "Download CSV" on the "Who sent funds here" tab and a label starts with `=`
- **THEN** that label is written with a leading apostrophe

### Requirement: Graph edge list
`chainrecon trace ADDRESS --export FILE.csv` and `/api/trace?...&format=csv` SHALL write one row per edge of the traced graph, UTF-8, with `\n` line endings and this header: `from, from_label, from_kind, to, to_label, to_kind, amount, symbol, usd, transfers, memo, chain, from_explorer, to_explorer, from_history_cut, to_history_cut, from_entity, from_cluster, from_risk, to_entity, to_cluster, to_risk`. The columns up to `to_history_cut` SHALL keep their order so existing imports still match. An unknown kind SHALL be written as `unknown`, an unknown USD value, a missing label, memo, entity or cluster as an empty cell.

#### Scenario: Importing into Maltego
- **WHEN** the user exports a trace of an Ethereum address as CSV
- **THEN** each row names both ends with their label and kind, the amount and symbol, the transfer count, and explorer links starting with `https://etherscan.io/address/`

#### Scenario: Entity and risk columns
- **WHEN** an edge goes to a Binance deposit address
- **THEN** its `to_entity` cell reads `Binance` and `to_risk` reads `20`

#### Scenario: Existing columns unchanged
- **WHEN** an analyst's import maps column 14 to `to_explorer`
- **THEN** column 14 still holds `to_explorer` and the new columns follow `to_history_cut`


### Requirement: Summary rows and step graphs in the edge list
A summary node (counterparties left out by branching) SHALL appear as one row whose other end has kind `summary` and the label "+N recipients" or "+N senders", written `'+N recipients` as every text cell starting with `+`. `chainrecon case export NAME --graph N --format csv` SHALL write a step graph's edge list with the same header.

#### Scenario: Left-out recipients
- **WHEN** a followed node had 17 counterparties left out by `--branching 3`
- **THEN** one row's `to_kind` is `summary` and its `to_label` reads `'+17 recipients`

#### Scenario: Step graph
- **WHEN** the user runs `chainrecon case export theft --graph 1 --format csv`
- **THEN** `theft-graph1.csv` has the same header as `trace --export`
### Requirement: CLI victim list
`chainrecon victims ADDRESS` SHALL write a UTF-8 CSV with the header `address, hop, amount_sent_<SYMBOL>, transactions, first_seen_utc, last_seen_utc, sent_into, label, explorer`, plus an `nfts` column only when at least one sender sent NFTs. Times SHALL be UTC as `YYYY-MM-DD HH:MM`, amounts rounded to 8 decimals. Without `--out`, the file SHALL be written to `~/chainrecon-reports/sources_<chain>_<first 12 chars>_<YYYYMMDD_HHMMSS>.csv`, and its path SHALL be printed.

#### Scenario: Default location
- **WHEN** the user runs `chainrecon victims bc1q… --chain btc`
- **THEN** the terminal prints "CSV saved:" with a path under `~/chainrecon-reports/` whose name starts with `sources_btc_`

#### Scenario: Dust left out
- **WHEN** the address received transfers below the chain's dust threshold and `--include-dust` is not given
- **THEN** those senders are not rows in the CSV

#### Scenario: Writing fails
- **WHEN** the output folder cannot be written
- **THEN** the terminal shows "Could not write CSV:" with the reason, and the command still shows the table

### Requirement: Web UI victim list
"Download CSV" SHALL produce the rows the tab shows, all of them and not only the first 300 on screen, with the header `address, hop, amount_sent_<SYMBOL>, transactions, first_seen_utc, last_seen_utc, label, explorer`. Commas inside a label SHALL be replaced with semicolons.

#### Scenario: More rows than shown
- **WHEN** 450 addresses fed the wallet and the tab shows the first 300
- **THEN** the downloaded CSV holds 450 data rows
