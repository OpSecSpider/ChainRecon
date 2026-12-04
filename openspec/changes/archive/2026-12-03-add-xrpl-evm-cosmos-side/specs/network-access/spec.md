## ADDED Requirements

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
