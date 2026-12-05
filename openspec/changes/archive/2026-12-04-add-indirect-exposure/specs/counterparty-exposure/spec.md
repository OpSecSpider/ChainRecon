## ADDED Requirements

### Requirement: Indirect exposure on request
`GET /api/exposure` with `indirect=1` and `hops` from 1 to 3 (default 2) SHALL add, per direction, the value that went through unlabelled counterparties split by the category reached within that many hops, each reached counterparty with its intermediary path and hop count, named as heuristic pro-rata. Without `indirect` the answer SHALL be unchanged. A `hops` outside 1–3 SHALL be rejected with 400 before any request.

#### Scenario: Bad hop count
- **WHEN** `hops=4` is asked
- **THEN** the route answers 400 and makes no request

### Requirement: Indirect walk and sharing
Sent value SHALL be followed through an intermediary's outgoing transfers made at or after it received from the address; received value through its incoming transfers made at or before it paid the address. At each hop the value SHALL be shared pro rata by native value among those transfers. Only unlabelled counterparties SHALL be followed further; a labelled one ends the path.

#### Scenario: Two hops to an exchange
- **GIVEN** the address sent 10 ETH to unlabelled X, X then sent 4 ETH to unlabelled Y and 6 ETH to an exchange, and Y sent 4 ETH to a mixer
- **WHEN** indirect exposure is asked with `hops=2`
- **THEN** sent indirect exposure is exchange 6 ETH at 1 hop and mixer 4 ETH at 2 hops, with paths X and X → Y

### Requirement: Bounds of indirect exposure
Indirect exposure SHALL read at most `CHAINRECON_EXPOSURE_READS` intermediary histories per request (default 25), largest share first, store first, and nothing upstream when offline. A path under 1% of the direction's unlabelled value SHALL stop. An intermediary with a cut read or at least 1 000 transfers SHALL not be crossed.

#### Scenario: Busy intermediary
- **GIVEN** an unlabelled counterparty with 5 000 transfers
- **WHEN** indirect exposure reaches it
- **THEN** its share is unresolved with reason busy and its counterparties are not read

#### Scenario: Offline
- **GIVEN** the store holds the history of one of two unlabelled counterparties
- **WHEN** indirect exposure runs offline
- **THEN** only the stored one is followed and the other's share is unresolved with reason offline

### Requirement: Unresolved indirect value
Value not attributed SHALL be reported as unresolved with its reason: hop limit, read budget, offline, too small, busy address, not seen, loop or read error. Attributed plus unresolved value SHALL equal the direction's unlabelled value.

#### Scenario: Hop limit
- **GIVEN** the address sent 5 ETH to unlabelled X and X sent it on to unlabelled Y
- **WHEN** indirect exposure is asked with `hops=1`
- **THEN** 5 ETH is unresolved with reason hop limit

### Requirement: Exposure command
`chainrecon exposure ADDRESS` SHALL print the direct exposure per direction (category, value, USD when priced, share, transfers, counterparties) and, with `--indirect [--hops N]`, the indirect exposure with unresolved reasons and the method line; `--json` SHALL print the same answer as the route.

#### Scenario: Direct table offline
- **GIVEN** the owner's store with rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk on xrp
- **WHEN** `chainrecon exposure rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk --chain xrp --offline` runs
- **THEN** received shows bridge 103.41 XRP and unlabelled 100.00 XRP
