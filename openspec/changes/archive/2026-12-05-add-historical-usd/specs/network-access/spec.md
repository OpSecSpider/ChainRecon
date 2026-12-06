## ADDED Requirements

### Requirement: Historical prices from DefiLlama
Prices on a transfer's date SHALL be asked from coins.llama.fi `/batchHistorical` only when the user chooses USD on the date, with coin keys and UTC day timestamps only — never an address, hash or key. A listing SHALL send at most 10 such requests (`CHAINRECON_HIST_PRICE_REQUESTS`, 1–50) of at most 100 coin-day pairs, and none after a 429; days left unpriced SHALL be said. Answers SHALL be kept in `cache.sqlite` and asked again only when DefiLlama had no price, after 24 hours.

#### Scenario: Days already kept
- **GIVEN** every day of a listing is in the day-price table
- **WHEN** the listing is asked with `usd=historical`, also with `--fresh`
- **THEN** no request is sent to coins.llama.fi

#### Scenario: Offline
- **GIVEN** `--offline`
- **WHEN** the listing is asked with `usd=historical`
- **THEN** no request is sent and days not kept are `null`

#### Scenario: Request cap
- **GIVEN** a listing over 1,000 days not kept and the default cap
- **WHEN** it is asked with `usd=historical`
- **THEN** at most 10 requests are sent and the response says how many days were not priced
