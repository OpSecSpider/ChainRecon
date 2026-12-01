## ADDED Requirements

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
