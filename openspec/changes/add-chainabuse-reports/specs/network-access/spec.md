## ADDED Requirements

### Requirement: Chainabuse only on request
api.chainabuse.com SHALL be contacted only by `chainrecon chainabuse` and the web UI's Chainabuse button, only with `CHAINABUSE_KEY`, at most once a second, and SHALL receive only the address or domain asked about and the key.

#### Scenario: No Chainabuse key
- **WHEN** `CHAINABUSE_KEY` is not set and the user runs `chainrecon chainabuse ADDRESS`
- **THEN** the command says the key is missing and no request is sent

## MODIFIED Requirements

### Requirement: API keys go only to their own service
Each API key SHALL be sent only to the service that issued it: `ETHERSCAN_API_KEY` to api.etherscan.io, `TRONGRID_API_KEY` to api.trongrid.io, `TONCENTER_API_KEY` to toncenter.com, `TONAPI_KEY` to tonapi.io, `TRONSCAN_API_KEY` to apilist.tronscanapi.com, `CHAINABUSE_KEY` to api.chainabuse.com, and the Telegram bot token to api.telegram.org. Keys SHALL NOT appear in cache keys or in case files written by `chainrecon case`.

#### Scenario: Cached Etherscan answer
- **WHEN** an Etherscan response is stored in `cache.sqlite`
- **THEN** its cache key holds the chain and query parameters without the API key

#### Scenario: Missing Etherscan key
- **WHEN** a chain read through Etherscan is queried without `ETHERSCAN_API_KEY`
- **THEN** the command stops with a message explaining where to get a free key, and no request is sent

#### Scenario: Etherscan key and Avalanche
- **WHEN** `ETHERSCAN_API_KEY` is set and an Avalanche address is read
- **THEN** the request to api.routescan.io carries no `apikey`

#### Scenario: Chainabuse key
- **WHEN** `chainrecon chainabuse ADDRESS` sends a request
- **THEN** the key goes only to api.chainabuse.com in the Basic authorization header and is not written to `chainabuse.sqlite`
