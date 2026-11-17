# Spec Delta

## ADDED Requirements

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
