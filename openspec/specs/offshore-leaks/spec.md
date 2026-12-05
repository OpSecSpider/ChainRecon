# offshore-leaks Specification

## Purpose
Same-name leads from ICIJ's Offshore Leaks Database: `update-labels --icij` downloads the archive (conditional, capped, kept for offline re-matching), entity names are matched exactly after normalising, only matched nodes are stored, and they are shown in `labels entity`, `/api/entity` and as a count in `labels why`. A match never gives an address or an entity a label, type or risk.

## Requirements

### Requirement: ICIJ archive only on request
`chainrecon update-labels --icij` SHALL download ICIJ's Offshore Leaks CSV archive with a conditional GET, keep it as `~/.chainrecon/icij/full-oldb.zip`, and print the licence and citation, the archive's build date, rows read per node kind and the number of matches. Without `--icij` the archive SHALL NOT be downloaded.

#### Scenario: First import
- **WHEN** the user runs `chainrecon update-labels --icij` and no archive is stored
- **THEN** the archive is downloaded, the report names ICIJ, ODbL and CC BY-SA, the build date, rows per kind and "N matches for M entities"

#### Scenario: Unchanged archive
- **WHEN** ICIJ answers 304 to the conditional request
- **THEN** nothing is downloaded, the report says "unchanged since" the stored date, and matching still runs against the current entities

### Requirement: A failed import keeps the previous data
A download above 200 MB, a network error, a file that is not a zip, a missing `nodes-*.csv` member, a member above 1 GB uncompressed, or a member without `node_id`, `name` or `sourceID` columns SHALL fail the import with a message naming the cause, and the previous archive and matches SHALL stay.

#### Scenario: Oversize download
- **WHEN** the response is larger than 200 MB
- **THEN** the download stops, the report says the 200 MB cap was reached, and the stored archive and matches are unchanged

#### Scenario: Renamed member
- **WHEN** the archive has no `nodes-officers.csv`
- **THEN** the import fails naming the missing member and no match is replaced

### Requirement: Names are matched exactly after normalising
An ICIJ node SHALL match an entity only when its name equals the entity's name or an alias after case, accents, punctuation, spacing and a trailing legal form (such as LTD, LIMITED, INC, LLC, OÜ, S.A.) are normalised. Forms under 4 characters and stop words SHALL never match. No fuzzy matching SHALL be used.

#### Scenario: Legal form differs
- **WHEN** an entity is named `Garantex Europe OU` and an ICIJ entity node is named `GARANTEX EUROPE OÜ`
- **THEN** the node is a match for that entity with `matchedOn` `Garantex Europe OU`

#### Scenario: Different word
- **WHEN** an entity is named `Binance` and an ICIJ node is named `BINANCE HOLDINGS LIMITED`
- **THEN** it is not a match

#### Scenario: Generic name
- **WHEN** an entity is named `Exchange` or `OK`
- **THEN** no ICIJ node is matched to it

### Requirement: Person entities match only people with two-word names
A `Person` entity SHALL be compared only with ICIJ officers and intermediaries, and only by names of at least two words. A name written "LAST, FIRST" SHALL also be compared as "FIRST LAST".

#### Scenario: Comma order
- **WHEN** a `Person` entity is named `Ronald David` and an ICIJ intermediary is named `DAVID, RONALD`
- **THEN** the node is a match for that entity

#### Scenario: Person against a company
- **WHEN** a `Person` entity's name equals the name of an ICIJ offshore company
- **THEN** it is not a match

### Requirement: Only matched nodes are stored
ChainRecon SHALL store only matched ICIJ nodes, at most 100 per entity with the full count kept, each with node id, kind, name, jurisdiction, countries, leak, validity note and the entity name it matched. ICIJ postal addresses and relationships SHALL NOT be read or stored.

#### Scenario: Many namesakes
- **WHEN** 140 ICIJ nodes match one entity
- **THEN** 100 are stored and `labels entity` reports a count of 140

### Requirement: Matches follow the current entities
When `update-labels` replaces GraphSense, curated or OpenSanctions entities and the archive is stored, matching SHALL be redone from the stored archive without contacting ICIJ, and matches of entities that no longer exist SHALL disappear.

#### Scenario: Entities replaced
- **WHEN** the user runs `chainrecon update-labels` without `--icij` and an archive is stored
- **THEN** the report has "ICIJ matches redone: N" and offshoreleaks-data.icij.org is not contacted

### Requirement: Removing the ICIJ data
`chainrecon update-labels --icij --drop` SHALL delete the stored archive, the matches and the dataset record without contacting any host.

#### Scenario: Drop
- **WHEN** the user runs `chainrecon update-labels --icij --drop`
- **THEN** `~/.chainrecon/icij/full-oldb.zip` no longer exists and `labels entity` shows no Offshore Leaks section

### Requirement: Matches are shown with an entity
`chainrecon labels entity QUERY` SHALL show, for a single entity with matches, the section "Offshore Leaks (ICIJ) — same name only, not a finding" with the count, at most 20 matches (name, kind, jurisdiction or countries, leak, validity note, node page URL as text) and the ICIJ citation. It SHALL read local data only.

#### Scenario: Entity with matches
- **WHEN** the user runs `chainrecon --offline labels entity garantex` and the holder has 2 matches
- **THEN** the output lists both with `https://offshoreleaks.icij.org/nodes/<node_id>` as text and the citation, and no request is made

### Requirement: Entity JSON carries the matches
`labels entity --json` and `GET /api/entity` SHALL carry `offshoreLeaks` with `count`, `shown`, `matches` (`nodeId`, `name`, `kind`, `jurisdiction`, `countries`, `leak`, `validUntil`, `matchedOn`, `url`), `source`, `licence` and `generated`, or `null` when the archive was never imported.

#### Scenario: Never imported
- **WHEN** the page requests `/api/entity?q=binance` and `--icij` was never run
- **THEN** the response has `offshoreLeaks` `null`

#### Scenario: Non-numeric node id
- **WHEN** a stored match has a node id that is not all digits
- **THEN** its `url` is empty

### Requirement: The label view points to matches
`chainrecon labels why ADDRESS` SHALL add one line with the number of ICIJ matches of the resolved entity and the `labels entity` command to see them, and SHALL list no match itself.

#### Scenario: Address of a matched entity
- **WHEN** an address's entity has 3 ICIJ matches
- **THEN** `labels why` shows "ICIJ Offshore Leaks: 3 same-name records" naming the entity and `labels entity <id>`

### Requirement: A match never labels or scores
An ICIJ match SHALL NOT give an address or an entity a label, type, category or risk, SHALL NOT be merged into the entity record, and SHALL NOT appear in traces, graphs, reports, case files or evidence packs.

#### Scenario: Risk unchanged
- **WHEN** an address's entity has ICIJ matches
- **THEN** its label, type and risk are the same as without the ICIJ data

### Requirement: ICIJ text is untrusted
ICIJ names, jurisdictions, countries and notes SHALL be shown as text: Rich markup escaped in the terminal and plain strings in JSON. The node URL SHALL be built by ChainRecon from the node id, never taken from the data.

#### Scenario: Hostile name
- **WHEN** a matched ICIJ node is named `[bold]X[/bold] <script>`
- **THEN** the terminal shows those characters literally and nothing is styled
