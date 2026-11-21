## MODIFIED Requirements

### Requirement: An address's entity comes from its label's source
An address's entity SHALL come from the source whose label is shown — a curated entry's `entity`, an exchange-published set's entity, an imported row's GraphSense actor, a wallet-attribution name matching exactly one entity, or a sanctions list's holder — with how it was resolved (`curated`, `set`, `actor tag`, `name match`, `sanctions list`). Disputed curated entries, heuristic rows and hidden rows SHALL give none. An entity SHALL NOT give an address a label or a type. The only risk an entity SHALL give is the `high-risk-exchange` category of a curated record that carries a risk flag and a source (spec risk-scoring).

#### Scenario: Entity from a GraphSense tag
- **WHEN** the shown label of an address comes from a GraphSense tag with `actor: kucoin`
- **THEN** `/api/label` returns `entity` with id `kucoin`, the KuCoin record's name and `how` `actor tag`

#### Scenario: No entity from a heuristic row
- **WHEN** the only rows that know an address are heuristic
- **THEN** the address has no label and `entity` is `null`

#### Scenario: Disputed curated entry
- **WHEN** the shown label is a curated entry marked disputed
- **THEN** `entity` is `null` and `labels why` says the entity is withheld while the label is disputed

#### Scenario: Unlabelled address of a known entity
- **WHEN** an address has no label but its counterparty belongs to an entity
- **THEN** the address itself gets no label, no type and no risk from that entity

#### Scenario: Entity flagged as a high-risk exchange
- **WHEN** an address's shown label names curated `cr:garantex`, which carries `"risk": "high-risk-exchange"` and a `risk_source`
- **THEN** the address keeps its label and type and gains only the `high-risk-exchange` category
