# risk-scoring Specification

## Purpose
Why ChainRecon calls an address risky: a fixed set of risk categories beside the label's type (sanctions, dprk, terrorism, mixer, ransomware, hack, darknet, scam, high-risk-exchange), each with its weight, dataset and basis, taken only from official lists, the FBI's Lazarus list, the hack catalogue's law-enforcement citations (`hacks-le`), the shown label and its curated entity. The score is the maximum of the type's weight and the categories, never a sum; sanctions fail closed under curated, disputed and hidden labels; every answer states whether sanctions lists are loaded and how old they are; the assessment checks every counterparty for sanctioned, DPRK and terrorism-listed wallets; categories reach label JSON, text, case files, evidence packs and the web UI as escaped text.

## Requirements

### Requirement: Risk categories
Every risk answer for an address SHALL list its risk categories from the fixed vocabulary `sanctions`, `dprk`, `terrorism`, `mixer`, `ransomware`, `hack`, `darknet`, `scam`, `high-risk-exchange`, each with its weight (100, 100, 100, 90, 85, 85, 85, 85, 70), the dataset that gave it and its basis (list and programme, source category, or entity record). The label type SHALL NOT change because of a category, and trace decisions SHALL stay those of the type.

#### Scenario: OFAC DPRK wallet
- **WHEN** an address is in `os-us_ofac_sdn` with programme `DPRK3`
- **THEN** `/api/label` returns type `sanctioned` and `risk_categories` with `sanctions` (basis "OFAC SDN · DPRK3") and `dprk`, both weight 100

#### Scenario: Ransomware address keeps its type
- **WHEN** the shown label of an address comes from `ransomwhere` with category `ransomware: Locky`
- **THEN** its type is still `scam`, `risk_categories` has `ransomware` with basis "ransomware: Locky", and a trace through it behaves as before the change

#### Scenario: Darknet row
- **WHEN** the shown label comes from a wallet-attribution row with category `darknet`
- **THEN** the type stays `unknown` and the risk score is 85 from category `darknet`

### Requirement: Score is the maximum
The risk score SHALL be the maximum of the label type's weight and the weights of the address's categories, never a sum, and SHALL NOT be lower than the type's weight alone.

#### Scenario: Two categories
- **WHEN** an address has `hack` (85) and `dprk` (100)
- **THEN** its risk score is 100

### Requirement: Only the shown label and official lists give categories
Categories SHALL come from official sanctions rows, the FBI Lazarus list, the law-enforcement citations of the hack catalogue (`hacks-le`), the shown label, and the curated entity of the shown label. Other rows SHALL give no category, and `labels why` SHALL say so for each of them. Heuristic rows SHALL never give a category. A non-hidden `hacks-le` row SHALL give `hack` whatever label is shown, with a basis naming the law-enforcement source, the incident and the role.

#### Scenario: Community tag on an exchange wallet
- **WHEN** an address's shown label is a curated exchange and a community dataset row calls it phishing
- **THEN** the risk score is 20, there is no `scam` category, and `labels why` marks the community row "not the shown label — no risk"

#### Scenario: Law-enforcement citation under another label
- **WHEN** an address is in the FBI block of `bybit-2025` and `known.json` labels it `exchange`
- **THEN** the type stays `exchange` and its categories include `hack` and `dprk` from `hacks-le`

### Requirement: DPRK attribution
`dprk` SHALL be given by OFAC programmes starting `DPRK`, by `os-us_fbi_lazarus_crypto` rows, by any OpenSanctions row whose holder is also a holder in `os-us_fbi_lazarus_crypto`, and by a non-hidden `hacks-le` row whose incident's attribution names DPRK and cites one of the record's law-enforcement or court sources.

#### Scenario: Japan's Lazarus wallet
- **WHEN** an address is in `os-jp_mof_sanctions` with the same holder id as the FBI list's Lazarus Group
- **THEN** its categories are `sanctions` and `dprk`

#### Scenario: Payment to a Bybit PSA address
- **WHEN** an address sent 0.0001 ETH to an address in the FBI block of `bybit-2025`, the 40th recipient by value
- **THEN** the assessment lists the signal "sent to DPRK-attributed" with that counterparty and a basis naming FBI PSA I-022625-PSA

#### Scenario: Non-DPRK attribution
- **WHEN** a record attributed to someone other than DPRK has a law-enforcement address block
- **THEN** its addresses get `hack` and no `dprk`

### Requirement: Terrorism financing
`terrorism` SHALL be given by OFAC programmes `SDGT` and `FTO`, by UK Counter-Terrorism regulations, by `os-il_mod_crypto` rows, and by a shown label whose category is `terrorism`, `terrorist_financing` or `extremism`.

#### Scenario: Israeli seizure order
- **WHEN** an address is only in `os-il_mod_crypto` under order "FO 43/25"
- **THEN** its categories are `sanctions` and `terrorism`, with the order number in the basis

### Requirement: High-risk exchanges are curated with a source
`high-risk-exchange` SHALL come only from a curated entity record marked `"risk": "high-risk-exchange"` with a non-empty `risk_source`, applied to addresses whose shown label's entity is that record or is `same_as` it. A record without `risk_source` SHALL give no category, and `labels audit` SHALL list it.

#### Scenario: Garantex deposit wallet from GraphSense
- **WHEN** an address's shown label is a GraphSense tag with actor `garantex` and curated `cr:garantex` is `same_as` `garantex` with a risk flag and source
- **THEN** the address has category `high-risk-exchange` with basis naming `cr:garantex` and its source, and its type stays `exchange`

### Requirement: Sanctions fail closed
A current official sanctions row SHALL give `sanctions` (and its `dprk` / `terrorism` categories) whatever label is shown: also when a curated entry of another type is shown, when the curated entry is disputed, and when the row is hidden on this machine. Such a hidden row SHALL be marked hidden in the category and in text. The label SHALL then carry `sanctioned_by` for those lists.

#### Scenario: Curated exchange that OFAC lists
- **WHEN** `known.json` labels an address `exchange` and `ofac-0xb10c` has it
- **THEN** the type stays `exchange`, the risk score is 100, `sanctioned_by` names OFAC SDN, and the text shows the "Sanctioned:" line

#### Scenario: Hidden OFAC row
- **WHEN** the user hid the `os-us_ofac_sdn` row of an address
- **THEN** the label shown is the next source's, and `risk_categories` still has `sanctions` with `hidden: true`, shown as "(hidden on this machine)"

### Requirement: Sanctions screening status
Every risk answer SHALL state whether sanctions lists are loaded: `screening` with `screened` (at least one of `ofac-0xb10c` or an OpenSanctions sanctions dataset is stored), `stale` (the newest is older than 30 days) and the lists with their import dates. Text output SHALL say "sanctions lists not loaded — not screened" when none is stored, and SHALL NOT present risk 0 as a clearance.

#### Scenario: Nothing imported
- **WHEN** the label database has no sanctions dataset and the user runs `chainrecon label` on an address no source knows
- **THEN** the output says "Unknown address — no label, risk 0/100; sanctions lists not loaded — not screened" and `/api/label` returns `screening.screened` false

#### Scenario: Old lists
- **WHEN** the newest sanctions dataset was imported 45 days ago
- **THEN** the screening line names its date and says "stale, run update-labels"

### Requirement: Exposure to sanctioned, DPRK and terrorism wallets is never cut
The assessment (`profile`, `investigate`, `report`, `evidence`, `/api/profile`, `/api/report`) SHALL check every counterparty in the history it read, in both directions and for any amount above zero, for `sanctions`, `dprk` and `terrorism`, and SHALL report each such counterparty with direction, value and basis. The `--branching` limit and dust floors SHALL NOT hide them. Other categories SHALL be checked among the top counterparties by value per direction, as before.

#### Scenario: Small payment from a sanctioned wallet
- **WHEN** an address received 0.0001 BTC from an OFAC-listed wallet that is the 40th sender by value
- **THEN** the assessment lists "received from sanctioned wallet" with that counterparty, value and "OFAC SDN", with weight 50

#### Scenario: Offline
- **WHEN** the same assessment runs with `--offline` on stored transfers
- **THEN** the same counterparties and signals are reported and no request is made

### Requirement: Categories in label JSON
Label JSON (`/api/label`, `/api/profile`, `/api/trace` node labels, JSON reports, case files, evidence-pack provenance) SHALL carry `risk_categories` as `[{category, weight, dataset, basis, hidden}]` and `screening`, keeping the integer `risk` / `risk_score` as the score. Trace findings SHALL carry `risk_categories`.

#### Scenario: Unknown address JSON
- **WHEN** `/api/label` is asked about an address no source knows
- **THEN** it returns `risk` 0, `risk_categories` `[]` and `screening` with the stored lists

### Requirement: Categories in text, case files and the web UI
Text output SHALL print "risk N/100 — <categories with basis>". Case files (Markdown, HTML) and evidence packs SHALL have a risk-categories table and the screening line; the web side panel SHALL show categories as escaped text.

#### Scenario: Hostile basis text
- **WHEN** a source category or programme contains `<script>` or a `javascript:` URL
- **THEN** HTML case files, evidence packs and the side panel show it as text and link nothing

### Requirement: Custodial mixers are curated with a source
`mixer` SHALL also come from a curated entity record marked `"risk": "mixer"` with a non-empty `risk_source`. It SHALL apply to addresses whose shown label's entity is that record or is `same_as` it, also when the shown label is a sanctions row. A record without `risk_source` SHALL give no category, and `labels audit` SHALL list it. The label type SHALL NOT change.

#### Scenario: OFAC-listed Blender.io address
- **WHEN** an address is in `os-us_ofac_sdn` with Blender.io's holder id and curated `cr:blender` is `same_as` that holder with `risk: "mixer"` and a source
- **THEN** its categories are `sanctions` (100) and `mixer` (90) with basis naming `cr:blender`, the score is 100, and the type stays `sanctioned`

#### Scenario: Member of the mixer's cluster
- **WHEN** an unlabelled address is only a member of Blender.io's seeded cluster
- **THEN** it has no `mixer` category and its score is unchanged
