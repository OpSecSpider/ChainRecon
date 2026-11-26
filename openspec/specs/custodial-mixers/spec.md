# custodial-mixers Specification

## Purpose
Custodial Bitcoin mixers (Blender.io, Sinbad, ChipMixer, Bitcoin Fog) as curated records with cited sources. Their seeds are only addresses that an official sanctions list or a primary document attributes to them. Their wallets are grown as stored common-input clusters within stated caps, and the members are shown as `mixer-cluster` leads, never as labels or risk.

## Requirements

### Requirement: Curated custodial mixer records
ChainRecon SHALL ship curated entity records for Blender.io, Sinbad, ChipMixer and Bitcoin Fog. Each SHALL have category `mixing_service`, `risk: "mixer"` with a non-empty `risk_source`, and a `mixer` block with the chains, when and how the service ended (sanctioned, seized or closed) with a source URL, and the documents checked for addresses.

#### Scenario: Record fields
- **WHEN** `labels entity blender` runs
- **THEN** it shows Blender.io with category `mixing_service`, how and when it ended with its source, and the risk flag with its source

### Requirement: Sanctioned mixer addresses get the mixer entity
The Blender.io and Sinbad records SHALL be `same_as` their OpenSanctions holder ids, so an address listed for that holder has the mixer as its entity. A record SHALL NOT be joined to another mixer's record by a successor claim.

#### Scenario: Sanctioned Blender.io address
- **WHEN** an address imported from `os-us_ofac_sdn` has holder `NK-KufmBdWzVt6DBj8Ertkgoh`
- **THEN** `/api/label` returns `entity` with the name Blender.io and the curated record's id, and the label type stays `sanctioned`

### Requirement: List seeds come from the local sanctions import
A mixer's list seeds SHALL be the addresses in official sanctions lists imported on this machine whose holder is `same_as` the mixer's record, read at run time and never copied into the repository. Rows from lists without a holder SHALL NOT make a seed. Without an import the mixer SHALL show "no list seeds: run update-labels --opensanctions".

#### Scenario: No sanctions import
- **WHEN** `mixers show blender` runs on a machine where `update-labels --opensanctions` never ran
- **THEN** it shows no list seeds with the hint to run `update-labels --opensanctions` and makes no request

### Requirement: Document seeds cite a primary document
A document seed SHALL be a `known.json` entry of type `mixer` with the mixer's entity, `source_kind` `court` or `government`, and a `source` naming the court or law-enforcement document that prints the address. A mixer with no seeds of either kind SHALL show "no published addresses found" with the documents checked.

#### Scenario: Document seed
- **WHEN** a `known.json` entry has type `mixer`, entity `cr:chipmixer` and a court-document source
- **THEN** `mixers show chipmixer` lists the address with that source, and its shown label is type `mixer`

### Requirement: Mixer list command
`mixers list` SHALL show each catalogue mixer with its name, how and when it ended, its seed counts by source kind, and its stored cluster's size, confidence, completeness or stop reason and date, or "no stored cluster".

#### Scenario: Before any growth
- **WHEN** `mixers list` runs and no seeded cluster is stored
- **THEN** every mixer row says "no stored cluster" and the command makes no request

### Requirement: Mixer show command
`mixers show NAME` SHALL show the record's sources, every seed with its basis (seeds no longer listed marked "gone") and the stored cluster with its first 50 members by distance (`--show N`). `--json` SHALL print the same with `seeded_from` and `seeds`. An unknown NAME SHALL exit with an error listing the catalogue names.

#### Scenario: Unknown mixer
- **WHEN** `mixers show helix` runs and Helix is not in the catalogue
- **THEN** it exits with an error naming Blender.io, Sinbad, ChipMixer and Bitcoin Fog

### Requirement: Seeded mixer clusters
`mixers grow NAME` SHALL grow one common-input cluster per chain from all of the mixer's seeds. Seeds SHALL start at distance 0, and unread seeds SHALL be read before other members. Every member SHALL record its distance from the nearest seed and its linking transaction. The cluster SHALL carry `kind: heuristic`, method `common-input`, `seeded_from` with the mixer's id and name, and a confidence by the address-clusters rules whose reason names the seed sources.

#### Scenario: Two seeds and a co-signer
- **WHEN** seed S1 co-signs inputs with address A in an ordinary transaction and seed S2 shares nothing with S1
- **THEN** the stored cluster has S1 and S2 at distance 0 and A at distance 1 via that transaction

### Requirement: What a seeded growth expands
In a seeded growth, a member that is a seed of this mixer or a member of its cluster SHALL be expanded. A member whose shown label is another service (exchange, service, another mixer, DEX, bridge) SHALL be kept but not expanded, and the output SHALL name it. The 2,000-address probable-service stop SHALL NOT apply.

#### Scenario: Exchange met during growth
- **WHEN** a member of Blender.io's cluster co-signs with an address labelled Binance (exchange)
- **THEN** the Binance address is kept, its history is not read, and the cluster is incomplete with "reaches Binance (exchange) — not expanded"

### Requirement: Seeded growth is capped
`mixers grow` SHALL read at most `--max-reads` member histories a run (default 25, maximum 500) and keep at most `--max-addresses` addresses (default 2,000, maximum 10,000). A value above the maximum SHALL be refused before any read.

#### Scenario: Cap above the maximum
- **WHEN** `mixers grow blender --max-addresses 20000` runs
- **THEN** it exits with an error naming the maximum of 10,000 and reads nothing

### Requirement: Reaching a cap is reported
When a cap stops a seeded growth, the output SHALL state the cap, how many seeds and members are left unread, and that a later run grows the cluster, and the cluster SHALL be incomplete. A member whose history is longer than 500 transactions SHALL be marked cut, and the cluster SHALL then be incomplete.

#### Scenario: Reads cap with unread seeds
- **WHEN** Blender.io has 45 seeds and `mixers grow blender` runs with the defaults
- **THEN** it reads 25 seeds, stops with "stopped after 25 histories read — 20 seeds and N members not read yet; run again to grow", and the stored cluster is incomplete

### Requirement: Seeded clusters are stored and grown incrementally
A seeded cluster SHALL be stored in `~/.chainrecon/transfers.sqlite` with its mixer's id and its seeds with their sources. A later `mixers grow` SHALL read only unread seeds and members unless `--fresh` is given. A seed added to a source after the last run SHALL join at distance 0. A seed no longer in its source SHALL stay a member shown as "gone".

#### Scenario: Second run
- **WHEN** the first run read 25 of 45 seeds and `mixers grow blender` runs again
- **THEN** it reads the remaining 20 seeds first and none of the 25 already read

### Requirement: Seeded clusters offline
Under `--offline`, `mixers grow` and `mixers show` SHALL show only the stored cluster with its date and SHALL make no request.

#### Scenario: Offline grow
- **WHEN** `chainrecon --offline mixers grow blender` runs
- **THEN** it shows the stored cluster with its date, says it is offline, and makes no request

### Requirement: Mixer cluster members are leads, never labels
A member of a seeded mixer cluster that is not itself a seed SHALL keep its own shown label, type and risk categories. It SHALL be shown as a lead with `kind: heuristic`, method `mixer-cluster`, the mixer's name, its distance, linking transaction, the cluster's confidence and the seed source, under the label in `label` and `profile`, and as `heuristics` in `/api/label` and `/api/profile`.

#### Scenario: Label JSON
- **WHEN** `/api/label` is asked about an unlabelled member of Blender.io's cluster
- **THEN** `label` and `risk_categories` are those of the address alone, and `heuristics` holds one entry with method `mixer-cluster` and the mixer's name

### Requirement: Mixer leads in traces and graphs
A trace that reaches a member of a seeded mixer cluster SHALL show the finding "funds reach a probable <mixer> wallet (heuristic)" without changing what it follows. `/api/cluster` and `/api/graph-facts` SHALL carry `seeded_from`, and the side panel and graph tooltips SHALL say "<mixer> mixer cluster (heuristic)".

#### Scenario: Unlabelled member in a trace
- **WHEN** a trace reaches an unlabelled address at distance 2 in Blender.io's stored cluster
- **THEN** the trace shows the finding with method `mixer-cluster`, the address keeps type `unknown` with no risk category, and the trace continues past it as before

### Requirement: Mixer leads need no network
`label`, `trace`, `/api/cluster` and `/api/graph-facts` SHALL read mixer leads only from stored clusters. They SHALL NOT grow a seeded cluster or make a request for it, also outside `--offline`.

#### Scenario: Graph facts
- **WHEN** `/api/graph-facts` is asked about 100 addresses, three of them in Blender.io's stored cluster
- **THEN** those three carry `cluster.seeded_from` with Blender.io and no fetcher is called
