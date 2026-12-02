## ADDED Requirements

### Requirement: OKX network names are all mapped
The OKX import SHALL map every network name OKX uses for a chain ChainRecon reads, including `ETH_`-prefixed spellings such as `ETH_LINEA`, and SHALL report how many rows it skipped because their network is one ChainRecon does not read, without naming those networks.

#### Scenario: Linea rows under ETH_LINEA
- **WHEN** `chainrecon update-labels --okx-file por.zip` imports a file whose Linea rows are named `ETH_LINEA`
- **THEN** those addresses are stored as OKX labels on linea

#### Scenario: A network ChainRecon does not read
- **WHEN** the file has rows on a network that is not mapped
- **THEN** the rows are not stored and the import summary gives their count
