## MODIFIED Requirements

### Requirement: Known hosts only
ChainRecon SHALL contact only the hosts listed in `openspec/docs/architecture.md` ("Chains and their sources"): during analysis the chain APIs, price APIs, explorer-tag services, the freeze-check RPC, gateway.liquify.com and midgard.mayachain.info (Midgard), chainflip-swap.chainflip.io, xrplcluster.com (XRP Ledger); other hosts only on the commands that need them. `CHAINRECON_SOLANA_RPC`, `CHAINRECON_ETH_RPC`, `CHAINRECON_MIDGARD_URL`, `CHAINRECON_MAYA_MIDGARD_URL`, `CHAINRECON_CHAINFLIP_URL` and `CHAINRECON_XRPL_URL` SHALL replace their default.

#### Scenario: Label lists only on request
- **WHEN** the user runs any command other than `update-labels`
- **THEN** raw.githubusercontent.com, okx.com and data.opensanctions.org are not contacted

#### Scenario: Tracing a Bitcoin address
- **WHEN** the user runs `chainrecon trace bc1q… --chain btc` on an address with no THORChain, MAYAChain or Chainflip transaction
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

#### Scenario: MAYAChain swap in a trace
- **WHEN** a trace passes a deposit to MAYAChain's Ethereum router
- **THEN** midgard.mayachain.info is asked about that transaction hash only and gateway.liquify.com is not asked

#### Scenario: Own Midgard
- **WHEN** `CHAINRECON_MIDGARD_URL` or `CHAINRECON_MAYA_MIDGARD_URL` is set
- **THEN** that protocol's Midgard requests go to that URL instead of its default host

#### Scenario: Chainflip swap in a trace
- **WHEN** a trace passes a transfer to Chainflip's Ethereum Vault
- **THEN** chainflip-swap.chainflip.io is asked about that transaction hash only

#### Scenario: Own Chainflip endpoint
- **WHEN** `CHAINRECON_CHAINFLIP_URL` is set
- **THEN** Chainflip status requests go to that URL instead of chainflip-swap.chainflip.io

#### Scenario: Tracing an XRP address
- **WHEN** the user runs `chainrecon trace r… --chain xrp` on an address with no THORChain transaction
- **THEN** history comes from xrplcluster.com and prices from api.coingecko.com, and no other host is contacted

#### Scenario: Own XRP Ledger server
- **WHEN** `CHAINRECON_XRPL_URL` is set
- **THEN** XRP Ledger requests go to that URL instead of xrplcluster.com, and its path and query never appear in error text
