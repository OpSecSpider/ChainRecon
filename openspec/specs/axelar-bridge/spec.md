# axelar-bridge Specification

## Purpose
An Axelar transfer moves funds between the XRP Ledger, XRPL EVM and other chains, and the sender names the receiver in the source transaction itself (XRP Ledger memos, the Interchain Token Service call), while the arrival carries Axelar's message naming the sender. ChainRecon labels Axelar's addresses from Axelar's own deployment list, recognises its transactions from chain data, and shows the other side as a link named by the sender — not a heuristic and not a label — so a trail that crosses chains through Axelar can be continued there, with only transactions that touch Axelar read again.

## Requirements

### Requirement: Axelar addresses labelled from Axelar's own list
ChainRecon SHALL ship Axelar's Gateway, Interchain Token Service and Gas Service addresses for every supported chain that Axelar's deployment list (axelar-contract-deployments `mainnet.json`) names, and Axelar's XRP Ledger account, as `bridge` labels with that list as their source and its fetch date.

#### Scenario: ITS on XRPL EVM
- **WHEN** the user runs `chainrecon labels why 0xB5FB4BE02232B1bBA4dC8f81dc24C26980dE9e3C`
- **THEN** it is shown as a bridge, "Axelar ITS", with Axelar's deployment list as the source

#### Scenario: Axelar on the XRP Ledger
- **WHEN** a trace on `xrp` reaches rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw
- **THEN** the counterparty is shown as the Axelar bridge, not as an unknown account

### Requirement: Receiver named in an XRP Ledger payment to Axelar
For a Payment from the traced account to Axelar's XRP Ledger account, ChainRecon SHALL read the memos (from the history entry when it was read in the run, else from the transaction read once) and, when `type` is `interchain_transfer`, show the destination chain and address they name, the amount sent, the `gas_fee_amount` and the amount left for the receiver, as a link named by the sender, and offer a trace command when the chain is supported and the address valid on it.

#### Scenario: XRP to XRPL EVM
- **GIVEN** rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum paid 12 XRP to rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw with memos `type=interchain_transfer`, `destination_chain=xrpl-evm`, `destination_address=d2f641d990a132f5c20a0beacdd989c4a7030e14`, `gas_fee_amount=200000`
- **WHEN** the user runs `chainrecon trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`
- **THEN** the edge to Axelar shows 12 XRP sent to 0xd2f641d990a132f5c20a0beacdd989c4a7030e14 on XRPL EVM, a fee of 0.2 XRP, 11.8 XRP expected there, and the command `chainrecon trace 0xd2f641d990a132f5c20a0beacdd989c4a7030e14 --chain xrplevm`

#### Scenario: Not a transfer
- **GIVEN** a Payment to Axelar's account whose `type` memo is not `interchain_transfer`
- **WHEN** the sender is traced
- **THEN** the line says it is an Axelar message, not a transfer, and offers no trace command

#### Scenario: Destination on an unsupported chain
- **GIVEN** the memos name a destination chain ChainRecon does not read
- **WHEN** the sender is traced
- **THEN** the chain and address are shown and no trace command is offered

### Requirement: Receiver named in an ITS transfer call
For a transaction from the traced address to Axelar's ITS contract on a supported EVM chain, ChainRecon SHALL read the transaction's input and, when it is `interchainTransfer`, show the destination chain and address, the token and amount, as a link named by the sender, and offer a trace command when the chain is supported and the address valid on it.

#### Scenario: XRPL EVM to the XRP Ledger
- **GIVEN** 0x16A4E49030E2D07D1D58590533651b761841f316 called `interchainTransfer` on 0xB5FB4BE02232B1bBA4dC8f81dc24C26980dE9e3C with destination chain `xrpl`, destination address `rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk` and XRP's token id
- **WHEN** the user runs `chainrecon trace 0x16A4E49030E2D07D1D58590533651b761841f316 --chain xrplevm`
- **THEN** the edge to Axelar shows the XRP amount sent to rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on the XRP Ledger and the command `chainrecon trace rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk --chain xrp`

#### Scenario: Other calls to ITS
- **GIVEN** a transaction to the ITS contract whose input is not `interchainTransfer`
- **WHEN** the sender is traced
- **THEN** the edge is shown as a bridge edge without a named receiver

### Requirement: Sender named in an ITS arrival
For funds reaching the traced address in an ITS `execute` on a supported EVM chain, ChainRecon SHALL decode the payload and, for an interchain transfer to that address, show the source chain and address; another receiver or an unknown type SHALL NOT name a source. For a payout from Axelar's XRP Ledger account, the source chain, sender and transaction SHALL come from Axelarscan, marked as such, with a trace command when the chain is supported and the address valid.

#### Scenario: XRP arriving on XRPL EVM
- **GIVEN** 0xD2F641d990A132F5c20a0beaCdD989C4a7030e14 received 11.8 XRP in ITS `execute` 0x589ca535ba3bdcffb34c6911ca83563240095af7461516f22b16c7ebc2302430 whose payload names source chain `xrpl` and source address rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum
- **WHEN** the user runs `chainrecon trace 0xD2F641d990A132F5c20a0beaCdD989C4a7030e14 --chain xrplevm --direction in`
- **THEN** the inflow from Axelar shows 11.8 XRP sent by rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum on the XRP Ledger and the command `chainrecon trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp --direction in`

#### Scenario: Payout on the XRP Ledger
- **GIVEN** rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk received 0.001 XRP from rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw in F3D340FFE31CB313C32205EB3B08E0E67B28D4C77B6D8A32699EE077BE6A03D0
- **WHEN** the user runs `chainrecon trace rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk --chain xrp --direction in`
- **THEN** the inflow is shown as an Axelar payout sent by 0x16a4e49030e2d07d1d58590533651b761841f316 on XRPL EVM in 0x030250e8a0290b232661d413cd10594cabe0b0f8f915f231a593b43ef7f461b2, named by Axelarscan, with the command `chainrecon trace 0x16a4e49030e2d07d1d58590533651b761841f316 --chain xrplevm --direction in`

#### Scenario: Payout not found on Axelarscan
- **GIVEN** Axelarscan has no message for a payout from Axelar's XRP Ledger account, or cannot be reached
- **WHEN** the receiver is traced with `--direction in`
- **THEN** the inflow is shown as an Axelar payout with its message id, and the line says the XRP Ledger does not name the sender and Axelarscan did not either

### Requirement: Repeated Axelar transfers are one line
Axelar legs on one edge that go to (or come from) the same address on the same chain in the same token SHALL be shown as one line with their number and summed amounts and fees.

#### Scenario: A bot bridging many times
- **GIVEN** an XRPL EVM address sent 50 `interchainTransfer` calls of 0.001 XRP each to rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on the XRP Ledger
- **WHEN** the address is traced
- **THEN** one line says Axelar, 50 transfers, 0.05 XRP, with the summed gas, to that account, and one trace command

### Requirement: Cosmos-side moves on XRPL EVM are named
On XRPL EVM, when `verify` finds that the net of the read transfers differs from the balance, it SHALL say that the account also moves coins on the chain's Cosmos side, which the EVM explorer does not list, and name the account's `ethm1…` address and where to look it up.

#### Scenario: Bridged in, sent on by IBC
- **GIVEN** 0xD2F641d990A132F5c20a0beaCdD989C4a7030e14 received 16.09995 XRP through Axelar and sent it on by IBC transfers, and the chain reports 0.002 XRP
- **WHEN** the user runs `chainrecon verify 0xD2F641d990A132F5c20a0beaCdD989C4a7030e14 --chain xrplevm`
- **THEN** the check fails and a note names ethm16tmyrkvs5ye0tss2p04vmkvfcjnsxrs5t0ugmz and governance.xrplevm.org

### Requirement: Axelar links are stored, capped and kept apart from heuristics
Axelar legs SHALL be shown as links named by the sender (or by the protocol's payload for arrivals), never as heuristics or labels; each read SHALL be stored and reused under `--offline`; at most 50 Axelar reads SHALL be made per command, and a leg beyond the cap SHALL be shown as not looked up.

#### Scenario: Offline
- **GIVEN** rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum was traced online after this change
- **WHEN** the user runs `chainrecon --offline trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`
- **THEN** the Axelar leg to XRPL EVM is shown from stored data

#### Scenario: Cap reached
- **GIVEN** a trace meets 60 Axelar transactions
- **WHEN** it runs online
- **THEN** 50 are read and the other 10 are shown as not looked up (cap), saying that a new run reads the next ones

#### Scenario: Untrusted memo text
- **GIVEN** a memo's `destination_address` is not a valid address on the named chain
- **WHEN** the sender is traced
- **THEN** the text is shown cut to 120 characters and no trace command is offered

### Requirement: Axelarscan's record of both legs
For every Axelar leg shown on an edge, ChainRecon SHALL ask Axelarscan for the messages of that transaction, follow the hop through the Axelar hub (at most 3 requests per leg), and show under the leg what Axelar's record says: arrived (destination chain, transaction and amount), failed, or still on its way (with the raw status); for an arrival, the source chain, sender and transaction. The record SHALL be shown as Axelarscan's (Axelar's indexer), as a `link` with no label and no risk.

#### Scenario: XRP Ledger payment arrived on XRPL EVM
- **GIVEN** rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum paid 12 XRP to rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw in 99FA7EA43B40BE50597B6AA2CC022047C48A39E71BB96EFE4F7BF69CDF6B1E24 with memos naming 0xd2f641d990a132f5c20a0beacdd989c4a7030e14 on XRPL EVM
- **WHEN** the user runs `chainrecon trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`
- **THEN** under the Axelar leg a line says Axelarscan shows it arrived on XRPL EVM in 0x589ca535ba3bdcffb34c6911ca83563240095af7461516f22b16c7ebc2302430, 11.8 XRP

#### Scenario: Still on its way
- **GIVEN** Axelarscan's last message for a leg has a status other than received or failed
- **WHEN** the sender is traced
- **THEN** the line says the transfer is still on its way with that status, and a run more than an hour later asks again

### Requirement: Chain data wins over Axelarscan
Where Axelarscan names another receiver or amount than the chain data, ChainRecon SHALL show both and name the mismatch, and the trace command SHALL stay the one from chain data. A leg with no answer SHALL be shown as "not found on Axelarscan", never as "did not arrive".

#### Scenario: Receiver differs
- **GIVEN** Axelarscan names a different destination address than the memos of the source transaction
- **WHEN** the sender is traced
- **THEN** both addresses are shown, the mismatch is named, and the trace command uses the address from the memos

#### Scenario: No answer
- **GIVEN** Axelarscan returns no message for a leg's transaction
- **WHEN** the sender is traced
- **THEN** the line says the leg was not found on Axelarscan and the chain-data leg and its trace command are shown as before

### Requirement: Axelarscan lookups stored, capped and offline
Every final Axelarscan answer (arrived, failed) SHALL be stored and reused, including under `--offline`; an answer still on its way SHALL be asked again when older than an hour; a request error SHALL NOT be stored. At most 50 legs SHALL be looked up on Axelarscan per command, separately from the cap on chain reads, newest first within a group; a group of repeated legs SHALL say how many of them Axelarscan confirmed, and legs beyond the cap SHALL be shown as not looked up (cap).

#### Scenario: Offline
- **GIVEN** rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum was traced online after this change
- **WHEN** the user runs `chainrecon --offline trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`
- **THEN** the Axelarscan line is shown from stored data and api.axelarscan.io is not contacted

#### Scenario: A bot bridging many times
- **GIVEN** an address sent 60 Axelar transfers to the same receiver
- **WHEN** it is traced online
- **THEN** the grouped line says 50 of 60 were looked up on Axelarscan, how many arrived, and that a new run looks up the rest

### Requirement: Axelar legs on the page's arrows
In `/api/trace`, an arrow into or from an Axelar address SHALL carry the lines `trace` prints under that edge (grouped legs, Axelarscan's record, continue commands as links), taken from the store only; legs not stored SHALL be named as not read yet, with where to look them up. The arrow's tooltip SHALL show the first line, and clicking it SHALL list all lines in the panel instead of opening the explorer.

#### Scenario: Auto trace of a sender
- **GIVEN** 0x16A4E49030E2D07D1D58590533651b761841f316 sent 0.001 XRP through Axelar ITS to rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on the XRP Ledger in 0x030250e8…61b2, and a `chainrecon trace` or *Look up* stored that leg
- **WHEN** the page runs *Auto trace* on it on xrplevm and the user clicks the arrow to Axelar ITS
- **THEN** the panel names rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on the XRP Ledger and that Axelarscan shows the transfer arrived in F3D340FF…03D0
- **AND** offers a link that fills in an investigation of rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on xrp

#### Scenario: Legs not stored yet
- **GIVEN** an address whose Axelar legs were never read
- **WHEN** the page runs *Auto trace* on it
- **THEN** no transaction is read for Axelar and api.axelarscan.io is not asked
- **AND** the arrow says the legs were not read yet and that *Look up* in the Transfers tab or `chainrecon trace` reads them

### Requirement: Axelar caps per web request
`chainrecon serve` SHALL reset the Axelar read cap, the Axelarscan lookup cap and the THORChain/Chainflip lookup cap at the start of every API request, as the CLI does per command.

#### Scenario: Many traces on one server
- **GIVEN** a `/api/trace` request used all 50 Axelar reads
- **WHEN** the next `/api/trace` request is made to the same server
- **THEN** it may make up to 50 Axelar reads again
