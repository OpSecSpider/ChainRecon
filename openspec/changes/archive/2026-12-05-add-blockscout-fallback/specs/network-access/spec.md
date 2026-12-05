## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: API keys go only to their own service
Each API key SHALL be sent only to the service that issued it: `ETHERSCAN_API_KEY` to api.etherscan.io, `BLOCKSCOUT_API_KEY` to api.blockscout.com, `TRONGRID_API_KEY` to api.trongrid.io, `TONCENTER_API_KEY` to toncenter.com, `TONAPI_KEY` to tonapi.io, `TRONSCAN_API_KEY` to apilist.tronscanapi.com, and the Telegram bot token to api.telegram.org. Keys SHALL NOT appear in cache keys or in case files written by `chainrecon case`.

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
