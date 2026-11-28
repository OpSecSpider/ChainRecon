## ADDED Requirements

### Requirement: Keyless explorer for chains outside Etherscan's free plan
For a chain in ChainRecon's Blockscout table (Optimism: explorer.optimism.io), ChainRecon SHALL read EVM data from that instance's Etherscan-compatible API when `ETHERSCAN_API_KEY` is not set or Etherscan answers that the chain needs a paid plan, and SHALL keep using it for that chain for the rest of the run, saying so once on stderr. It SHALL NOT send an API key or `chainid` there, and SHALL NOT switch on any other Etherscan failure.

#### Scenario: Optimism without a key
- **GIVEN** `ETHERSCAN_API_KEY` is not set
- **WHEN** the user runs `chainrecon trace 0x… --chain optimism`
- **THEN** history comes from explorer.optimism.io, api.etherscan.io is not contacted and no request carries an `apikey` parameter

#### Scenario: Optimism with a free Etherscan key
- **GIVEN** `ETHERSCAN_API_KEY` is set and Etherscan answers that Optimism needs a paid plan
- **WHEN** the user runs `chainrecon profile 0x… --chain optimism`
- **THEN** that request and every later Optimism request in the run go to explorer.optimism.io, and stderr says so once

#### Scenario: Optimism with a paid Etherscan plan
- **GIVEN** Etherscan serves Optimism for the key
- **WHEN** the user traces an Optimism address
- **THEN** explorer.optimism.io is not contacted

#### Scenario: Etherscan outage on Optimism
- **GIVEN** `ETHERSCAN_API_KEY` is set
- **WHEN** Etherscan answers HTTP 502 for an Optimism request
- **THEN** the command reports the Etherscan error and explorer.optimism.io is not contacted

#### Scenario: Blockscout rate limit
- **WHEN** explorer.optimism.io answers HTTP 429 five times in a row
- **THEN** the command reports a Blockscout error naming explorer.optimism.io, and the history is not taken as empty

### Requirement: Chains without a keyless explorer say so
When Etherscan answers that a chain outside the Blockscout table needs a paid plan, the error SHALL say that no keyless source is available for that chain.

#### Scenario: Base without a paid plan
- **WHEN** Etherscan answers that Base needs a paid plan
- **THEN** the error says the history needs a paid Etherscan plan and that no keyless source is available for Base, and no other host is contacted

## MODIFIED Requirements

### Requirement: API keys go only to their own service
Each API key SHALL be sent only to the service that issued it: `ETHERSCAN_API_KEY` to api.etherscan.io, `TRONGRID_API_KEY` to api.trongrid.io, `TONCENTER_API_KEY` to toncenter.com, `TONAPI_KEY` to tonapi.io, `TRONSCAN_API_KEY` to apilist.tronscanapi.com, and the Telegram bot token to api.telegram.org. Keys SHALL NOT appear in cache keys or in case files written by `chainrecon case`.

#### Scenario: Cached Etherscan answer
- **WHEN** an Etherscan response is stored in `cache.sqlite`
- **THEN** its cache key holds the chain and query parameters without the API key

#### Scenario: Missing Etherscan key
- **WHEN** an EVM chain without a keyless explorer (eth, bsc, polygon, arbitrum, base) is queried without `ETHERSCAN_API_KEY`
- **THEN** the command stops with a message explaining where to get a free key, and no request is sent

#### Scenario: The Etherscan key is not sent to Blockscout
- **GIVEN** `ETHERSCAN_API_KEY` is set and Optimism is read from explorer.optimism.io
- **WHEN** any request goes to explorer.optimism.io
- **THEN** it carries no `apikey` parameter and no part of the key
