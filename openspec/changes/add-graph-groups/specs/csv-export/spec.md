## MODIFIED Requirements

### Requirement: Graph edge list
`chainrecon trace ADDRESS --export FILE.csv` and `/api/trace?...&format=csv` SHALL write one row per edge of the traced graph, UTF-8, with `\n` line endings and this header: `from, from_label, from_kind, to, to_label, to_kind, amount, symbol, usd, transfers, memo, chain, from_explorer, to_explorer, from_history_cut, to_history_cut, from_entity, from_cluster, from_risk, to_entity, to_cluster, to_risk`. The columns up to `to_history_cut` SHALL keep their order so existing imports still match. An unknown kind SHALL be written as `unknown`, an unknown USD value, a missing label, memo, entity or cluster as an empty cell. A summary node (counterparties left out by branching) SHALL appear as one row whose other end has kind `summary` and the label "+N recipients" or "+N senders" (written `'+N recipients`, as every text cell starting with `+`). `chainrecon case export NAME --graph N --format csv` SHALL write a step graph's edge list with the same header.

#### Scenario: Importing into Maltego
- **WHEN** the user exports a trace of an Ethereum address as CSV
- **THEN** each row names both ends with their label and kind, the amount and symbol, the transfer count, and explorer links starting with `https://etherscan.io/address/`

#### Scenario: Entity and risk columns
- **WHEN** an edge goes to a Binance deposit address
- **THEN** its `to_entity` cell reads `Binance` and `to_risk` reads `20`

#### Scenario: Existing columns unchanged
- **WHEN** an analyst's import maps column 14 to `to_explorer`
- **THEN** column 14 still holds `to_explorer` and the new columns follow `to_history_cut`
