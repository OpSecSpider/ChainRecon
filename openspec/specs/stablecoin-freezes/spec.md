# stablecoin-freezes Specification

## Purpose
What ChainRecon tells an investigator about stablecoin issuer blacklists (Tether USDT, Circle USDC): where each freeze fact comes from, how it is dated and worded, how stored and live readings combine, and that a freeze is a fact about an address, not evidence of wrongdoing.

## Requirements
### Requirement: A freeze is a fact, not a label
A stablecoin blacklist entry SHALL be shown as a fact naming the issuer, token and chain ("blacklisted by Tether (USDT on Tron)"). It SHALL NOT set or change an address's label, label type, risk score or trace decision, and SHALL NOT be worded as wrongdoing.

#### Scenario: Frozen address with no label
- **WHEN** an address has no label and the local database records that Tether blacklisted it
- **THEN** `labels why` shows no label and lists "blacklisted by Tether (USDT on Tron)", and the address's risk is the same as without the fact

#### Scenario: Frozen exchange wallet
- **WHEN** an address labelled as an exchange is on Circle's blacklist
- **THEN** it keeps the exchange label and type, and the freeze is listed beside it as a fact

#### Scenario: Live freeze in the assessment
- **WHEN** the live contract check finds the subject frozen by Tether
- **THEN** the assessment lists the signal "frozen by issuer" with weight 0, and the score is the same as if the address were not frozen

### Requirement: Freeze facts name their source and date
Each stored freeze fact SHALL name the dataset it came from and the date of that dataset's snapshot, and SHALL say that it was not checked live. Where the source gives no date of the freeze itself, no freeze date SHALL be shown or guessed.

#### Scenario: Snapshot without freeze date
- **WHEN** wallet-attribution, built on 2026-10-01 and downloaded on 2026-11-19, lists an address as blacklisted by Tether
- **THEN** the fact reads "blacklisted by Tether (USDT on Tron) per wallet-attribution, snapshot 2026-10-01 (downloaded 2026-11-19); not checked live" and no freeze date appears

### Requirement: Only current blacklists are stored
Freeze facts SHALL come only from a source that rebuilds the issuer's current blacklist with unfreezes applied. Historical blacklist tags SHALL be skipped and counted.

#### Scenario: GraphSense blacklist tag
- **WHEN** a GraphSense TagPack tags an address `black_list`
- **THEN** no freeze fact is stored for it from that tag, and the GraphSense line counts it as skipped

### Requirement: Live reading wins over the stored fact
When the live issuer check ran for an address, its result SHALL be shown as the current state. A stored fact that disagrees SHALL be shown as history ("listed as blacklisted by Circle on 2026-10-01; not frozen now"). When the live check did not run or failed (offline, node unreachable, unsupported chain), the stored fact SHALL be shown with its snapshot wording and the reason the live check is missing.

#### Scenario: Offline case file
- **WHEN** `report` runs with `--offline` for a subject the database lists as blacklisted by Tether
- **THEN** the case file says "blacklisted by Tether (USDT on Tron) per wallet-attribution, snapshot 2026-10-01; not checked live: working offline"

#### Scenario: Unfrozen since the snapshot
- **WHEN** the live check finds the subject not frozen by Circle and the database lists it as blacklisted by Circle
- **THEN** the case file shows it as not frozen now and adds "listed as blacklisted by Circle per wallet-attribution, snapshot 2026-10-01"

### Requirement: Freeze facts across the case file
Case files (Markdown, HTML, JSON) SHALL list the stored freeze facts of every address they show a label or label provenance for (subject, graph nodes, attribution findings, counterparties) in a "Stablecoin blacklists" section, one line per address and issuer. JSON SHALL carry them as structured fields (issuer, token, chain, dataset, snapshot date, download date). Facts from a dataset hidden on this machine SHALL NOT be shown.

#### Scenario: Frozen counterparty
- **WHEN** a case file's counterparty is on Tether's stored blacklist
- **THEN** the "Stablecoin blacklists" section lists that address with "blacklisted by Tether (USDT on Ethereum)" and its source line, and the JSON has the same fact under that address

#### Scenario: Hidden dataset
- **WHEN** the user ran `labels hide ADDRESS wallet-attribution`
- **THEN** no freeze fact from wallet-attribution is shown for that address in `labels why` output other than as "hidden on this machine", nor in case files
