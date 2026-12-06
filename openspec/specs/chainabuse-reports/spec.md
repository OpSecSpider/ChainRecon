# chainabuse-reports Specification

## Purpose
Victim reports from Chainabuse (TRM Labs) for one address or domain, asked only when the user asks with their own `CHAINABUSE_KEY`: a free key allows 10 calls a month and the terms allow personal, non-commercial use only, so answers are kept on the user's machine, calls are counted against a local monthly budget, and a report becomes a label only when a trusted contributor made it and no other source labels the address.

## Requirements

### Requirement: Chainabuse is asked only on request
ChainRecon SHALL call the Chainabuse API only from `chainrecon chainabuse` and the web UI's check button, only when `CHAINABUSE_KEY` is set, and SHALL answer every other lookup from the answers stored in `~/.chainrecon/chainabuse.sqlite`.

#### Scenario: Trace does not spend calls
- **GIVEN** `CHAINABUSE_KEY` is set
- **WHEN** the user runs `chainrecon trace 0x… --chain eth`
- **THEN** api.chainabuse.com is not contacted, and a stored answer for a shown address is displayed

#### Scenario: Stored answer reused
- **GIVEN** an answer for the address is stored
- **WHEN** the user runs `chainrecon chainabuse ADDRESS` without `--refresh`
- **THEN** the stored answer is shown with the time it was asked, and no request is sent

### Requirement: Monthly budget
ChainRecon SHALL count Chainabuse calls per UTC calendar month and SHALL NOT send a request once the count reaches `CHAINRECON_CHAINABUSE_MONTHLY` (default 10), saying when the month resets. Every answer SHALL say how many calls are left.

#### Scenario: Budget used up
- **GIVEN** 10 calls were made this month
- **WHEN** the user asks for a new address
- **THEN** the command stops before any request and names the reset date

#### Scenario: Refused call still counts
- **WHEN** Chainabuse answers HTTP 403
- **THEN** the call is counted, its reason is shown and nothing is stored as an answer

### Requirement: Reports become a label only from a trusted contributor
A stored Chainabuse answer SHALL be shown as a fact naming report count, categories and trusted count. It SHALL give a `community` label of type scam, with Chainabuse as source, only when at least one report has `trusted: true` and the address has no label from a stronger source.

#### Scenario: Untrusted reports only
- **GIVEN** the stored answer has two reports, none from a trusted contributor
- **WHEN** the address is shown
- **THEN** the reports are listed as a fact and the address's risk category is unchanged

#### Scenario: Trusted report on an unlabelled address
- **GIVEN** a stored report from a trusted contributor and no other label
- **WHEN** the address is shown
- **THEN** it carries a `community` scam label naming Chainabuse

### Requirement: Reports stay on the user's machine
Stored Chainabuse reports SHALL NOT be written to `labels/known.json`, label updates or graph exports. A case file SHALL carry the count, categories, dates, losses and links to the reports on chainabuse.com, and SHALL NOT carry report descriptions.

#### Scenario: Case file
- **GIVEN** a stored answer with descriptions
- **WHEN** the user writes a case file for the address
- **THEN** the case file links each report and contains none of the descriptions
