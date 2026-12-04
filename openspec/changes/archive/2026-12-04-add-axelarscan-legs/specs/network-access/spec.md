## ADDED Requirements

### Requirement: Axelarscan GMP search, keyless
ChainRecon SHALL look up Axelar transfers at api.axelarscan.io (`gmp/searchGMP`) without any API key, sending only transaction hashes and Axelar message ids it already found in chain data, never an address search, at most 2 requests a second. An error, a timeout or an error body SHALL be reported naming api.axelarscan.io and SHALL NOT be stored or shown as a transfer that did not arrive.

#### Scenario: Looking up a leg
- **WHEN** the user runs `chainrecon trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`
- **THEN** api.axelarscan.io is asked for the transaction 99FA7EA43B40BE50597B6AA2CC022047C48A39E71BB96EFE4F7BF69CDF6B1E24 and the hub transaction it names, with no API key

#### Scenario: Axelarscan error
- **WHEN** api.axelarscan.io answers with an error or does not answer
- **THEN** the leg is shown from chain data as before, a note names api.axelarscan.io, nothing is stored, and the next run asks again

#### Scenario: No Axelar edge
- **WHEN** a trace meets no Axelar address
- **THEN** api.axelarscan.io is not contacted
