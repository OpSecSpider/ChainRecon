# sanctions-lists Specification

## Purpose
Crypto wallets on official lists beyond 0xB10C's OFAC extract, taken from OpenSanctions' per-source exports only when the user asks (`update-labels --opensanctions`): the US OFAC, UK FCDO, French, Japanese and Israeli lists and the FBI's Lazarus wallets, each stored as its own dataset with its version and the CC BY-NC 4.0 licence. A sanctioned address names every current list that has it and the listed party; the holder is kept as an entity with minimal personal data; the FBI attribution is not a sanction; wallets the tool cannot use or whose orders ended are counted and skipped; lookups stay local.

## Requirements

### Requirement: OpenSanctions import on request
`chainrecon update-labels --opensanctions` SHALL import the crypto wallets of six OpenSanctions source datasets — `us_ofac_sdn`, `gb_fcdo_sanctions`, `fr_tresor_gels_avoir`, `jp_mof_sanctions`, `il_mod_crypto` and `us_fbi_lazarus_crypto` — each as its own ChainRecon dataset named `os-<source>`. Without `--opensanctions` the command SHALL NOT contact data.opensanctions.org and SHALL leave stored OpenSanctions datasets as they are.

#### Scenario: First import
- **WHEN** the user runs `chainrecon update-labels --opensanctions` with no OpenSanctions data stored
- **THEN** the output has one line per source with the number of addresses stored, for example "OpenSanctions us_ofac_sdn: 1,052 addresses", and `labels why` on a listed address names that dataset

#### Scenario: Without the flag
- **WHEN** the user runs `chainrecon update-labels` without `--opensanctions`
- **THEN** data.opensanctions.org is not contacted and previously imported OpenSanctions rows still answer lookups

#### Scenario: New crypto source upstream
- **WHEN** the OpenSanctions catalog lists a source tagged `sector.crypto` that is not one of the six and is not `ransomwhere`
- **THEN** the output names it as "not imported" and imports nothing from it

### Requirement: Only new versions are downloaded
For each source the import SHALL read the source's current version and download its wallets only when that version differs from the stored one.

#### Scenario: Unchanged upstream
- **WHEN** the user runs the command again and a source's version has not changed
- **THEN** that source's line says "unchanged since <version>", its wallet file is not downloaded and its rows stay

### Requirement: Failed OpenSanctions download keeps the previous copy
A source whose index or wallet file cannot be downloaded, is larger than 200 MB, cannot be parsed, or contains no wallet ChainRecon can use SHALL keep its previous copy, and its line SHALL give the error and "kept the previous copy (N addresses, imported <date>)" or "no previous copy to keep". One failed source SHALL NOT stop the others.

#### Scenario: One source unreachable
- **WHEN** the UK file cannot be downloaded and the others can
- **THEN** the other five sources are refreshed, the stored `os-gb_fcdo_sanctions` rows stay, and the UK line shows the error with the kept count

#### Scenario: Truncated file
- **WHEN** a wallet file ends in the middle of a JSON line
- **THEN** nothing from that source is replaced and the line says the file could not be read

### Requirement: The licence is shown
The OpenSanctions import SHALL print, before the first source, that the data is licensed CC BY-NC 4.0 for non-commercial use and that commercial use needs a licence from OpenSanctions. Each stored OpenSanctions dataset SHALL record that licence, and `labels why`, reports and evidence packs SHALL cite "OpenSanctions (CC BY-NC 4.0)" with the source's publisher for every label taken from it.

#### Scenario: Licence in labels why
- **WHEN** the user runs `labels why` on an address from `os-gb_fcdo_sanctions`
- **THEN** that row shows the licence "CC BY-NC 4.0", the publisher "Foreign, Commonwealth & Development Office" (as OpenSanctions names it), the OpenSanctions version and the source URL

### Requirement: Which wallets are imported
A wallet SHALL be imported when its address validates for a chain ChainRecon traces, chosen from its currency, or, when the currency is missing or names no traced chain, for any traced chain. Wallets that have only an exchange account id and no address, wallets on chains ChainRecon does not trace, wallets whose own orders all ended before the import date, and invalid addresses SHALL be counted and skipped, and the source's line SHALL give each count.

#### Scenario: Exchange account without an address
- **WHEN** an `il_mod_crypto` wallet has `accountId` and a managing exchange but no `publicKey`
- **THEN** no row is stored for it and the line says how many account ids without an address were skipped

#### Scenario: Monero address
- **WHEN** an OFAC wallet's currency is XMR
- **THEN** it is skipped and counted under chains ChainRecon does not trace

#### Scenario: Order that has ended
- **WHEN** an `il_mod_crypto` wallet's only forfeiture order has an end date before today
- **THEN** no row is stored for it and the line says how many wallets were skipped because their orders ended

#### Scenario: USDT on Tron
- **WHEN** a wallet's currency is USDT and its address starts with `T`
- **THEN** the row is stored on the `tron` chain

### Requirement: Sanctions lists give type sanctioned
Wallets from `us_ofac_sdn`, `gb_fcdo_sanctions`, `fr_tresor_gels_avoir`, `jp_mof_sanctions` and `il_mod_crypto` SHALL be typed `sanctioned` with strength 3 and source kind `official-list`. An address SHALL be sanctioned only while a current official list has it: a wallet removed from a source SHALL lose that source's row on the next import that downloads the source.

#### Scenario: Delisted upstream
- **WHEN** a wallet disappears from the UK list and `update-labels --opensanctions` downloads the new version
- **THEN** the address no longer carries the UK row, and stays `sanctioned` only if another current official list has it

### Requirement: FBI attribution is not a sanction
Wallets from `us_fbi_lazarus_crypto` SHALL be typed `scam` with category `hack`, strength 3 and source kind `official-list`, and SHALL NOT be shown as sanctioned. They SHALL carry the risk categories `dprk` and `hack` (spec risk-scoring), so their risk score is 100.

#### Scenario: Lazarus wallet from the FBI list
- **WHEN** an address is only in `os-us_fbi_lazarus_crypto`
- **THEN** `chainrecon label ADDRESS` shows type `scam`, risk 100 with categories `dprk` and `hack`, the holder Lazarus Group, and no "Sanctioned" line

### Requirement: Every list that sanctions an address is named
For a sanctioned address the label SHALL name every current official list that has it and the listed party. Label JSON (`/api/label`, `/api/profile`, `/api/trace` node labels, JSON reports, case files, evidence-pack provenance) SHALL carry `sanctioned_by` as a list of `{list, authority, program, dataset}` and `sanctioned_as` with the holder's name, or `[]` and `""` when the address is not sanctioned. Text output SHALL print a line "Sanctioned: <lists> — <holder>".

#### Scenario: Garantex on three lists
- **WHEN** an address is in `os-us_ofac_sdn`, `os-gb_fcdo_sanctions` and `os-fr_tresor_gels_avoir` with holder Garantex
- **THEN** `/api/label` returns `type` `sanctioned`, three entries in `sanctioned_by`, `sanctioned_as` naming Garantex, and the text output lists OFAC SDN, UK FCDO and France DG Trésor on one line

#### Scenario: Only in 0xB10C's copy
- **WHEN** an address is in `ofac-0xb10c` and in no OpenSanctions dataset
- **THEN** it is `sanctioned`, `sanctioned_by` has one entry for OFAC SDN with dataset `ofac-0xb10c`, and `sanctioned_as` comes from other datasets' tags as before

### Requirement: The two OFAC copies are compared
When both `ofac-0xb10c` and `os-us_ofac_sdn` are stored, `update-labels` SHALL print how many addresses are only in one copy and only in the other. Either copy SHALL make an address sanctioned.

#### Scenario: Copies differ
- **WHEN** OpenSanctions has 3 OFAC addresses 0xB10C lacks and 0xB10C has 1 OpenSanctions lacks
- **THEN** the output says "OFAC copies: 3 only in OpenSanctions, 1 only in 0xB10C" and all four addresses are sanctioned

### Requirement: Holders are stored with minimal personal data
Each imported wallet's holder SHALL be stored as an entity with id `os:` followed by the OpenSanctions id, its FollowTheMoney schema, name, aliases, countries, topics and its sanctions (authority, programme, list, start date, source URL), replaced with the source datasets that name it. Birth dates, identity, passport, tax and registration numbers, postal addresses and any other property SHALL NOT be stored or shown.

#### Scenario: Person holder
- **WHEN** an imported wallet's holder is a `Person` with a birth date and passport number upstream
- **THEN** `labels entity os:<id> --json` shows `schema` `Person`, the name, aliases, countries and sanctions, and no birth date or passport number

#### Scenario: Holder on several lists
- **WHEN** the same OpenSanctions id holds wallets in the US, UK and French lists
- **THEN** one entity record exists for it, listing the sanctions of all three

### Requirement: OpenSanctions text is untrusted
Names, aliases, programmes, reasons and URLs from OpenSanctions SHALL be treated like other imported label text: escaped in HTML, neutralised in CSV, shown as text in the web page, and a source URL SHALL be shown only if it is `http` or `https`.

#### Scenario: Markup in an alias
- **WHEN** a fixture holder's alias is `<script>alert(1)</script>` and its source URL is `javascript:alert(1)`
- **THEN** the HTML report shows the alias as text and shows no link for the URL

### Requirement: Lookups stay local
Looking up an address, `labels why` and `labels entity` SHALL read only stored OpenSanctions data, with the same result under `--offline`.

#### Scenario: Offline lookup
- **WHEN** the user runs `chainrecon --offline label ADDRESS` for an address in `os-jp_mof_sanctions`
- **THEN** the answer names the Japanese list and no request is made
