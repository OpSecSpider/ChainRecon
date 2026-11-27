# phishing-domains Specification

## Purpose
Victims report phishing as a website, not an address. ChainRecon keeps MetaMask's eth-phishing-detect list of phishing domains on the user's machine and answers offline whether a domain, a domain in a token's name or a domain in a case's notes is listed, allowlisted or a look-alike of a well-known site, always naming the list and its date. A domain verdict is a fact about a website: it never labels an address or changes a risk score, and no domain is sent anywhere.

## Requirements

### Requirement: Phishing domain list is downloaded with provenance
`update-labels` SHALL download MetaMask's eth-phishing-detect `config.json` from raw.githubusercontent.com and store its blocklist, allowlist and fuzzylist locally with the download date, the list's version and its licence. A download that fails, exceeds 50 MB, is not version 2 or has fewer than 10,000 blocked domains SHALL leave the previous copy in place and print the reason. ChainRecon SHALL NOT ship the list.

#### Scenario: Successful download
- **WHEN** `update-labels` runs and the list downloads
- **THEN** it prints "MetaMask eth-phishing-detect: N blocked domains" and replaces the previous copy

#### Scenario: Truncated list
- **WHEN** the downloaded list has 500 blocked domains
- **THEN** the previous copy stays and the line says the list was refused as too short

### Requirement: Domain lookup is local and follows the list's rules
`domain check` SHALL accept domains or URLs, normalise each to a host, and answer from the local copy only: allowlisted (the host or a parent) before blocked (the host or a parent) before look-alike (the host without its TLD and a leading `www.` within the list's tolerance of a fuzzy target without its TLD), otherwise not on the list. Each answer SHALL name the list, its download date and the entry matched. No domain SHALL be sent over the network.

#### Scenario: Subdomain of a blocked domain
- **WHEN** `x.app` is blocked and `domain check https://login.x.app/claim` runs
- **THEN** it answers "known phishing domain" and names `x.app` as the matched entry

#### Scenario: Allowlist wins
- **WHEN** `x.app` is blocked and `safe.x.app` is allowlisted
- **THEN** `domain check safe.x.app` answers allowlisted

#### Scenario: Look-alike
- **WHEN** `opensea.io` is a fuzzy target with tolerance 1 and `domain check opensee.io` runs
- **THEN** it answers "looks like opensea.io (possible impersonation; not on the list)"

#### Scenario: Same name under another TLD
- **WHEN** `opensea.io` is a fuzzy target and allowlisted, and `domain check opensea.xyz` runs
- **THEN** it answers look-alike of opensea.io, while `domain check opensea.io` answers allowlisted

#### Scenario: Path entry
- **WHEN** `sites.google.com/view/abc` is on the blocklist
- **THEN** `domain check https://sites.google.com/view/abc/home` answers "known phishing page" and `domain check sites.google.com` answers not on the list

#### Scenario: No list
- **WHEN** the list was never downloaded
- **THEN** `domain check` says "phishing domain list not downloaded: run chainrecon update-labels" and makes no request

#### Scenario: Too many inputs
- **WHEN** `domain check` is given 1,001 inputs
- **THEN** it is refused before any lookup

### Requirement: Absence is not a clean bill
A domain not on the list SHALL be reported as "not on the list", with the note that a site missing from the list may still be phishing. A list older than 30 days SHALL be reported with its age.

#### Scenario: Unlisted domain
- **WHEN** `domain check example-unknown.xyz` runs and the domain is on no list
- **THEN** the answer says it is not on the list and that this does not show the site is safe

### Requirement: Domains in token names are checked
When a token's name or symbol contains a domain, ChainRecon SHALL check it against the local list. A token whose name contains a blocked domain SHALL be treated as junk with a reason naming the domain and the list, even when its TLD is not one the link-bait rule knows. Without a downloaded list, token junk decisions SHALL be as before.

#### Scenario: Link bait to a blocked domain
- **WHEN** a token named "USDT - usdtunlock.com" is listed and `usdtunlock.com` is blocked
- **THEN** its reason reads "link in its name (usdtunlock.com) — known phishing domain (MetaMask eth-phishing-detect)"

#### Scenario: TLD outside the link pattern
- **WHEN** a token named "claim at xyz-airdrop.dev" is listed and `xyz-airdrop.dev` is blocked
- **THEN** it is hidden as junk with a reason naming the blocked domain

### Requirement: Domains in case notes are listed
`case show` and `case export` SHALL list the distinct domains found in the case's notes and address notes, at most 200, each with its verdict and where it was found, blocked and look-alike domains first. The case file SHALL show each domain as escaped text, never as a link, and SHALL fetch nothing.

#### Scenario: Victim's report in a note
- **WHEN** a case note says "connected wallet at https://claim-x.app" and `claim-x.app` is blocked
- **THEN** `case show` lists `claim-x.app` as a known phishing domain found in that note

### Requirement: A domain verdict is not an address label
A domain verdict SHALL NOT create or change a label, a label type or a risk score of any address, and SHALL NOT appear in `labels why`. Its wording SHALL describe the website as listed by its source and SHALL NOT call any person or wallet criminal.

#### Scenario: Wallet that received link bait
- **WHEN** a wallet holds a token whose name links to a blocked domain
- **THEN** the wallet's labels and risk score are the same as without the list
