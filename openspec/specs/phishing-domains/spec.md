# phishing-domains Specification

## Purpose
Victims report phishing as a website, not an address. ChainRecon keeps two lists of phishing domains on the user's machine, MetaMask's eth-phishing-detect and ScamSniffer's crypto-phishing blocklist, and answers offline whether a domain, a domain in a token's name or a domain in a case's notes is listed, allowlisted, disputed between the lists or a look-alike of a well-known site, always naming each list that matched and its date. A domain verdict is a fact about a website: it never labels an address or changes a risk score, and no domain is sent anywhere.

## Requirements

### Requirement: Phishing domain list is downloaded with provenance
`update-labels` SHALL download MetaMask's eth-phishing-detect `config.json` and ScamSniffer's `blacklist/domains.json` from raw.githubusercontent.com and store each list's entries locally with its source, download date and licence. ChainRecon SHALL NOT ship either list.

#### Scenario: Successful download
- **WHEN** `update-labels` runs and both lists download
- **THEN** it prints "MetaMask eth-phishing-detect: N blocked domains" and "ScamSniffer: M blocked domains" and replaces both previous copies

### Requirement: Each list is checked and replaced on its own
A download that fails, exceeds 50 MB or fails its list's checks SHALL leave that list's previous copy in place, SHALL NOT change the other list's copy, and SHALL print the reason. MetaMask's list SHALL be version 2 with at least 10,000 blocked domains; ScamSniffer's SHALL be a JSON array with at least 100,000 entries.

#### Scenario: Truncated list
- **WHEN** the downloaded MetaMask list has 500 blocked domains
- **THEN** the previous MetaMask copy stays and the line says the list was refused as too short

#### Scenario: One source fails
- **WHEN** the ScamSniffer download returns HTTP 404 and the MetaMask list downloads
- **THEN** the previous ScamSniffer copy stays, the MetaMask copy is replaced, and the ScamSniffer line names the error

### Requirement: Domain lookup is local and follows the list's rules
`domain check` SHALL accept domains or URLs, normalise each to a host, and answer from the local copies only. Each answer SHALL name every list that matched, its download date and the entry it matched. No domain SHALL be sent over the network.

#### Scenario: No list
- **WHEN** neither list was ever downloaded
- **THEN** `domain check` says "phishing domain lists not downloaded: run chainrecon update-labels" and makes no request

#### Scenario: One list missing
- **WHEN** only the MetaMask list was downloaded and `domain check example-unknown.xyz` runs
- **THEN** it answers not on the list and says the ScamSniffer list is not downloaded

#### Scenario: Too many inputs
- **WHEN** `domain check` is given 1,001 inputs
- **THEN** it is refused before any lookup

### Requirement: Lists are matched in a fixed order
A host or parent on MetaMask's allowlist SHALL answer allowlisted when no other list blocks it, and disputed when another list blocks it. Otherwise a host or parent blocked by any list SHALL answer blocked, then a matching path entry blocked page, then a look-alike (the host without its TLD and a leading `www.` within MetaMask's tolerance of a fuzzy target without its TLD), otherwise not on the lists.

#### Scenario: Subdomain of a blocked domain
- **WHEN** `x.app` is blocked and `domain check https://login.x.app/claim` runs
- **THEN** it answers "known phishing domain" and names `x.app` as the matched entry

#### Scenario: Blocked by both lists
- **WHEN** `claim-x.app` is on MetaMask's blocklist and on ScamSniffer's list
- **THEN** `domain check claim-x.app` answers known phishing domain naming both lists with their download dates

#### Scenario: Blocked by ScamSniffer only
- **WHEN** `airdrop-y.pages.dev` is on ScamSniffer's list and not on MetaMask's
- **THEN** `domain check airdrop-y.pages.dev` answers known phishing domain naming ScamSniffer only, and `domain check pages.dev` answers not on the lists

#### Scenario: Allowlist wins
- **WHEN** `x.app` is blocked by MetaMask, `safe.x.app` is allowlisted by MetaMask, and ScamSniffer lists neither
- **THEN** `domain check safe.x.app` answers allowlisted

#### Scenario: Lists disagree
- **WHEN** `metamask.com` is allowlisted by MetaMask and on ScamSniffer's list
- **THEN** `domain check metamask.com` answers disputed, naming ScamSniffer as listing it and MetaMask as allowlisting it

#### Scenario: Look-alike
- **WHEN** `opensea.io` is a fuzzy target with tolerance 1 and `domain check opensee.io` runs
- **THEN** it answers "looks like opensea.io (possible impersonation; not on the list)"

#### Scenario: Same name under another TLD
- **WHEN** `opensea.io` is a fuzzy target and allowlisted, and `domain check opensea.xyz` runs
- **THEN** it answers look-alike of opensea.io, while `domain check opensea.io` answers allowlisted

#### Scenario: Path entry
- **WHEN** `sites.google.com/view/abc` is on the blocklist
- **THEN** `domain check https://sites.google.com/view/abc/home` answers "known phishing page" and `domain check sites.google.com` answers not on the lists

### Requirement: Absence is not a clean bill
A domain on no list SHALL be reported as "not on the lists", with the note that a site missing from them may still be phishing and that ScamSniffer's public list lags by 7 days. A list older than 30 days SHALL be reported with its name and age.

#### Scenario: Unlisted domain
- **WHEN** `domain check example-unknown.xyz` runs and the domain is on no list
- **THEN** the answer says it is not on the lists, that this does not show the site is safe, and that ScamSniffer's list lags by 7 days

### Requirement: Domains in token names are checked
When a token's name or symbol contains a domain, ChainRecon SHALL check it against the local lists. A token whose name contains a domain blocked by any list SHALL be treated as junk with a reason naming the domain and every list that blocks it, even when its TLD is not one the link-bait rule knows. A disputed domain SHALL NOT by itself make a token junk. Without a downloaded list, token junk decisions SHALL be as before.

#### Scenario: Link bait to a blocked domain
- **WHEN** a token named "USDT - usdtunlock.com" is listed and `usdtunlock.com` is blocked by MetaMask only
- **THEN** its reason reads "link in its name (usdtunlock.com) — known phishing domain (MetaMask eth-phishing-detect)"

#### Scenario: TLD outside the link pattern
- **WHEN** a token named "claim at xyz-airdrop.dev" is listed and `xyz-airdrop.dev` is blocked by ScamSniffer
- **THEN** it is hidden as junk with a reason naming the blocked domain and ScamSniffer

#### Scenario: Disputed domain in a name
- **WHEN** a token named "visit metamask.com" is listed and `metamask.com` is disputed
- **THEN** the domain alone does not make the token junk

### Requirement: Domains in case notes are listed
`case show` and `case export` SHALL list the distinct domains found in the case's notes and address notes, at most 200, each with its verdict, the lists that matched and where it was found; blocked, look-alike and disputed domains first. The case file SHALL show each domain as escaped text, never as a link, and SHALL fetch nothing.

#### Scenario: Victim's report in a note
- **WHEN** a case note says "connected wallet at https://claim-x.app" and `claim-x.app` is blocked by ScamSniffer
- **THEN** `case show` lists `claim-x.app` as a known phishing domain listed by ScamSniffer, found in that note

### Requirement: A domain verdict is not an address label
A domain verdict SHALL NOT create or change a label, a label type or a risk score of any address, and SHALL NOT appear in `labels why`. Its wording SHALL describe the website as listed by its source and SHALL NOT call any person or wallet criminal.

#### Scenario: Wallet that received link bait
- **WHEN** a wallet holds a token whose name links to a blocked domain
- **THEN** the wallet's labels and risk score are the same as without the list
