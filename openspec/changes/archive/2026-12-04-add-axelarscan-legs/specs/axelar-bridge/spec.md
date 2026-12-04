## ADDED Requirements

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

## MODIFIED Requirements

### Requirement: Sender named in an ITS arrival
For funds that reach the traced address inside an ITS `execute` transaction on a supported EVM chain, ChainRecon SHALL decode the payload and, when it is an interchain transfer to the traced address, show the source chain and source address; a payload naming another receiver or of an unknown type SHALL NOT name a source. For a payout from Axelar's XRP Ledger account, whose memos name no sender, ChainRecon SHALL name the source chain, sender and source transaction from Axelarscan's record, marked as named by Axelarscan, and offer a trace command when the chain is supported and the address valid on it.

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
