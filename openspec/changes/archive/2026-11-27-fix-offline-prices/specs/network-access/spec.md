## MODIFIED Requirements

### Requirement: Known hosts only
ChainRecon SHALL contact only the hosts listed in `openspec/docs/architecture.md` ("Chains and their sources"): the chain APIs, api.coingecko.com (native prices), coins.llama.fi (token prices), the explorer-tag services and the freeze-check RPC during analysis, and raw.githubusercontent.com, okx.com, data.opensanctions.org and api.telegram.org only on the commands that need them. A host set in `CHAINRECON_SOLANA_RPC` or `CHAINRECON_ETH_RPC` SHALL replace the default for that purpose.

#### Scenario: Label lists only on request
- **WHEN** the user runs any command other than `update-labels`
- **THEN** raw.githubusercontent.com, okx.com and data.opensanctions.org are not contacted

#### Scenario: Tracing a Bitcoin address
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc`
- **THEN** history comes from mempool.space and prices from api.coingecko.com, and no other host is contacted

#### Scenario: Token prices
- **WHEN** the user runs `chainrecon tokens 0x… --chain eth` online
- **THEN** token prices are asked from coins.llama.fi with `ethereum:{contract}` pairs only, and neither the address nor any key is sent there

#### Scenario: Own Solana endpoint
- **WHEN** `CHAINRECON_SOLANA_RPC` is set
- **THEN** Solana requests go to that URL instead of api.mainnet-beta.solana.com

### Requirement: Offline mode for transfer history
With `--offline`, transfer histories SHALL be answered only from `transfers.sqlite`, an address with nothing stored SHALL yield no transfers rather than a request, and stablecoin freeze checks SHALL report "not checked: working offline". Prices follow "Prices offline". Balances and explorer-tag enrichment are not covered by this mode and MAY still contact the network.

#### Scenario: Re-analysis without network
- **WHEN** an address was traced earlier and the user runs `chainrecon --offline timeline ADDRESS`
- **THEN** the timeline is built from stored transfers

#### Scenario: Freeze check offline
- **WHEN** the user runs a report with `--offline`
- **THEN** the USDT/USDC freeze entries say "not checked: working offline"

## ADDED Requirements

### Requirement: Prices offline
With `--offline`, no request SHALL be sent to api.coingecko.com or coins.llama.fi. Native and token prices SHALL come only from prices cached in `cache.sqlite`, whatever their age; a price not cached SHALL be unknown, shown as "—" in text and `null` in JSON, and never counted as 0. `--offline` together with `--fresh` SHALL still send no price request.

#### Scenario: Token holdings offline with nothing cached
- **GIVEN** the address's token transfers are stored and no price is cached
- **WHEN** the user runs `chainrecon --offline tokens 0x… --chain eth`
- **THEN** no request is sent to api.coingecko.com or coins.llama.fi
- **AND** every non-junk token's USD cell is "—" and the output says prices were not fetched because the command is working offline

#### Scenario: Token holdings offline with cached prices
- **GIVEN** some of the tokens' prices were cached two days earlier
- **WHEN** the user runs `chainrecon --offline tokens 0x… --chain eth`
- **THEN** those tokens show their cached USD values, the others show "—"
- **AND** the output gives the date of the oldest cached price used

#### Scenario: Report offline
- **WHEN** the user runs `chainrecon --offline report ADDRESS` and the native price is not cached
- **THEN** no request is sent to api.coingecko.com and the report says USD values are not shown because prices were not fetched

#### Scenario: Web profile offline
- **WHEN** the server runs with `--offline` and the page requests `/api/profile?address=0x…&chain=eth` with no cached ETH price
- **THEN** the response has `balance_usd: null` and a `price_note` saying prices were not fetched

### Requirement: Prices cached and paced
Price answers SHALL be cached in `cache.sqlite` for one hour per coin, so a batched and a single lookup share entries, and paced and retried like other hosts. An answer without a price SHALL be cached; a failed request SHALL NOT be. `--fresh` SHALL fetch prices again and store them.

#### Scenario: Second tokens run within the hour
- **WHEN** the user runs `chainrecon tokens 0x… --chain eth` twice within an hour
- **THEN** the second run sends no request to api.coingecko.com

#### Scenario: Rate-limited price lookup is not cached
- **WHEN** the price source keeps answering HTTP 429 after the retries
- **THEN** that price is unknown in this run and is requested again in the next online run

### Requirement: Missing prices are said
When a USD value cannot be shown, the output SHALL say why: not fetched (working offline), no price known to the price source, the lookup failed (naming the source and the cause, without any key or query string), or over the token cap. In `tokens` the total SHALL be labelled as the total of priced tokens whenever a non-junk token has no price.

#### Scenario: Rate limit during tokens
- **WHEN** DefiLlama's rate limit is reached while pricing an address's tokens
- **THEN** the unpriced tokens show "—", the output counts them as "price lookup failed (DefiLlama rate limit)"
- **AND** the total row reads "Total (priced tokens)"

#### Scenario: Token without a market price
- **WHEN** DefiLlama answers without a price for a token's contract
- **THEN** that token shows "—" and is counted as "DefiLlama has no price"

### Requirement: Token prices in batches
`tokens` SHALL ask for up to 100 token contracts per coins.llama.fi request and price at most 2,000 tokens per command. Tokens past the cap SHALL show "—" and the output SHALL say how many were not priced because of the cap. A batch DefiLlama refuses SHALL be split until single contracts. Once the rate limit is reached, no further price request SHALL be sent in that command.

#### Scenario: Many tokens on a cold cache
- **GIVEN** an address holds 752 non-junk tokens and no price is cached
- **WHEN** the user runs `chainrecon tokens 0x… --chain eth`
- **THEN** at most 8 requests are sent to coins.llama.fi for token prices and none to api.coingecko.com

#### Scenario: Holdings over the cap
- **WHEN** an address holds 2,005 non-junk tokens
- **THEN** 5 tokens show "—" and the output says 5 tokens were not priced because of the 2,000-token cap
