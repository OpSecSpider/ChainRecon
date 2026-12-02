## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: API keys go only to their own service
Each API key SHALL be sent only to the service that issued it: `ETHERSCAN_API_KEY` to api.etherscan.io, `TRONGRID_API_KEY` to api.trongrid.io, `TONCENTER_API_KEY` to toncenter.com, `TONAPI_KEY` to tonapi.io, `TRONSCAN_API_KEY` to apilist.tronscanapi.com, and the Telegram bot token to api.telegram.org. Keys SHALL NOT appear in cache keys or in case files written by `chainrecon case`.

#### Scenario: Cached Etherscan answer
- **WHEN** an Etherscan response is stored in `cache.sqlite`
- **THEN** its cache key holds the chain and query parameters without the API key

#### Scenario: Missing Etherscan key
- **WHEN** a chain read through Etherscan is queried without `ETHERSCAN_API_KEY`
- **THEN** the command stops with a message explaining where to get a free key, and no request is sent

#### Scenario: Etherscan key and Avalanche
- **WHEN** `ETHERSCAN_API_KEY` is set and an Avalanche address is read
- **THEN** the request to api.routescan.io carries no `apikey`
