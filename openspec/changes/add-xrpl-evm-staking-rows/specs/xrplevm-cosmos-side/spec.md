## MODIFIED Requirements

### Requirement: Cosmos-side moves join the XRPL EVM history
For an XRPL EVM address ChainRecon SHALL read the Cosmos transactions sent by or paying its `ethm1…` spelling and SHALL add bank sends, IBC transfers out and in, IBC refunds, the fees of transactions it signed, and the coin transfers made by staking, distribution and governance messages to or from the address, to the address's history as rows marked as Cosmos-side, before dedupe, dust and pricing. Transactions made only of EVM messages, of any `MsgEthereumTx` type, SHALL be skipped, because the explorer already lists them. Moves whose payout comes without a transaction (undelegations of the native coin, governance deposits) SHALL be named in a note with their count and amount.

#### Scenario: Balance explained
- **WHEN** the user runs `chainrecon verify 0xD2F641d990a132f5c20a0beacdd989c4a7030e14 --chain xrplevm`
- **THEN** the history holds the two Axelar arrivals of 4.29995 and 11.8 XRP, two IBC transfers out of 4.23495 and 11.737 XRP and two fees of 0.063 XRP, and the sum matches the chain's balance without the note to look up the `ethm1…` account

#### Scenario: EVM transactions not doubled
- **WHEN** the Cosmos query returns a transaction whose only message is `/cosmos.evm.vm.v1.MsgEthereumTx` or `/ethermint.evm.v1.MsgEthereumTx`
- **THEN** it gives no row

#### Scenario: Bank send followed
- **WHEN** the traced address sent XRP with `MsgSend` to another `ethm1…` account
- **THEN** the trace shows a transfer to that account's 0x spelling and can follow it like any other transfer

#### Scenario: Staking rewards counted
- **WHEN** the user runs `chainrecon verify 0xD255ffeB30202A0049D65Ef4783c64675b65F3AF --chain xrplevm`
- **THEN** the history holds reward rows from the distribution module summing to 188.09751842 XRP, the EVM arrival of 4.95802725 XRP once, and the sum matches the chain's balance of 9.96 XRP without a note on staking moves

#### Scenario: Votes move nothing
- **WHEN** the address signed a governance vote
- **THEN** only its fee is a row and no staking note is given

#### Scenario: Staking not counted
- **WHEN** the address delegated XRP to a validator and later undelegated it
- **THEN** the delegation is a row to the bonded pool, and the history says the payout at maturity is not counted, with the number of such undelegations and their amount
