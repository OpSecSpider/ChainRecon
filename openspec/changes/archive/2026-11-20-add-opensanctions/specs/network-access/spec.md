## MODIFIED Requirements

### Requirement: Known hosts only
ChainRecon SHALL contact only the hosts listed in `openspec/docs/architecture.md` ("Chains and their sources"): the chain APIs, api.coingecko.com, the explorer-tag services and the freeze-check RPC during analysis, and raw.githubusercontent.com, okx.com, data.opensanctions.org and api.telegram.org only on the commands that need them. data.opensanctions.org SHALL be contacted only by `update-labels --opensanctions`, and only with GET requests for public dataset files; no address, key or user data SHALL be sent to it. A host set in `CHAINRECON_SOLANA_RPC` or `CHAINRECON_ETH_RPC` SHALL replace the default for that purpose.

#### Scenario: Label lists only on request
- **WHEN** the user runs any command other than `update-labels`
- **THEN** raw.githubusercontent.com, okx.com and data.opensanctions.org are not contacted

#### Scenario: OpenSanctions only with its flag
- **WHEN** the user runs `chainrecon update-labels` without `--opensanctions`
- **THEN** data.opensanctions.org is not contacted

#### Scenario: Tracing a Bitcoin address
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc`
- **THEN** history comes from mempool.space and prices from api.coingecko.com, and no other host is contacted

#### Scenario: Own Solana endpoint
- **WHEN** `CHAINRECON_SOLANA_RPC` is set
- **THEN** Solana requests go to that URL instead of api.mainnet-beta.solana.com
