## MODIFIED Requirements

### Requirement: Known hosts only
ChainRecon SHALL contact only the hosts listed in `openspec/docs/architecture.md` ("Chains and their sources"): the chain APIs, api.coingecko.com (native prices), coins.llama.fi (token prices), the explorer-tag services and the freeze-check RPC during analysis, gateway.liquify.com (THORChain's Midgard, only for recognised THORChain transactions and the `thorchain` command), and raw.githubusercontent.com, okx.com, data.opensanctions.org and api.telegram.org only on the commands that need them. A host set in `CHAINRECON_SOLANA_RPC`, `CHAINRECON_ETH_RPC` or `CHAINRECON_MIDGARD_URL` SHALL replace the default for that purpose.

#### Scenario: Label lists only on request
- **WHEN** the user runs any command other than `update-labels`
- **THEN** raw.githubusercontent.com, okx.com and data.opensanctions.org are not contacted

#### Scenario: Tracing a Bitcoin address
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc` on an address with no THORChain transaction
- **THEN** history comes from mempool.space and prices from api.coingecko.com, and no other host is contacted

#### Scenario: Token prices
- **WHEN** the user runs `chainrecon tokens 0x… --chain eth` online
- **THEN** token prices are asked from coins.llama.fi with `ethereum:{contract}` pairs only, and neither the address nor any key is sent there

#### Scenario: Own Solana endpoint
- **WHEN** `CHAINRECON_SOLANA_RPC` is set
- **THEN** Solana requests go to that URL instead of api.mainnet-beta.solana.com

#### Scenario: THORChain swap in a trace
- **WHEN** a trace passes a transaction recognised as a THORChain deposit
- **THEN** gateway.liquify.com is asked about that transaction hash only

#### Scenario: Own Midgard
- **WHEN** `CHAINRECON_MIDGARD_URL` is set
- **THEN** Midgard requests go to that URL instead of gateway.liquify.com
