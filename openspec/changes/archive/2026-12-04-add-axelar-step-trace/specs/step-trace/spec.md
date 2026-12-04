## ADDED Requirements

### Requirement: Axelar legs in the transfer listing
`/api/transfers` SHALL add to each row with an Axelar counterparty a field `axelar`: `state` (`found`, `none` or `unread`), the leg as `trace` names it, Axelarscan's stored line, and `follow` entries (chain, address, direction, source). It SHALL come from the store only, with no Axelar or Axelarscan request. The counterparty, label and type SHALL stay as before; the panel SHALL show both lines under the counterparty, escaped.

#### Scenario: Payment to Axelar already traced
- **GIVEN** `chainrecon trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp` ran online after add-axelarscan-legs
- **WHEN** the page lists the transfers of rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum on xrp
- **THEN** the row of 99FA7EA43B40BE50597B6AA2CC022047C48A39E71BB96EFE4F7BF69CDF6B1E24 shows 12 XRP to 0xd2f641d990a132f5c20a0beacdd989c4a7030e14 on XRPL EVM and that Axelarscan shows it arrived, 11.8 XRP
- **AND** no request is made to the XRP Ledger or api.axelarscan.io

#### Scenario: Gas refund
- **WHEN** a listed row comes from the Axelar Gas Service and its transaction holds no Axelar transfer
- **THEN** its `axelar.state` is `none` and no lookup is offered

### Requirement: Axelar leg looked up on request
An `unread` row SHALL offer *Look up*, and the panel *Look up this page* (at most 50 rows per press, count and time named first). Both SHALL use `GET /api/axelar?address&chain&tx`, which SHALL answer with the same `axelar` field after at most one chain read and three Axelarscan requests, store what it found, and use only the store when offline.

#### Scenario: Looking up one payout
- **GIVEN** a payout row of rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk from rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw with nothing stored
- **WHEN** the user presses *Look up* on it
- **THEN** the row shows the payout and the sender Axelarscan names, and a second listing shows them without a request

### Requirement: Axelar lookup route checks its input
Before any upstream request, `/api/axelar` SHALL refuse with 400 a chain other than `xrp` or `xrplevm`, a malformed hash, or a transaction not in the address's stored history with an Axelar counterparty.

#### Scenario: A transaction the address never made
- **WHEN** the page requests `/api/axelar` for rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk with a hash not in its stored history
- **THEN** the response is 400 and nothing is requested upstream

### Requirement: Continue on the other chain
A `follow` entry whose chain ChainRecon reads and whose address is valid there SHALL be shown as a link that fills in a step-by-step investigation of that address, chain and direction in a new tab and does not start it. An entry on a chain ChainRecon does not read SHALL be named without a link.

#### Scenario: From the XRP Ledger to XRPL EVM
- **WHEN** the user clicks the continue link of the 99FA7EA4…1E24 row
- **THEN** a new tab opens with 0xd2f641d990a132f5c20a0beacdd989c4a7030e14, chain xrplevm and *Step by step* filled in
- **AND** no request is made until the user presses Investigate
