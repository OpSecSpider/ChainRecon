# Design

## Context

- **Domain list today** (`labels/domains.py`, change `add-phishing-domains`): `phishing_domains (source, list, domain)` WITHOUT ROWID with lists `block`, `path`, `allow`, `fuzzy`; `phishing_sources` one row per source (title, url, licence, count, skipped, imported_at, version). Only source `metamask-eth-phishing-detect` exists. `_load()` reads every row into in-memory sets once per process; `_match()` applies allowlist → blocklist → path → fuzzy. `TITLE`, `URL`, `LICENCE` are module constants used in verdict text, `domain check --json`, `case_domains()` and the case file.
- **Source checked 2026-11-27.** `raw.githubusercontent.com/scamsniffer/scam-database/main/blacklist/domains.json`: JSON array of 363,424 distinct lower-case strings; no entry has a path; 1,492 are punycode, none non-ASCII; one has a port (`pqwnsa.top:448`) and fails ChainRecon's host check. After normalising, 363,131 distinct hosts. Commits to the file daily at 05:30 UTC ("update YYYY-MM-DD"). README: 7-day delay, GPL-3.0, false positives reported as issues titled `[Legitimate Site Blocked] <domain>`, the JSON is generated (pull requests are overwritten). `address.json` and `combined.json`: not updated since February 2024.
- **Overlap with the owner's MetaMask copy** (119,109 blocked hosts): 10,386 on both; ScamSniffer hosts under a MetaMask-allowlisted host or parent: `metamask.com`, `opensea.app`, `imtoken.metamask.tools`.

## Goals / Non-Goals

**Goals:** a second, larger crypto-phishing list with the same offline answer; every verdict naming the list(s) behind it; disagreement between lists visible.

**Non-Goals:** first-listed dates from the daily archive; ScamSniffer's real-time API; changing labels or risk from a domain; a local allow/hide list.

## Decisions

### 1. Source and download

Constants per source in a small `DOMAIN_SOURCES` table in `domains.py`: id, title, url, repo, licence, format, minimum size, delay note. ScamSniffer: id `scamsniffer-scam-database`, title "ScamSniffer", licence `GPL-3.0`, format `json-host-list`, minimum 100,000 entries, note "published with a 7-day delay". Downloaded by plain `update-labels`, like MetaMask's list and ScamSniffer's address list (GPL allows use; ChainRecon never ships the file). One line per source in `update-labels`.

Refused, keeping that source's previous copy: HTTP error; body over 50 MB; not JSON; not an array; fewer than 100,000 entries; fewer than 90 % of entries passing the host check. Non-string or non-host entries are skipped and counted. An entry with a path would be stored as list `path` (none today).

### 2. Storage

Same tables. ScamSniffer rows use list `block` (and `path` if ever present); `phishing_sources.version` holds the upstream commit date when known, else empty. Each source is replaced in its own transaction (`DELETE … WHERE source = ?` then insert), so one source's failure never touches the other. Measured: 363k rows add 15.6 MB.

### 3. Lookups

Blocklists are looked up per host and parent with `SELECT source FROM phishing_domains WHERE source = ? AND list = 'block' AND domain = ?` on one connection held for the process (primary key; 13 µs per lookup measured). Allowlist, fuzzy and path entries (small, MetaMask only today) stay in in-memory sets. This replaces loading every blocked host into memory, which with ScamSniffer would cost about 0.4 s and 45 MB at the first token check of every command. Selftest compares verdicts of both ways on a fixture.

### 4. Matching across sources

Per normalised host (and its look-alike-letter form, as today):

1. Collect, per source, the blocklist match (host or parent) and the path match.
2. MetaMask allowlist hit (host or parent):
   - no other source blocks it → `allowlisted` (as today);
   - another source blocks it → `disputed`, naming the blocking source(s) and the allowlist.
   MetaMask's allowlist is MetaMask's answer about its own blocklist; it is not applied silently to ScamSniffer's.
3. Any source blocks the host → `blocked` (any path match → `blocked-page`), naming every source that matched and the entry each matched.
4. Fuzzy (MetaMask's targets, as today) → `lookalike`.
5. Otherwise `unlisted`.

Ranking for cases: blocked, blocked-page, lookalike, disputed, unlisted, allowlisted, no-list, not-a-domain.

### 5. Words

| Verdict | Text |
|---|---|
| `blocked` | "known phishing domain (MetaMask eth-phishing-detect, downloaded 2026-11-27; ScamSniffer, downloaded 2026-11-27)" — only the lists that matched; "matched x.app" per list when it is a parent |
| `disputed` | "listed as phishing by ScamSniffer (downloaded …); allowlisted by MetaMask eth-phishing-detect — check the site yourself" |
| `unlisted` | "not on the lists (a site missing from them may still be phishing; ScamSniffer's public list lags by 7 days)" |
| `no-list` | "phishing domain lists not downloaded: run chainrecon update-labels" — when neither source is stored |

A source older than 30 days adds its age. With only one source stored, verdicts name that one and `unlisted` says which list is missing. Token reasons keep their shape and name the matching lists: "link in its name (x.app) — known phishing domain (MetaMask eth-phishing-detect, ScamSniffer)".

### 6. JSON

`domain check --json`: top level `sources: [{source, title, url, licence, downloaded, count}]` replaces `source`/`url`/`licence`; each result gains `listed_by: [{source, matched}]` and keeps `matched` (the first source's entry) and `source` (the first matching list's title). Case JSON `domains` gains `listed_by`; its header carries `sources` the same way.

### 7. Frozen address list

`labels.SOURCES` entry `scamsniffer`: source text "… blacklist/address.json; not updated upstream since February 2024". `update-labels` prints a dim note under that line. Strength and risk weight unchanged: entries were valid reports when made; their age is now visible in `labels why`.

### 8. Wrong entries

README: a wrong ScamSniffer entry is reported upstream as an issue titled `[Legitimate Site Blocked] <domain>` (pull requests are overwritten by their pipeline); a wrong MetaMask entry as before. No local hide list.

## Risks / Trade-offs

- **GPL-3.0 data.** Downloaded on the user's machine, never shipped or bundled, credited in README — the same as the address list already downloaded from this repository.
- **False positives.** ScamSniffer lists hosts on shared platforms (`*.pages.dev`), never the platform itself; a parent match only fires on a listed host. `disputed` covers the known conflict with MetaMask's allowlist.
- **7-day delay.** Said in `unlisted` and the `update-labels` note.
- **Database lookups.** A missing or locked labels database now fails at lookup time instead of load time; treated as no list for that source, as today.
