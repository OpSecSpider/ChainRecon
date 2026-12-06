# network-access Specification

## Purpose

ChainRecon reads public blockchain data from third-party APIs. Which hosts it contacts, what it sends them, how it treats their limits and errors, and when it stays local decide both the user's privacy and whether a result can be trusted: a failed request must never pass for an empty wallet.

## Requirements

### Requirement: Known hosts only
ChainRecon SHALL contact only the hosts listed in `openspec/docs/architecture.md` ("Chains and their sources"): during analysis the chain APIs, price APIs, explorer-tag services, the freeze-check RPC, gateway.liquify.com and midgard.mayachain.info (Midgard), chainflip-swap.chainflip.io, xrplcluster.com, api.haskoin.com; other hosts only on the commands that need them.

#### Scenario: Label lists only on request
- **WHEN** the user runs any command other than `update-labels`
- **THEN** raw.githubusercontent.com, okx.com and data.opensanctions.org are not contacted

#### Scenario: Tracing a Bitcoin address
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc` on an address with no THORChain, MAYAChain or Chainflip transaction
- **THEN** history comes from mempool.space and prices from api.coingecko.com, and no other host is contacted

#### Scenario: Token prices
- **WHEN** the user runs `chainrecon tokens 0x… --chain eth` online
- **THEN** token prices are asked from coins.llama.fi with `ethereum:{contract}` pairs only, and neither the address nor any key is sent there

#### Scenario: THORChain swap in a trace
- **WHEN** a trace passes a transaction recognised as a THORChain deposit
- **THEN** gateway.liquify.com is asked about that transaction hash only

#### Scenario: MAYAChain swap in a trace
- **WHEN** a trace passes a deposit to MAYAChain's Ethereum router
- **THEN** midgard.mayachain.info is asked about that transaction hash only and gateway.liquify.com is not asked

#### Scenario: Chainflip swap in a trace
- **WHEN** a trace passes a transfer to Chainflip's Ethereum Vault
- **THEN** chainflip-swap.chainflip.io is asked about that transaction hash only

#### Scenario: Tracing an XRP address
- **WHEN** the user runs `chainrecon trace r… --chain xrp` on an address with no THORChain transaction
- **THEN** history comes from xrplcluster.com and prices from api.coingecko.com, and no other host is contacted

#### Scenario: Tracing a Bitcoin Cash address
- **WHEN** the user runs `chainrecon trace bitcoincash:q… --chain bch` on an address with no THORChain transaction
- **THEN** history comes from api.haskoin.com and prices from api.coingecko.com, and no other host is contacted

### Requirement: Own endpoints replace the defaults
`CHAINRECON_SOLANA_RPC`, `CHAINRECON_ETH_RPC`, `CHAINRECON_MIDGARD_URL`, `CHAINRECON_MAYA_MIDGARD_URL`, `CHAINRECON_CHAINFLIP_URL` and `CHAINRECON_XRPL_URL` SHALL replace their default host.

#### Scenario: Own Solana endpoint
- **WHEN** `CHAINRECON_SOLANA_RPC` is set
- **THEN** Solana requests go to that URL instead of api.mainnet-beta.solana.com

#### Scenario: Own Midgard
- **WHEN** `CHAINRECON_MIDGARD_URL` or `CHAINRECON_MAYA_MIDGARD_URL` is set
- **THEN** that protocol's Midgard requests go to that URL instead of its default host

#### Scenario: Own Chainflip endpoint
- **WHEN** `CHAINRECON_CHAINFLIP_URL` is set
- **THEN** Chainflip status requests go to that URL instead of chainflip-swap.chainflip.io

#### Scenario: Own XRP Ledger server
- **WHEN** `CHAINRECON_XRPL_URL` is set
- **THEN** XRP Ledger requests go to that URL instead of xrplcluster.com, and its path and query never appear in error text

### Requirement: OpenSanctions only with its flag
data.opensanctions.org SHALL be contacted only by `update-labels --opensanctions`, and only with GET requests for public dataset files on that host; no address, key or user data SHALL be sent to it.

#### Scenario: OpenSanctions only with its flag
- **WHEN** the user runs `chainrecon update-labels` without `--opensanctions`
- **THEN** data.opensanctions.org is not contacted

### Requirement: API keys go only to their own service
Each API key SHALL be sent only to the service that issued it: `ETHERSCAN_API_KEY` to api.etherscan.io, `BLOCKSCOUT_API_KEY` to api.blockscout.com, `TRONGRID_API_KEY` to api.trongrid.io, `TONCENTER_API_KEY` to toncenter.com, `TONAPI_KEY` to tonapi.io, `TRONSCAN_API_KEY` to apilist.tronscanapi.com, `CHAINABUSE_KEY` to api.chainabuse.com, and the Telegram bot token to api.telegram.org. Keys SHALL NOT appear in cache keys or in case files written by `chainrecon case`.

#### Scenario: Cached Etherscan answer
- **WHEN** an Etherscan response is stored in `cache.sqlite`
- **THEN** its cache key holds the chain and query parameters without the API key

#### Scenario: Missing Etherscan key
- **WHEN** a chain read through Etherscan and without a Blockscout source (every Etherscan chain except optimism and gnosis) is queried without `ETHERSCAN_API_KEY`
- **THEN** the command stops with a message explaining where to get a free key, and no request is sent

#### Scenario: Etherscan key and Avalanche
- **WHEN** `ETHERSCAN_API_KEY` is set and an Avalanche address is read
- **THEN** the request to api.routescan.io carries no `apikey`

#### Scenario: Keys stay with their service
- **GIVEN** both `ETHERSCAN_API_KEY` and `BLOCKSCOUT_API_KEY` are set and Optimism is read from Blockscout
- **WHEN** any request goes to api.blockscout.com or api.etherscan.io
- **THEN** the Etherscan key never goes to api.blockscout.com, the Blockscout key never goes to api.etherscan.io, and neither appears in an error or a cache key

#### Scenario: The XRPL EVM explorer gets no Blockscout key
- **GIVEN** `BLOCKSCOUT_API_KEY` is set
- **WHEN** an XRPL EVM address is read from explorer.xrplevm.org (a Blockscout instance)
- **THEN** that request carries no `apikey` and no `chain_id`

#### Scenario: Chainabuse key
- **WHEN** `chainrecon chainabuse ADDRESS` sends a request
- **THEN** the key goes only to api.chainabuse.com in the Basic authorization header and is not written to `chainabuse.sqlite`

### Requirement: Secrets never appear in error output
When a request fails, the error ChainRecon shows or saves SHALL NOT contain an API key or the secret parts of a user-supplied endpoint URL (`CHAINRECON_SOLANA_RPC`, `CHAINRECON_ETH_RPC`): its path and query. Each secret SHALL be replaced with `***`. The error SHALL still name the service and keep the status code or cause. This SHALL hold in the terminal, `/api/*` JSON, case files and evidence packs.

#### Scenario: Etherscan answers with an HTTP error
- **GIVEN** `ETHERSCAN_API_KEY` is set
- **WHEN** Etherscan answers HTTP 502 while `chainrecon profile 0x… --chain eth` runs
- **THEN** the error shown names Etherscan and the 502 status
- **AND** the key does not appear in it; the URL shows `apikey=***`

#### Scenario: No connection to Etherscan
- **GIVEN** `ETHERSCAN_API_KEY` is set
- **WHEN** the connection to api.etherscan.io fails (no network, DNS failure or timeout)
- **THEN** the error says the Etherscan request failed and does not contain the key

#### Scenario: Private Solana endpoint with the key in the query
- **GIVEN** `CHAINRECON_SOLANA_RPC` is `https://rpc.example/?api-key=SECRET`
- **WHEN** a request to it fails
- **THEN** the error says the Solana RPC request failed and does not contain `SECRET`

#### Scenario: Private Ethereum endpoint with the key in the path
- **GIVEN** `CHAINRECON_ETH_RPC` is `https://mainnet.example/v3/SECRET`
- **WHEN** a freeze check cannot reach it
- **THEN** the freeze entry's error does not contain `SECRET`

#### Scenario: Case file after a failed request
- **GIVEN** `ETHERSCAN_API_KEY` is set and Etherscan cannot be reached
- **WHEN** the user runs `chainrecon report 0x… --chain eth`
- **THEN** neither the HTML nor the JSON case file contains the key, including the "Parts that could not be read" section

#### Scenario: Web API error
- **GIVEN** `ETHERSCAN_API_KEY` is set and Etherscan answers HTTP 502
- **WHEN** the page requests `/api/profile?address=0x…&chain=eth`
- **THEN** the response is 400 and its `error` text does not contain the key

#### Scenario: Public endpoints stay readable
- **WHEN** a request to mempool.space fails
- **THEN** the error still shows the host and the failing path, since they hold no secret

### Requirement: Telegram only on request
Alerts SHALL be sent to Telegram only when `chainrecon watch run` is given `--telegram` and both `CHAINRECON_TG_TOKEN` and `CHAINRECON_TG_CHAT` are set, and only for `high` and `move` alerts.

#### Scenario: Flag without credentials
- **WHEN** the user runs `chainrecon watch run --telegram` without `CHAINRECON_TG_CHAT`
- **THEN** alerts are shown in the terminal and nothing is sent to api.telegram.org

### Requirement: Errors are not empty results
A request that fails, is refused, or is rate-limited SHALL be reported as an error naming the service and, where known, the remedy; it SHALL NOT be shown as an address with no history, and error answers SHALL NOT be cached. Etherscan's refusal of a chain outside the free plan SHALL be reported as needing a paid plan, and its answer that a chain's shared free daily quota is spent SHALL be reported with the reset time it names, without retrying.

#### Scenario: Free Etherscan plan on Base
- **WHEN** the user traces an address with `--chain base` on a free Etherscan key
- **THEN** the error says Base needs a paid Etherscan plan and that the wallet is not shown as empty

#### Scenario: Rate limit that does not clear
- **WHEN** a host keeps answering HTTP 429 after the retries
- **THEN** the command reports that the host's rate limit was reached and suggests waiting, lowering `--depth`/`--branching`, or setting an API key

#### Scenario: Shared free quota on Linea spent
- **WHEN** the user traces an address with `--chain linea` and Etherscan answers "Community Free API Limit reached. Resets 2026-11-30 00:00:00 UTC"
- **THEN** the error says the shared free Etherscan quota for Linea is spent until 2026-11-30 00:00 UTC, the wallet is not shown as empty, the request is not retried and the answer is not cached

#### Scenario: Named reset already past
- **WHEN** Etherscan answers the same text at 08:00 UTC on 2026-11-30, after the reset it names
- **THEN** the error says the quota was spent again since its reset at 2026-11-30 00:00 UTC and refills at Etherscan's next daily reset

### Requirement: Polite request pacing
Requests SHALL be spaced per host (for example 0.25 s for mempool.space, 1.1 s for the public Solana endpoint and for keyless toncenter and tonapi, 0.22 s for Etherscan). On HTTP 429 the request SHALL be retried up to 3 times with doubling delay, honouring `Retry-After`. Every request SHALL have a timeout.

#### Scenario: Server asks to wait
- **WHEN** a host answers 429 with `Retry-After: 5`
- **THEN** the next attempt waits at least 5 seconds

### Requirement: Cached and stored data
Successful API answers SHALL be cached for one hour, and normalised transfers SHALL be kept in `transfers.sqlite` and reused for 24 hours, so repeating an analysis does not repeat its requests. `--fresh` SHALL bypass both and store what it fetches. `watch` and `case refresh` SHALL always read fresh data.

#### Scenario: Second look at the same address
- **WHEN** the user runs `chainrecon profile ADDRESS` twice within an hour
- **THEN** the second run makes no request for that address's history

#### Scenario: Forcing fresh data
- **WHEN** the user runs `chainrecon --fresh trace ADDRESS`
- **THEN** history is fetched from the network even if it is cached or stored

### Requirement: Offline mode for transfer history
With `--offline`, transfer histories SHALL be answered only from `transfers.sqlite`, an address with nothing stored SHALL yield no transfers rather than a request, and stablecoin freeze checks SHALL report "not checked: working offline". Prices follow "Prices offline". Balances and explorer-tag enrichment are not covered by this mode and MAY still contact the network.

#### Scenario: Re-analysis without network
- **WHEN** an address was traced earlier and the user runs `chainrecon --offline timeline ADDRESS`
- **THEN** the timeline is built from stored transfers

#### Scenario: Freeze check offline
- **WHEN** the user runs a report with `--offline`
- **THEN** the USDT/USDC freeze entries say "not checked: working offline"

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

### Requirement: ICIJ only with its flag
offshoreleaks-data.icij.org SHALL be contacted only by `update-labels --icij` without `--drop`, and only with a GET for the public Offshore Leaks archive; no address, entity name, key or user data SHALL be sent to it.

#### Scenario: ICIJ only with its flag
- **WHEN** the user runs `chainrecon update-labels` without `--icij`, or any other command
- **THEN** offshoreleaks-data.icij.org is not contacted

#### Scenario: Entity lookup stays local
- **WHEN** the user runs `chainrecon labels entity garantex` with ICIJ matches stored
- **THEN** no request is made to any ICIJ host

### Requirement: UCI only with the BitcoinHeist flag
archive.ics.uci.edu SHALL be contacted only by `update-labels --bitcoinheist` without `--drop`, and only with a GET for the public BitcoinHeist zip; no address, key or user data SHALL be sent to it.

#### Scenario: Other commands
- **WHEN** the user runs `chainrecon update-labels` without `--bitcoinheist`, or any other command
- **THEN** archive.ics.uci.edu is not contacted

#### Scenario: Coinbase rows need no new host
- **WHEN** the user runs `chainrecon profile ADDRESS --chain btc` on an address paid block rewards
- **THEN** history comes from mempool.space only and pools are read from the local labels database

### Requirement: Avalanche through Routescan, keyless
ChainRecon SHALL read Avalanche C-Chain history from Routescan's Etherscan-compatible API (api.routescan.io) with the same parameters as Etherscan, without `chainid` and without any API key, at most 2 requests a second. A Routescan limit or error SHALL be reported naming Routescan and SHALL NOT be shown as an empty wallet or cached.

#### Scenario: Tracing an Avalanche address
- **WHEN** the user runs `chainrecon trace 0x… --chain avalanche` on an address with no THORChain, MAYAChain or Chainflip transaction
- **THEN** history comes from api.routescan.io and prices from api.coingecko.com and coins.llama.fi, and api.etherscan.io is not contacted

#### Scenario: No Etherscan key
- **WHEN** `ETHERSCAN_API_KEY` is not set and the user runs `chainrecon profile 0x… --chain avalanche`
- **THEN** the profile is read from Routescan and no key is sent to it

#### Scenario: Daily limit spent
- **WHEN** Routescan answers that the keyless daily limit is reached
- **THEN** the command says Routescan's daily limit for keyless use is spent and the wallet is not empty, without retrying, and the answer is not cached

### Requirement: XRPL EVM through its explorer, keyless
ChainRecon SHALL read XRPL EVM history from the Etherscan-compatible API of the chain's Blockscout explorer (explorer.xrplevm.org/api) with the same parameters as Etherscan, without `chainid` and without any API key, at most 4 requests a second. An explorer limit, an error or an answer that internal transactions are not yet indexed SHALL be reported naming explorer.xrplevm.org and SHALL NOT be shown as an empty wallet or cached.

#### Scenario: Tracing an XRPL EVM address
- **WHEN** the user runs `chainrecon trace 0x… --chain xrplevm` on an address with no Axelar transaction
- **THEN** history comes from explorer.xrplevm.org and prices from api.coingecko.com and coins.llama.fi, and api.etherscan.io is not contacted

#### Scenario: No Etherscan key
- **WHEN** `ETHERSCAN_API_KEY` is set and the user runs `chainrecon profile 0x… --chain xrplevm`
- **THEN** the requests to explorer.xrplevm.org carry no `apikey` and no `chainid`

#### Scenario: Internal transactions not yet indexed
- **WHEN** explorer.xrplevm.org answers `txlistinternal` with status 2
- **THEN** the command says the explorer has not indexed that address's internal transactions yet, the answer is not cached, and the next run asks again

#### Scenario: Avalanche unchanged
- **WHEN** an Avalanche address is read after this change
- **THEN** requests still go to api.routescan.io without a key and at most 2 a second

### Requirement: XRPL EVM balance from the chain's JSON-RPC
ChainRecon SHALL read an XRPL EVM balance from the chain's own JSON-RPC (rpc.xrplevm.org, `eth_getBalance`, no key), because the explorer's balance misses moves on the chain's Cosmos side.

#### Scenario: Balance from the chain
- **WHEN** the user runs `chainrecon profile 0x… --chain xrplevm`
- **THEN** the balance is asked from rpc.xrplevm.org with `eth_getBalance` and the address only, and the explorer's `balance` action is not used

### Requirement: Axelar reads touch only Axelar transactions
During analysis ChainRecon SHALL read a transaction again for Axelar only when the history already shows it sent to or from an address in the shipped Axelar list, or, on XRPL EVM, as a mint of XRP from 0x0000000000000000000000000000000000000000; it SHALL ask only the chain's own history host, and at most 50 such reads per command.

#### Scenario: XRPL payment to Axelar
- **WHEN** a trace on `xrp` passes a Payment to rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw whose history entry was read in this run
- **THEN** its memos are taken from that entry and no further request is made for it

#### Scenario: XRPL payment stored before
- **WHEN** a trace on `xrp` passes such a Payment from a history stored before this change
- **THEN** xrplcluster.com is asked for that transaction at most once, and no other host is contacted for it

#### Scenario: Unrelated transactions
- **WHEN** a trace passes transactions none of which touch an Axelar address
- **THEN** no transaction is read again

### Requirement: XRPL EVM Cosmos side through the chain's REST API, keyless
ChainRecon SHALL read the Cosmos-side transactions of an XRPL EVM account, its IBC channels and IBC denoms from cosmos-api.xrplevm.org without any API key, sending only the account's `ethm1…` spelling, channel ids and denom hashes, at most 2 requests a second. An error, a timeout or an error body SHALL be reported naming cosmos-api.xrplevm.org and SHALL NOT be cached, stored or shown as an account without Cosmos-side moves.

#### Scenario: Reading the Cosmos side
- **WHEN** the user runs `chainrecon trace 0x… --chain xrplevm`
- **THEN** cosmos-api.xrplevm.org is asked for transactions of the address's `ethm1…` spelling, no API key is sent, and no host other than those already used for XRPL EVM and prices is contacted

#### Scenario: REST error
- **WHEN** cosmos-api.xrplevm.org answers with an error body or does not answer
- **THEN** the command says the Cosmos side could not be read from cosmos-api.xrplevm.org, `verify` keeps the note naming the `ethm1…` account, and the next run asks again

#### Scenario: Other chains untouched
- **WHEN** an address on any chain other than `xrplevm` is read
- **THEN** cosmos-api.xrplevm.org is not contacted

### Requirement: XRPL EVM block events through the chain's CometBFT RPC, keyless
ChainRecon SHALL search and read XRPL EVM block events from cosmos-rpc.xrplevm.org without any API key, sending only the account's `ethm1…` spelling and block heights, at most 2 requests a second. An error, a timeout or an error body SHALL be reported naming cosmos-rpc.xrplevm.org and SHALL NOT be stored or shown as an account without payouts.

#### Scenario: Reading block events
- **WHEN** the user runs `chainrecon verify 0x1552ff9a8b8edc6017c52cff94845e63e0f5bf39 --chain xrplevm`
- **THEN** cosmos-rpc.xrplevm.org is asked `block_search` for transfers to and from `ethm1z4f0lx5t3mwxq9799nlefpz7v0s0t0eed7w3w8` and `block_results` for the heights found, with no API key

#### Scenario: RPC error
- **WHEN** cosmos-rpc.xrplevm.org answers with an error body or does not answer
- **THEN** the command says the block events could not be read from cosmos-rpc.xrplevm.org, nothing is stored for the failed request, and the next run asks again

#### Scenario: Other chains untouched
- **WHEN** an address on any chain other than `xrplevm` is read
- **THEN** cosmos-rpc.xrplevm.org is not contacted

### Requirement: Axelarscan GMP search, keyless
ChainRecon SHALL look up Axelar transfers at api.axelarscan.io (`gmp/searchGMP`) without any API key, sending only transaction hashes and Axelar message ids it already found in chain data, never an address search, at most 2 requests a second. An error, a timeout or an error body SHALL be reported naming api.axelarscan.io and SHALL NOT be stored or shown as a transfer that did not arrive.

#### Scenario: Looking up a leg
- **WHEN** the user runs `chainrecon trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`
- **THEN** api.axelarscan.io is asked for the transaction 99FA7EA43B40BE50597B6AA2CC022047C48A39E71BB96EFE4F7BF69CDF6B1E24 and the hub transaction it names, with no API key

#### Scenario: Axelarscan error
- **WHEN** api.axelarscan.io answers with an error or does not answer
- **THEN** the leg is shown from chain data as before, a note names api.axelarscan.io, nothing is stored, and the next run asks again

#### Scenario: No Axelar edge
- **WHEN** a trace meets no Axelar address
- **THEN** api.axelarscan.io is not contacted

### Requirement: Blockscout for chains outside Etherscan's free plan
For a chain in ChainRecon's Blockscout table (Optimism), ChainRecon SHALL read EVM data from Blockscout when `ETHERSCAN_API_KEY` is not set or Etherscan answers that the chain needs a paid plan, and SHALL keep using Blockscout for that chain for the rest of the run, saying so once on stderr. It SHALL NOT switch on any other Etherscan failure.

#### Scenario: Optimism with neither key
- **GIVEN** neither `ETHERSCAN_API_KEY` nor `BLOCKSCOUT_API_KEY` is set
- **WHEN** the user runs `chainrecon profile 0x… --chain optimism`
- **THEN** requests go to explorer.optimism.io only and none carries an `apikey` or `chainid` parameter

#### Scenario: Optimism with a Blockscout key
- **GIVEN** `BLOCKSCOUT_API_KEY` is set and `ETHERSCAN_API_KEY` is not
- **WHEN** the user runs `chainrecon trace 0x… --chain optimism`
- **THEN** requests go to api.blockscout.com with `chain_id=10` and the Blockscout key, and explorer.optimism.io and api.etherscan.io are not contacted

#### Scenario: Optimism with a free Etherscan key
- **GIVEN** `ETHERSCAN_API_KEY` is set and Etherscan answers that Optimism needs a paid plan
- **WHEN** the user runs `chainrecon profile 0x… --chain optimism`
- **THEN** that request and every later Optimism request in the run go to Blockscout, and stderr says so once

#### Scenario: Optimism with a paid Etherscan plan
- **GIVEN** Etherscan serves Optimism for the key
- **WHEN** the user traces an Optimism address
- **THEN** no Blockscout host is contacted

#### Scenario: Etherscan outage on Optimism
- **GIVEN** `ETHERSCAN_API_KEY` is set
- **WHEN** Etherscan answers HTTP 502 for an Optimism request
- **THEN** the command reports the Etherscan error and no Blockscout host is contacted

### Requirement: Which Blockscout host is used
When Blockscout is used, ChainRecon SHALL send requests to api.blockscout.com with `BLOCKSCOUT_API_KEY` and the chain's id when that key is set, and otherwise to the chain's public instance (explorer.optimism.io) with no key and no chain id.

#### Scenario: Key set
- **GIVEN** `BLOCKSCOUT_API_KEY` is set
- **WHEN** an Optimism read goes to Blockscout
- **THEN** it goes to api.blockscout.com with `chain_id=10`

### Requirement: The keyless Blockscout limit is reported at once
When the public instance answers HTTP 429 to a request without a key, ChainRecon SHALL NOT retry it and SHALL report an error naming the host, the time until the limit resets when the answer gives it, and that a free `BLOCKSCOUT_API_KEY` lifts the limit. With a key, HTTP 429 SHALL be retried up to four times with backoff before it is reported. Neither SHALL be taken as an empty history.

#### Scenario: Keyless limit reached
- **GIVEN** `BLOCKSCOUT_API_KEY` is not set
- **WHEN** explorer.optimism.io answers HTTP 429 with `x-ratelimit-reset: 1077434`
- **THEN** exactly one request was sent and the error names explorer.optimism.io, says the limit resets in about 18 minutes and mentions `BLOCKSCOUT_API_KEY`

#### Scenario: Keyed limit
- **GIVEN** `BLOCKSCOUT_API_KEY` is set
- **WHEN** api.blockscout.com answers HTTP 429 five times in a row
- **THEN** the command reports a Blockscout error naming api.blockscout.com, without the key

### Requirement: Chains without a keyless explorer say so
When Etherscan answers that a chain outside the Blockscout table needs a paid plan, the error SHALL say that no keyless source is available for that chain.

#### Scenario: Base without a paid plan
- **WHEN** Etherscan answers that Base needs a paid plan
- **THEN** the error says the history needs a paid Etherscan plan and that no keyless source is available for Base, and no other host is contacted

### Requirement: Gnosis only with a key
ChainRecon SHALL read Gnosis (chain id 100) from api.blockscout.com with `chain_id=100` and `BLOCKSCOUT_API_KEY` when that key is set and Etherscan cannot serve Gnosis, and SHALL NOT contact any host for Gnosis history when neither that key nor an Etherscan plan that serves Gnosis is available.

#### Scenario: Gnosis with a Blockscout key
- **GIVEN** `BLOCKSCOUT_API_KEY` is set and `ETHERSCAN_API_KEY` is not
- **WHEN** the user runs `chainrecon profile 0x… --chain gnosis`
- **THEN** requests go to api.blockscout.com with `chain_id=100` and the Blockscout key, and no other history host is contacted

#### Scenario: Gnosis without a usable key
- **GIVEN** `BLOCKSCOUT_API_KEY` is not set and Etherscan answers that Gnosis needs a paid plan
- **WHEN** the user runs `chainrecon trace 0x… --chain gnosis`
- **THEN** the command stops with a message naming `BLOCKSCOUT_API_KEY` and a paid Etherscan plan, and does not show an empty history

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

### Requirement: Chainabuse only on request
api.chainabuse.com SHALL be contacted only by `chainrecon chainabuse` and the web UI's Chainabuse button, only with `CHAINABUSE_KEY`, at most once a second, and SHALL receive only the address or domain asked about and the key.

#### Scenario: No Chainabuse key
- **WHEN** `CHAINABUSE_KEY` is not set and the user runs `chainrecon chainabuse ADDRESS`
- **THEN** the command says the key is missing and no request is sent
