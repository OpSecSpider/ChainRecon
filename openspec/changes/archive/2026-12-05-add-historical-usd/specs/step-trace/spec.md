## ADDED Requirements

### Requirement: USD on the transfer's date
`/api/transfers` with `usd=historical` SHALL give each row `usd_at`, its value at the asset's price on the UTC day of the transfer, and each group the sum of its rows' known `usd_at`; USD sort orders SHALL then use `usd_at`. An unknown price SHALL be `null`, shown "—" and sorted last; a price DefiLlama gives with confidence under 0.9 or from more than a day away SHALL be marked approximate. Any other `usd` value SHALL give HTTP 400.

#### Scenario: Same amount, different days
- **GIVEN** two outgoing 1 ETH transfers, on 2018-01-01 and 2025-02-22
- **WHEN** the listing is sorted by `usd_desc` with `usd=historical`
- **THEN** the 2025 transfer is first, with `usd_at` 2658 (DefiLlama at 2025-02-22 00:00 UTC) and the other 776

#### Scenario: Switch in the panel
- **WHEN** the user switches *USD* to *on the date*
- **THEN** the USD column shows prices of each transfer's day and the note says so
