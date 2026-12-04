## ADDED Requirements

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
