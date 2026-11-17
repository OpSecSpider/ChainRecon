# address-labels Specification

## Purpose

A label is a claim about who controls an address ("Binance reserve wallet", "Tornado Cash", "phishing"). Acted on, it can get an exchange account frozen or send a victim to the wrong company, so every label must come from a recorded source, be checkable, and never be invented from a name an address owner gave themselves.

## Requirements

### Requirement: Source priority
A lookup SHALL answer from the first source that knows the address, in this order: the curated set shipped in `labels/known.json`; the imported lists (ScamSniffer phishing addresses and OFAC sanctioned ETH addresses); addresses known only by prefix and suffix (`labels/partial.json`); the downloaded OKX proof-of-reserves set; cached tonapi names (TON) or cached Tronscan tags (Tron).

#### Scenario: Curated label beats an imported one
- **WHEN** an address is in `known.json` and in the imported phishing list
- **THEN** `chainrecon label ADDRESS` shows the `known.json` name

### Requirement: One account, one label
Lookups SHALL be case-insensitive and SHALL treat every TON spelling of one account (raw `0:…`, bounceable `EQ…`, non-bounceable `UQ…`) as the same address.

#### Scenario: Bounceable TON spelling
- **WHEN** the user looks up the `EQ…` form of a TON address that `known.json` lists in its `UQ…` form
- **THEN** the same label is returned

### Requirement: Lookups do not use the network
Looking up a label SHALL read only local files. Explorer tags SHALL be fetched only when an analysis enriches the addresses it is about to show, and SHALL be cached for 7 days, positive and negative answers alike. Tronscan SHALL be contacted only when `TRONSCAN_API_KEY` is set.

#### Scenario: Offline label lookup
- **WHEN** the machine is offline and the user runs `chainrecon label ADDRESS`
- **THEN** the answer comes from local data without an error

#### Scenario: No Tronscan key
- **WHEN** `TRONSCAN_API_KEY` is not set and a Tron trace runs
- **THEN** no request is made to apilist.tronscanapi.com

### Requirement: Self-given names are not labels
A tonapi account name ending in `.ton` or `.t.me` SHALL NOT become a label. An account tonapi flags as scam SHALL be labelled `scam`; STON.fi and DeDust contracts SHALL be labelled `dex`. A Tronscan red tag SHALL make the address `scam`; Tronscan grey tags and user feedback SHALL NOT create a label. An explorer name SHALL be typed `exchange` only when it names a known exchange; otherwise `service`.

#### Scenario: Impostor DNS name
- **WHEN** tonapi names a TON account `kucoin-1.ton`
- **THEN** the address stays unlabelled

#### Scenario: Red tag on Tron
- **WHEN** Tronscan returns a red tag "Phishing" for an address
- **THEN** the address is labelled `scam` with Tronscan named as the source

### Requirement: Risk by label type
Each label SHALL have one type, and the risk score SHALL follow from it: sanctioned 100, mixer 90, scam 85, bridge 40, exchange 20, dex, service and unknown 0. An unlabelled address SHALL be reported as unknown with risk 0, which the tool SHALL NOT present as a clearance.

#### Scenario: Unlabelled address
- **WHEN** the user runs `chainrecon label` on an address no source knows
- **THEN** the output says "Unknown address — no label, risk 0/100"

### Requirement: Updating imported lists
`chainrecon update-labels` SHALL download each public list, and SHALL print per list the number of addresses or the error. A list that fails to download or comes back empty SHALL leave its previous copy in place. A list that downloads SHALL replace its previous copy, so an address removed from it loses that label. When two lists name the same address, the sanctions list SHALL win over the phishing list. Each imported label SHALL record its list and the download date.

#### Scenario: One list unreachable
- **WHEN** the OFAC list cannot be downloaded and ScamSniffer can
- **THEN** ScamSniffer's labels are refreshed, the previous OFAC labels remain, and the OFAC line shows the error

#### Scenario: False positive removed upstream
- **WHEN** an address is no longer in the latest ScamSniffer list
- **THEN** after `update-labels` it no longer carries the phishing label

### Requirement: OKX proof-of-reserves set
`chainrecon update-labels --okx` SHALL download the newest address file linked from OKX's proof-of-reserves page, or import a local zip given with `--okx-file`, and SHALL store only addresses that carry an ownership signature and pass their chain's checksum. It SHALL replace the previous OKX set in one transaction, so a failed import keeps the old set. A local file's path SHALL be recorded only by its file name.

#### Scenario: Importing a downloaded zip
- **WHEN** the user runs `chainrecon update-labels --okx-file ~/Downloads/por.zip`
- **THEN** the labels' source names "local copy por.zip", not the full path

#### Scenario: Staking keys in the file
- **WHEN** the file lists ETH validator public keys (98 characters)
- **THEN** they are skipped and counted in the summary

### Requirement: Every label can be checked
`chainrecon labels audit` SHALL validate every `known.json` address with its chain's checksum and report invalid ones, and SHALL report labels without a recorded source. `chainrecon labels why ADDRESS` SHALL show the label's name, type, source, kind of source and its strength (self-published and official lists 3, explorer tags and research 2, community 1, none 0), and SHALL warn when no source is recorded.

#### Scenario: Unsourced label
- **WHEN** the user runs `labels why` on a label with no source
- **THEN** the output shows "none recorded" and advises verifying the claim independently
