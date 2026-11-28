## MODIFIED Requirements

### Requirement: Midgard failures are said
When THORChain's Midgard cannot be reached or answers an error, each affected swap SHALL say it was not looked up with the error, with no secret from `CHAINRECON_MIDGARD_URL` in it, and no further request to that Midgard SHALL be made in that command. A failure SHALL NOT be shown as "no swap" and SHALL NOT be treated as "no record".

#### Scenario: Gateway down
- **WHEN** Midgard answers HTTP 503 three times during a trace
- **THEN** the THORChain lines say "not looked up (Midgard: 503)" and the rest of the trace is shown
- **AND** a Bitcoin memo transaction is not asked of MAYAChain's Midgard because of that failure

#### Scenario: No record in THORChain's Midgard
- **GIVEN** a Bitcoin payout carries an `OUT:` memo written by MAYAChain, which uses the same memos
- **WHEN** THORChain's Midgard answers with no action for its hash
- **THEN** MAYAChain's Midgard is asked about the same hash and nothing is stored from THORChain's empty answer
