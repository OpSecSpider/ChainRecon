# hack-incidents Specification

## Purpose
Investigators need to know when an address they trace belongs to a known hack. ChainRecon ships a small curated catalogue of hack incidents, each record backed by primary sources (law-enforcement notices, victims' own statements), and ties addresses to an incident either because a source cites them or because an imported hack label names the incident unambiguously on the same chain. Incidents are listed and shown offline and appear in `labels why`, cases and reference cases as context. Only an address that a law-enforcement or court document lists for an incident is labelled, from the built-in dataset `hacks-le`, with the `hack` and, for DPRK attributions, `dprk` risk categories; name links and other citations never label an address or change a risk score, and no hacks list is downloaded.

## Requirements

### Requirement: Incident catalogue is curated and cited
ChainRecon SHALL ship a curated catalogue of hack incidents in which every record has an id, name, date, chains, a short description and at least one source of kind victim, vendor, law-enforcement or court with a URL. Attribution SHALL name who made it. A record that fails these rules SHALL stop the catalogue load with the record's id and the field. No hacks list SHALL be downloaded.

#### Scenario: Record without a primary source
- **WHEN** a record's only source is of kind research
- **THEN** loading the catalogue fails and names that record's id and `sources`

#### Scenario: Oversized catalogue
- **WHEN** the catalogue has 1,001 records
- **THEN** it is refused at load

### Requirement: Incident addresses are cited or linked by name
An address SHALL belong to an incident only when a curated address list in the incident record or a curated address entry names the incident with its own source, and its checksum is valid (cited), or when an imported label typed as a hack, on one of the incident's chains, has a name starting with one of the incident's aliases of two or more words (linked by name). Every output SHALL say which kind of link it shows.

#### Scenario: Name link
- **WHEN** `ronin-2022` has the alias "ronin bridge exploiter" and wallet-attribution has a `hack` label "Ronin Bridge Exploiter 3" on Ethereum
- **THEN** `hacks show ronin-2022` lists that address as linked by name with the dataset and upstream name

### Requirement: Name links are local and unambiguous
A label whose name matches aliases of two incidents SHALL be linked to none. Name links SHALL be computed from the local labels database and never stored in the repository.

#### Scenario: Ambiguous name
- **WHEN** a hack label's name starts with aliases of two incidents
- **THEN** it is linked to neither and `hacks show` counts it as ambiguous

#### Scenario: Not a hack label
- **WHEN** an exchange label's name starts with an incident alias
- **THEN** it is not linked

### Requirement: Incidents never change labels or risk
Only law-enforcement and court citations (requirement "Law-enforcement citations label addresses") SHALL label an address or give risk categories. A name link, a `known.json` `incident` entry and a block from a `victim` or `vendor` source SHALL NOT add a label, change a label's type or change a risk score. Outputs SHALL state what the sources say and SHALL NOT call an address the attacker on the strength of a name link.

#### Scenario: Risk unchanged
- **WHEN** an address is linked by name to an incident
- **THEN** its shown label and its risk categories are the same as without the catalogue

#### Scenario: Labels why on a law-enforcement citation
- **WHEN** `labels why` runs on an address in the FBI block of `bybit-2025`
- **THEN** the incident line ends "— labelled (law-enforcement source)" and the `hacks-le` row is listed with its page URL

### Requirement: Incidents can be listed and shown offline
`hacks list` SHALL list incidents newest first with date, id, name, chains, stated loss and address counts, filterable by chain and date. `hacks show ID` SHALL show the record, its sources and attribution, and its addresses by chain, at most 1,000 rows followed by the number left out. Both SHALL offer JSON and make no network request.

#### Scenario: Show by name
- **WHEN** `hacks show BYBIT` runs
- **THEN** it shows `bybit-2025` with its sources and addresses

#### Scenario: Long address list
- **WHEN** an incident has 1,001 addresses
- **THEN** `hacks show` lists 1,000 and says "and 1 more"

### Requirement: Incidents appear where addresses are explained
`labels why` SHALL add an incident line for an address that belongs to an incident, naming the incident, its date and how the address is linked. `case show` and `case export` SHALL list the incidents touched by the case's addresses, at most 50, each with the case addresses that tie it.

#### Scenario: Labels why on a cited address
- **WHEN** `labels why` runs on an address cited for `bybit-2025`
- **THEN** it prints "incident   : Bybit, 2025-02-21 (bybit-2025) — cited in known.json"

#### Scenario: Case with incident addresses
- **WHEN** a case holds one address cited for `bybit-2025` and one linked by name to `ronin-2022`
- **THEN** `case show` lists both incidents under "Incidents touched" with the tying address and link kind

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
