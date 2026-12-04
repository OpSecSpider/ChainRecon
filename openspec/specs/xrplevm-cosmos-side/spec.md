# xrplevm-cosmos-side Specification

## Purpose
XRPL EVM is a Cosmos EVM chain: one key also moves XRP through Cosmos messages (bank sends, IBC transfers) that the EVM explorer does not list. This capability reads those moves from the chain's Cosmos REST API, adds them to the address's XRPL EVM history, shows IBC transfers as cross-chain links named by the transfer event, labels IBC escrow accounts, and keeps the reads for offline use.

## Requirements

### Requirement: Cosmos-side moves join the XRPL EVM history
For an XRPL EVM address ChainRecon SHALL read the Cosmos transactions sent by or paying its `ethm1…` spelling and SHALL add its bank sends, IBC transfers and refunds, fees, and staking, distribution and governance coin transfers to its history as Cosmos-side rows. Transactions made only of `MsgEthereumTx` messages of any version SHALL be skipped. Moves paid out without a transaction (native undelegations, governance deposits) SHALL be named in a note with their count and amount.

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

### Requirement: IBC transfers shown as cross-chain legs
ChainRecon SHALL show an IBC transfer out or in as a cross-chain leg naming the amount, the fee, the channel, the counterparty chain id read from the channel's client state, and the receiver or sender as written in the transfer event, marked as a link named by the transfer event. It SHALL say that the other chain is not read by ChainRecon and SHALL NOT offer a follow command for it. Event text SHALL be shown only when it has the form of a bech32 address, cut to 120 characters.

#### Scenario: IBC to Osmosis
- **WHEN** the user traces 0xD2F641d990a132f5c20a0beacdd989c4a7030e14 on `xrplevm`
- **THEN** the trace shows two IBC legs over channel-3 to Osmosis (osmosis-1) to osmo102vq2rxm6qk57m3dvndfpckq8lnyyhrzrgw7pl, with no `chainrecon trace` command for that receiver

#### Scenario: IBC arrival
- **WHEN** a traced address received XRP by IBC from an `osmo1…` account
- **THEN** the trace shows the arrival from that account on osmosis-1 with the amount

#### Scenario: Unreadable event text
- **WHEN** an IBC receiver in an event is not a bech32 address
- **THEN** the leg says the receiver is unreadable and shows no address

### Requirement: IBC escrow accounts labelled
ChainRecon SHALL label the escrow account of each open IBC transfer channel on XRPL EVM as an IBC escrow naming the channel and the counterparty chain id, derived from the channel name as ICS-20 defines it.

#### Scenario: Escrow of channel-3
- **WHEN** the user runs `chainrecon labels why ethm1krtrt5dvhnw5j46ljgah7q5f9pm3vvakcd053p` or its 0x spelling on `xrplevm`
- **THEN** it is shown as "IBC escrow (channel-3 → osmosis-1)" with the method "derived from the channel name (ICS-20)"

### Requirement: Other IBC tokens listed unpriced
ChainRecon SHALL list IBC denoms other than XRP that the address received or sent as tokens named by their base denom and channel path, without a price, and SHALL treat XRP returning over IBC as native XRP.

#### Scenario: ATOM received
- **WHEN** an address received an `ibc/…` denom whose trace is `uatom` over channel-2
- **THEN** `tokens` lists it as `uatom` (IBC, channel-2) with the raw amount and no USD value

### Requirement: Cosmos-side reads stored and used offline
ChainRecon SHALL store the parsed Cosmos-side transactions per address, read only newer pages on a later run, use the stored rows under `--offline`, and read at most 10 pages of 100 transactions per query per address and command, saying when older moves were not read.

#### Scenario: Offline
- **WHEN** an XRPL EVM address was traced before and the user runs the same trace with `--offline`
- **THEN** the Cosmos-side rows come from the store and cosmos-api.xrplevm.org is not contacted

#### Scenario: Cap
- **WHEN** an address has more than 1,000 Cosmos transactions sent by it
- **THEN** the newest 1,000 are read and the output says older Cosmos-side moves were not read (cap)
