## ADDED Requirements

### Requirement: Law-enforcement citations label addresses
An address in a catalogue address block whose source is one of the record's `law-enforcement` or `court` sources, and whose block does not carry `"labels": false`, SHALL get a row in the built-in official dataset `hacks-le`: type `scam`, category `hack`, name "<incident name> hack (<date>) — <role up to its first ;>", and the block's source URL. The rows SHALL be built from the shipped catalogue, with no download and no write to the labels database.

#### Scenario: Bybit PSA address
- **WHEN** `chainrecon label 0xf03AfB1c6A11A7E370920ad42e6eE735dBedF0b1` runs and no other source knows the address
- **THEN** it shows "Bybit hack (2025-02-21) — operated by or closely connected to TraderTraitor (FBI)", type scam, dataset `hacks-le`, source https://www.ic3.gov/PSA/2025/PSA250226

#### Scenario: Hidden on this machine
- **WHEN** the user runs `labels hide ADDRESS --dataset hacks-le` on a Bybit PSA address
- **THEN** the address is unlabelled again, has no `hack` or `dprk` category from `hacks-le`, and `labels why` shows the row as hidden

### Requirement: Other citations stay context only
Address blocks from `victim` or `vendor` sources, blocks with `"labels": false`, `known.json` `incident` entries and name links SHALL NOT give a `hacks-le` row.

#### Scenario: Victim-source block
- **WHEN** a record has an address block whose source is its `victim` source
- **THEN** those addresses get no `hacks-le` row and stay context only

#### Scenario: Block marked not to label
- **WHEN** a law-enforcement block carries `"labels": false`
- **THEN** its addresses get no `hacks-le` row

## MODIFIED Requirements

### Requirement: Incidents never change labels or risk
Only law-enforcement and court citations (requirement "Law-enforcement citations label addresses") SHALL label an address or give risk categories. A name link, a `known.json` `incident` entry and a block from a `victim` or `vendor` source SHALL NOT add a label, change a label's type or change a risk score. Outputs SHALL state what the sources say and SHALL NOT call an address the attacker on the strength of a name link.

#### Scenario: Risk unchanged
- **WHEN** an address is linked by name to an incident
- **THEN** its shown label and its risk categories are the same as without the catalogue

#### Scenario: Labels why on a law-enforcement citation
- **WHEN** `labels why` runs on an address in the FBI block of `bybit-2025`
- **THEN** the incident line ends "— labelled (law-enforcement source)" and the `hacks-le` row is listed with its page URL
