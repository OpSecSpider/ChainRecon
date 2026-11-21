## MODIFIED Requirements

### Requirement: An address's entity comes from its label's source
The entity of an address SHALL be taken from the source whose label is shown: a curated entry's `entity`, the entity of an exchange-published set, an imported row's GraphSense actor, a wallet-attribution entity name matched to exactly one entity, or, for an address an official OpenSanctions list has, that list's holder of the wallet. Each SHALL be reported with how it was resolved (`curated`, `set`, `actor tag`, `name match`, `sanctions list`). A disputed curated entry, a heuristic row and a hidden row SHALL give no entity. Knowing an entity SHALL NOT give an address a label or a risk.

#### Scenario: Entity from a GraphSense tag
- **WHEN** the shown label of an address comes from a GraphSense tag with `actor: kucoin`
- **THEN** `/api/label` returns `entity` with id `kucoin`, the KuCoin record's name and `how` `actor tag`

#### Scenario: Entity from a sanctions list
- **WHEN** an address is in `os-gb_fcdo_sanctions` with a holder whose OpenSanctions id is `NK-abc`
- **THEN** `/api/label` returns `entity` with id `os:NK-abc`, the holder's name and `how` `sanctions list`

#### Scenario: No entity from a heuristic row
- **WHEN** the only rows that know an address are heuristic
- **THEN** the address has no label and `entity` is `null`

#### Scenario: Disputed curated entry
- **WHEN** the shown label is a curated entry marked disputed
- **THEN** `entity` is `null` and `labels why` says the entity is withheld while the label is disputed

#### Scenario: Unlabelled address of a known entity
- **WHEN** an address has no label but its counterparty belongs to an entity
- **THEN** the address itself gets no label, no type and no risk from that entity

### Requirement: Entity JSON uses FollowTheMoney names
`labels entity --json` and `GET /api/entity` SHALL return the entity with its FollowTheMoney `schema` (`Organization` for GraphSense and curated records; the stored schema, such as `Person` or `Company`, for an OpenSanctions holder), the FollowTheMoney property names `name`, `alias`, `jurisdiction` and `website`, its categories, `same_as`, source, date and counts, `sanctions` as a list of `{authority, program, list, startDate, sourceUrl}` (empty when none), and addresses as objects with `publicKey`, `chain`, `label`, `source` and `how`, plus `shown`, `total` and `capped`.

#### Scenario: Entity route
- **WHEN** the page requests `/api/entity?q=binance&limit=10`
- **THEN** the response is 200 with `schema` `Organization`, at most 10 `addresses`, an empty `sanctions` list and `capped` true when more are known

#### Scenario: Sanctioned person
- **WHEN** the page requests `/api/entity?q=os:NK-abc` for an OpenSanctions `Person` holder
- **THEN** the response has `schema` `Person`, its sanctions and its addresses, and no birth date or identity number

#### Scenario: Route errors
- **WHEN** a request has `limit=0` or an unknown `chain`
- **THEN** the response is 400; an unknown entity gives 404; a cross-site request gives 403
