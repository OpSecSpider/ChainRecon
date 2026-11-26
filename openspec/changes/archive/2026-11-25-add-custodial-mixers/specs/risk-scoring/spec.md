## ADDED Requirements

### Requirement: Custodial mixers are curated with a source
`mixer` SHALL also come from a curated entity record marked `"risk": "mixer"` with a non-empty `risk_source`. It SHALL apply to addresses whose shown label's entity is that record or is `same_as` it, also when the shown label is a sanctions row. A record without `risk_source` SHALL give no category, and `labels audit` SHALL list it. The label type SHALL NOT change.

#### Scenario: OFAC-listed Blender.io address
- **WHEN** an address is in `os-us_ofac_sdn` with Blender.io's holder id and curated `cr:blender` is `same_as` that holder with `risk: "mixer"` and a source
- **THEN** its categories are `sanctions` (100) and `mixer` (90) with basis naming `cr:blender`, the score is 100, and the type stays `sanctioned`

#### Scenario: Member of the mixer's cluster
- **WHEN** an unlabelled address is only a member of Blender.io's seeded cluster
- **THEN** it has no `mixer` category and its score is unchanged
