# address-labels Specification

## Purpose

A label is a claim about who controls an address ("Binance reserve wallet", "Tornado Cash", "phishing"). Acted on, it can get an exchange account frozen or send a victim to the wrong company, so every label must come from a recorded source, be checkable, and never be invented from a name an address owner gave themselves.

## Requirements

### Requirement: Source priority
A lookup SHALL answer from the first source that knows the address, in this order: the curated set shipped in `labels/known.json`; the imported lists and the built-in law-enforcement citations of the hack catalogue (`hacks-le`, official tier, after the FBI Lazarus list), where a sanctions row wins over another official row; addresses known only by prefix and suffix (`labels/partial.json`); the downloaded OKX proof-of-reserves set; cached tonapi names (TON) or cached Tronscan tags (Tron).

#### Scenario: Curated label beats an imported one
- **WHEN** an address is in `known.json` and in the imported phishing list
- **THEN** `chainrecon label ADDRESS` shows the `known.json` name

#### Scenario: Sanctions row beats a catalogue citation
- **WHEN** an address is in `os-us_ofac_sdn` and in a law-enforcement block of the hack catalogue
- **THEN** the OFAC row is the shown label and the address still has the `hack` category from `hacks-le`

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
Each label SHALL have one type with a weight: sanctioned 100, mixer 90, scam 85, bridge 40, exchange 20, dex, service and unknown 0. The risk score SHALL be the maximum of that weight and the weights of the address's risk categories (spec risk-scoring). An unlabelled address SHALL be reported as unknown with risk 0 together with the sanctions screening state, which the tool SHALL NOT present as a clearance.

#### Scenario: Unlabelled address
- **WHEN** the user runs `chainrecon label` on an address no source knows and sanctions lists imported on 2026-11-20 are stored
- **THEN** the output says "Unknown address — no label, risk 0/100; sanctions lists from 2026-11-20"

#### Scenario: Type weight is the floor
- **WHEN** an address is labelled `bridge` and has no risk category
- **THEN** its risk score is 40, as before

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

### Requirement: Imported labels keep provenance
Every label imported from an open dataset SHALL record the dataset name, the upstream source or reference the dataset cites for it (when given), the dataset's licence, the import date, and a confidence. `chainrecon labels why ADDRESS` SHALL show these fields for every source that knows the address, not only the one whose label is shown.

#### Scenario: Address known to two datasets
- **WHEN** an address is listed by both GraphSense TagPacks and eth-labels
- **AND** the user runs `chainrecon labels why ADDRESS`
- **THEN** both entries are shown, each with its dataset, upstream source, licence, import date and confidence

#### Scenario: Dataset gives no upstream source
- **WHEN** an imported label has no upstream source in its dataset
- **THEN** `labels why` shows the dataset and "no upstream source cited"

#### Scenario: Case file shows a weak label
- **WHEN** a case file (HTML, Markdown or JSON) or an evidence pack shows a label whose only source has strength 1
- **THEN** the label is marked "weak source" where it is shown
- **AND** the file names the label's dataset, upstream source, licence and import date

### Requirement: Attributions and heuristics stay apart
Results of heuristics (address clusters, common-funder links, gas clustering) SHALL NOT be stored or shown as labels. Wherever both appear (terminal, `/api/*` JSON, case files), a heuristic result SHALL be marked as heuristic and name its method.

#### Scenario: Clustered address without a label
- **WHEN** a heuristic groups an unlabelled address with a labelled exchange address
- **THEN** the unlabelled address stays unlabelled
- **AND** the report shows the grouping as heuristic with its method

### Requirement: Imported label text is shown as text
Names, categories and upstream URLs from imported datasets SHALL be treated as untrusted text: escaped in HTML, unable to open raw HTML, a link or a table cell in Markdown, shown as text in the terminal, and unable to start a formula in CSV. URLs from datasets SHALL be shown as text, not as links.

#### Scenario: Label with markup and a formula
- **WHEN** an imported label is named `<script>alert(1)</script>` and another `=HYPERLINK("https://evil.example","x")`
- **AND** the user saves a case file, an evidence pack and a CSV export showing them
- **THEN** the HTML shows the name as text and holds no `<script>` element
- **AND** the CSV cell starts with an apostrophe, so a spreadsheet shows it as text

### Requirement: Wrong labels can be disputed
The README SHALL state that a label is what a named source says, not evidence of wrongdoing, and how to report a wrong label through an issue template (address, label, public counter-evidence). A curated label marked `disputed` in `known.json` SHALL be shown as disputed, with its reason, and SHALL NOT set a risk score or a trace decision until reviewed.

#### Scenario: Disputed curated label
- **WHEN** a `known.json` entry of type `scam` carries `"disputed": {"reason": "…", "issue": "#12"}`
- **AND** the user runs `chainrecon label ADDRESS` or saves a case file for it
- **THEN** the label is shown as "Name (disputed)" with the dispute
- **AND** the risk score is 0 and the type is `unknown`

### Requirement: Imported labels can be hidden locally
A user SHALL be able to hide an imported label on their machine. A hidden label SHALL NOT be shown or set risk, SHALL survive `update-labels`, and SHALL stay listed as hidden in `labels why` and case files. The one exception SHALL be a hidden row of a current official sanctions list: it still gives its sanctions, DPRK or terrorism risk category, marked hidden (spec risk-scoring).

#### Scenario: Hidden imported label
- **WHEN** the user runs `chainrecon labels hide ADDRESS --dataset graphsense-tagpacks --reason "…"`
- **THEN** that dataset's label is no longer shown for the address and the next source's label is
- **AND** `labels why` lists the hidden row as "hidden on this machine" with the reason
- **AND** the next `update-labels` does not bring it back

#### Scenario: Hidden sanctions row
- **WHEN** the user hides the `ofac-0xb10c` row of an address
- **THEN** that row's label is not shown, but the risk score stays 100 with category `sanctions` marked "(hidden on this machine)"

### Requirement: Freeze facts travel with their list
Stablecoin-blacklist facts that an imported list carries SHALL be stored with that list and replaced together with it by `chainrecon update-labels`. The list's line SHALL state how many it kept per issuer, and they SHALL NOT be counted as labels.

#### Scenario: Freeze facts reported apart from labels
- **WHEN** the wallet-attribution download contains 9,000 Tether and 500 Circle blacklist rows on traced chains
- **THEN** its line prints the number of labelled addresses, then "kept 9000 Tether and 500 Circle blacklist entries as facts (not labels)", and the label count does not include them

#### Scenario: Unfrozen address dropped on refresh
- **WHEN** an address listed as blacklisted by Circle is absent from the next wallet-attribution download
- **THEN** after `update-labels` no stored freeze fact for it remains

### Requirement: Frozen upstream lists are described as frozen
The imported ScamSniffer address dataset SHALL be described in its label source and in `update-labels` as not updated upstream since February 2024. Its labels and risk weight SHALL stay as they are.

#### Scenario: Why an address is labelled
- **WHEN** `labels why` runs on an address from ScamSniffer's `address.json`
- **THEN** the source line says the list has not been updated upstream since February 2024, and the label and risk score are the same as before

### Requirement: BitcoinHeist ransomware addresses on request
`chainrecon update-labels --bitcoinheist` SHALL download the BitcoinHeist dataset from UCI and store each Bitcoin address whose label is a ransomware family as an imported label in dataset `bitcoinheist`: name "Ransomware: <Family>", category `ransomware: <Family>` with the study prefix removed, the study as upstream, licence CC BY 4.0, strength weak, and the latest date the dataset saw the address. Rows labelled `white` SHALL NOT be stored, and the downloaded file SHALL NOT be kept.

#### Scenario: First import
- **WHEN** the user runs `chainrecon update-labels --bitcoinheist`
- **THEN** the output names the licence and citation and the number of ransomware addresses stored
- **AND** `chainrecon labels why` on a stored address shows "Ransomware: CryptoWall" from dataset `bitcoinheist`, upstream "BitcoinHeist (Padua study)", marked weak

#### Scenario: Risk
- **WHEN** an address carries only a `bitcoinheist` label
- **THEN** its risk shows the `ransomware` category, as a Ransomwhere label would

#### Scenario: Oversized download
- **WHEN** the server announces or sends more than 300 MB
- **THEN** the import stops, the partial file is deleted and the previous `bitcoinheist` labels stay

### Requirement: BitcoinHeist stays until dropped
Plain `update-labels` SHALL neither download nor remove the `bitcoinheist` dataset. `update-labels --bitcoinheist --drop` SHALL remove it without downloading; `--drop` without a dataset flag SHALL be refused. A failed or malformed download SHALL keep the previous dataset and print the error.

#### Scenario: Plain update keeps it
- **WHEN** the user runs `chainrecon update-labels` without `--bitcoinheist` after an import
- **THEN** archive.ics.uci.edu is not contacted and the `bitcoinheist` labels stay

#### Scenario: Drop
- **WHEN** the user runs `chainrecon update-labels --bitcoinheist --drop`
- **THEN** the `bitcoinheist` labels and dataset row are removed and nothing is downloaded

#### Scenario: Not a zip
- **WHEN** the download is not a zip holding `BitcoinHeistData.csv` with the expected header
- **THEN** the error is printed and the previous `bitcoinheist` labels stay

### Requirement: XRP addresses from existing lists
Lists ChainRecon already imports SHALL keep their XRP addresses as `xrp` labels once XRP is traced: the 0xB10C OFAC `XRP` ticker, GraphSense TagPacks with currency `XRP`, OpenSanctions wallets with currency XRP, and XRP entries of the Binance and HTX proof-of-reserves lists in the shipped label file. Each address SHALL pass the classic-address checksum; X-addresses SHALL be stored as their classic address. Destination tags in a list SHALL NOT be stored as part of the key.

#### Scenario: Sanctioned XRP address
- **WHEN** `update-labels` runs and the OFAC XRP list holds `rnXyVQzgxZe7TR1EPzTkGj2jxH4LMJYh66`
- **THEN** that address is `sanctioned` on `xrp`, and the summary no longer counts the XRP ticker as skipped

#### Scenario: Exchange reserve wallet
- **WHEN** the shipped label file is refreshed with `tools/refresh_por.py` and Binance's feed lists an address on network `XRP`
- **THEN** it is stored as "Binance reserve wallet" on `xrp` with the feed as its source

#### Scenario: Invalid address under XRP
- **WHEN** a list holds a string under XRP that fails the checksum
- **THEN** it is skipped and counted, never stored

### Requirement: Exchange reserve labels follow the published lists
When the shipped label file is refreshed from an exchange's published reserve-wallet list with `tools/refresh_por.py`, every listed wallet on a chain ChainRecon reads SHALL be stored with the exchange's reserve-wallet name, type `exchange`, the exchange's entity, source kind `self-published`, and a source naming the list and the date it was read. Wallets on networks ChainRecon does not read SHALL NOT be added.

#### Scenario: Newly listed wallet
- **WHEN** Binance's feed lists a TON wallet that the shipped label file does not have, and the file is refreshed
- **THEN** the wallet looks up as "Binance reserve wallet" on `ton`, with the feed, its listing date and the fetch date as its source

#### Scenario: Network not read
- **WHEN** the feed lists an address only on a network ChainRecon does not read, such as `AVAXC`
- **THEN** the refresh does not add it

### Requirement: Delisted reserve wallets keep their label
A wallet labelled from an exchange's reserve-wallet list that is missing from the latest list SHALL keep its label, and its source SHALL say it was not in the latest list and is possibly retired.

#### Scenario: Wallet no longer listed
- **WHEN** a wallet labelled from Binance's feed is missing from the latest feed, and the file is refreshed
- **THEN** it keeps the label "Binance reserve wallet", and its source adds that it was not in the latest list, so possibly retired

### Requirement: OKX network names are all mapped
The OKX import SHALL map every network name OKX uses for a chain ChainRecon reads, including `ETH_`-prefixed spellings such as `ETH_LINEA`, and SHALL report how many rows it skipped because their network is one ChainRecon does not read, without naming those networks.

#### Scenario: Linea rows under ETH_LINEA
- **WHEN** `chainrecon update-labels --okx-file por.zip` imports a file whose Linea rows are named `ETH_LINEA`
- **THEN** those addresses are stored as OKX labels on linea

#### Scenario: A network ChainRecon does not read
- **WHEN** the file has rows on a network that is not mapped
- **THEN** the rows are not stored and the import summary gives their count
