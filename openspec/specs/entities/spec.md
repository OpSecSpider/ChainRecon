# entities Specification

## Purpose
Who stands behind a labelled address: entity records from the GraphSense ActorPack and curated `cr:` records, an address's entity taken only from the source of its shown label (curated, exchange set, GraphSense actor, or an exact wallet-attribution name match), shown by `labels why`, looked up with `labels entity` and `GET /api/entity` in FollowTheMoney names, named in contact lines and carried in label JSON and graph data. An entity never gives an address a label or a risk.

## Requirements

### Requirement: Entity records
`chainrecon update-labels` SHALL store every actor of the GraphSense ActorPack inside the downloaded TagPacks archive as an entity with id, name, categories, jurisdictions, website and the pack's date, replaced together with the `graphsense-tagpacks` dataset. ChainRecon SHALL also ship curated entities with ids starting `cr:`, each citing a source, which MAY name the GraphSense ids they are the same as. No other host SHALL be contacted for entities.

#### Scenario: Entities after an update
- **WHEN** the user runs `chainrecon update-labels` with the `[labels]` extra installed
- **THEN** the report has a line "entities: N from GraphSense, M curated" and `chainrecon labels entity binance` prints the Binance record

#### Scenario: Without PyYAML
- **WHEN** `update-labels` runs without PyYAML
- **THEN** the report says the entities were not read and names the `[labels]` extra, and curated entities still answer `labels entity`

#### Scenario: Unreadable ActorPack
- **WHEN** the archive's ActorPack cannot be parsed
- **THEN** the previously stored entities stay, the report says it could not read the ActorPack, and the tags are still imported

#### Scenario: Curated entity with an old GraphSense id
- **WHEN** a tag says `actor: huobi` and the curated `cr:htx` is the same as `huobi`
- **THEN** the address's entity is shown as HTX with id `cr:htx`, and `labels entity huobi` prints the same record

### Requirement: An address's entity comes from its label's source
An address's entity SHALL come from the source whose label is shown — a curated entry's `entity`, an exchange-published set's entity, an imported row's GraphSense actor, a wallet-attribution name matching exactly one entity, or a sanctions list's holder — with how it was resolved (`curated`, `set`, `actor tag`, `name match`, `sanctions list`). Disputed curated entries, heuristic rows and hidden rows SHALL give none.

#### Scenario: Entity from a GraphSense tag
- **WHEN** the shown label of an address comes from a GraphSense tag with `actor: kucoin`
- **THEN** `/api/label` returns `entity` with id `kucoin`, the KuCoin record's name and `how` `actor tag`

#### Scenario: No entity from a heuristic row
- **WHEN** the only rows that know an address are heuristic
- **THEN** the address has no label and `entity` is `null`

#### Scenario: Disputed curated entry
- **WHEN** the shown label is a curated entry marked disputed
- **THEN** `entity` is `null` and `labels why` says the entity is withheld while the label is disputed

### Requirement: An entity gives no label or type
An entity SHALL NOT give an address a label or a type. The only risk an entity SHALL give is the `high-risk-exchange` category of a curated record that carries a risk flag and a source (spec risk-scoring).

#### Scenario: Unlabelled address of a known entity
- **WHEN** an address has no label but its counterparty belongs to an entity
- **THEN** the address itself gets no label, no type and no risk from that entity

#### Scenario: Entity flagged as a high-risk exchange
- **WHEN** an address's shown label names curated `cr:garantex`, which carries `"risk": "high-risk-exchange"` and a `risk_source`
- **THEN** the address keeps its label and type and gains only the `high-risk-exchange` category

### Requirement: A sanctioned address's entity is its listed holder
For an address an official OpenSanctions list has, the entity SHALL be the holder of the wallet that list names, with id `os:` followed by the OpenSanctions id.

#### Scenario: Entity from a sanctions list
- **WHEN** an address is in `os-gb_fcdo_sanctions` with a holder whose OpenSanctions id is `NK-abc`
- **THEN** `/api/label` returns `entity` with id `os:NK-abc`, the holder's name and `how` `sanctions list`

### Requirement: Wallet-attribution names are matched exactly
A wallet-attribution entity name SHALL be matched only for exchange, mixer, bridge and service rows, and only when, after normalising case, accents and punctuation, it equals the name, id or a website host of exactly one entity. A name matching none or several SHALL stay unmatched and be shown as named by the dataset but not matched. Matching SHALL be redone whenever wallet-attribution or GraphSense is replaced, and the update report SHALL give matched and unmatched counts.

#### Scenario: Case and punctuation differ
- **WHEN** a wallet-attribution exchange row names entity `bitget` and one entity is named `Bitget`
- **THEN** the row's entity is that record with `how` `name match`

#### Scenario: Scam campaign name
- **WHEN** a wallet-attribution scam row names entity `Sextortion Spam`
- **THEN** no entity is resolved from it

#### Scenario: Ambiguous name
- **WHEN** a name matches two entities
- **THEN** no entity is resolved and `labels why` shows the name as "not matched to an entity record"

### Requirement: The entity behind a label can be checked
`chainrecon labels why ADDRESS` SHALL show the resolved entity's name, id, categories, jurisdictions, website, source and how it was resolved, and for every other source that knows the address the entity it names. When sources name different entities, it SHALL say that the sources disagree and list them; the shown entity SHALL stay the one from the label's source. An entity id with no stored record SHALL be shown as "entity record not found".

#### Scenario: Sources disagree
- **WHEN** the shown label's source says entity `binance` and another source's tag says `actor: bybit`
- **THEN** `labels why` shows Binance as the entity and a line "sources disagree on the entity" naming both

### Requirement: Looking up an entity
`chainrecon labels entity QUERY [--chain C] [--limit N] [--json]` SHALL find an entity by id, name or website host. One match SHALL print its record, the number of addresses known locally per chain and per source, and the first N addresses (default 50, 1 to 1000) with label and source; several matches SHALL list at most 20 candidates without addresses; no match SHALL print "no entity matches" and exit 1. It SHALL read local data only.

#### Scenario: Listing capped
- **WHEN** an entity has 12,345 addresses known locally and the user runs `labels entity binance`
- **THEN** the output gives the counts per chain and source, lists 50 addresses and says "showing 50 of 12,345 addresses; --limit up to 1000"

#### Scenario: Limit out of range
- **WHEN** the user passes `--limit 5000`
- **THEN** the command fails before reading anything, naming the range 1–1000

#### Scenario: Several candidates
- **WHEN** QUERY matches three entities
- **THEN** the command lists their ids and names and no addresses

#### Scenario: Offline
- **WHEN** the user runs `chainrecon --offline labels entity okx`
- **THEN** the output is the same as without `--offline` and no request is made

### Requirement: Entity JSON uses FollowTheMoney names
`labels entity --json` and `GET /api/entity` SHALL return the entity with its FollowTheMoney `schema` (`Organization` for GraphSense and curated records; the stored schema, such as `Person`, for an OpenSanctions holder), the FollowTheMoney property names `name`, `alias`, `jurisdiction` and `website`, its categories, `same_as`, source, date and counts, and addresses as objects with `publicKey`, `chain`, `label`, `source` and `how`, plus `shown`, `total` and `capped`.

#### Scenario: Entity route
- **WHEN** the page requests `/api/entity?q=binance&limit=10`
- **THEN** the response is 200 with `schema` `Organization`, at most 10 `addresses`, an empty `sanctions` list and `capped` true when more are known

#### Scenario: Route errors
- **WHEN** a request has `limit=0` or an unknown `chain`
- **THEN** the response is 400; an unknown entity gives 404; a cross-site request gives 403

### Requirement: Entity JSON carries sanctions
The entity JSON SHALL carry `sanctions` as a list of `{authority, program, list, startDate, sourceUrl}`, empty when the entity has none, and SHALL NOT carry birth dates or identity numbers.

#### Scenario: Sanctioned person
- **WHEN** the page requests `/api/entity?q=os:NK-abc` for an OpenSanctions `Person` holder
- **THEN** the response has `schema` `Person`, its sanctions and its addresses, and no birth date or identity number

### Requirement: Label objects carry the entity
The label object in `/api/label`, `/api/profile`, JSON reports, case files and evidence-pack provenance SHALL carry `entity` as `{id, name, how}`, or `null` when no entity is resolved.

#### Scenario: Profile JSON
- **WHEN** the page requests `/api/profile` for an address labelled from a GraphSense tag with `actor: binance`
- **THEN** the label object has `entity` with id `binance` and `how` `actor tag`

### Requirement: Graph data carries entities
`/api/trace` nodes SHALL carry `entity` (`{id, name}` or `null`) and `/api/transfers` counterparty groups SHALL carry `cp_entity`. The web side panel SHALL show the entity name under the label as text. CSV, GraphML and GEXF exports SHALL stay unchanged.

#### Scenario: Panel shows the entity
- **WHEN** the investigator clicks a node whose label resolves to entity Binance
- **THEN** the side panel shows "Entity: Binance" under the label

### Requirement: Contact lines name the entity
Output that names the company holding a depositor's KYC (the trace's KYC line, `investigate` exchanges, `offramp`, evidence packs, HTML/MD reports) SHALL use the resolved entity's name, and SHALL fall back to the name derived from the label text when no entity is resolved.

#### Scenario: Old brand id
- **WHEN** funds reach an address whose shown label is a GraphSense tag `actor: huobi` and the curated `cr:htx` is the same as `huobi`
- **THEN** the trace says the deposit is at HTX, which holds its KYC

#### Scenario: No entity
- **WHEN** the shown label is "Foo Exchange 3 (hot wallet)" with no entity
- **THEN** the line names "Foo Exchange", as before this change

### Requirement: Entity text is untrusted
Entity names, aliases, websites and categories SHALL be shown as text: Rich markup escaped in the terminal, HTML-escaped in the page and reports, neutralised in CSV. A website SHALL NOT be rendered as a link. A query SHALL reach SQLite only as a parameter.

#### Scenario: Hostile entity name
- **WHEN** an imported actor is named `<img src=x onerror=alert(1)>[bold]x`
- **THEN** the page, the HTML report and the terminal show those characters literally and nothing runs or is styled
