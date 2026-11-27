# Design

## Context

- **Lists.** `labels.SOURCES` describes each downloaded address list (url, format, licence, strength). `labels.update()` downloads them, `bulk.py` stores rows in `imported` and one row per list in `datasets` (`bulk_labels.sqlite`). A failed or empty list keeps its previous copy.
- **Token junk.** `spam.verdict(chain, contract, symbol, name, flagged)` returns a reason string or None. `_URL` matches a link against a fixed TLD list. `chains.tokens`, `drain.py` and `steptrace.py` call it.
- **Cases.** `case.py` keeps `notes` (timestamped text) and a `note` per address. `casefile.py` renders HTML/PDF/JSON; all case text goes through `untrusted.py` escaping.
- **Source checked 2026-11-27.** `MetaMask/eth-phishing-detect`, `src/config.json`: `{"version": 2, "tolerance": 1, "fuzzylist": [8], "whitelist": [59], "blacklist": [120952]}`. 1,950 entries contain `_` (e.g. `coinbase_1_login.godaddysites.com`), 372 are punycode (`xn--`), a few are IPv4 addresses, 49,552 have three or more labels. No entry is on both lists. The repo's `detector.ts` now delegates to `@metamask/phishing-controller`'s `PhishingDetector`. Licence DBAD 1.2.

## Goals / Non-Goals

**Goals:**
- Answer "is this site a known phishing site?" offline, with the list and its date as the source.
- Check the domains ChainRecon already meets: token names and case notes.

**Non-Goals:**
- Any online lookup of a domain.
- Turning a domain match into an address label or a risk score.
- Domains from contract metadata or ENS.

## Decisions

### 1. Default download, cited

The list is downloaded by plain `update-labels` (not opt-in): DBAD allows use and modification, asks for credit and forbids selling it unmodified or claiming it. ChainRecon never ships the file. Every verdict names "MetaMask eth-phishing-detect" and the download date; `domain check --json` carries `source`, `url`, `licence: "DBAD-1.2"`, `downloaded`. README credits the list. Task 1.1 re-reads the licence at that commit and records it in HANDOFF.md.

### 2. Storage

```sql
CREATE TABLE phishing_domains (
  domain TEXT NOT NULL,      -- normalised, punycode
  list   TEXT NOT NULL,      -- 'block' | 'path' | 'allow' | 'fuzzy'
  source TEXT NOT NULL,      -- 'metamask-eth-phishing-detect'
  PRIMARY KEY (source, list, domain)) WITHOUT ROWID;
```

```sql
CREATE TABLE phishing_sources (source TEXT PRIMARY KEY, title, url, licence,
  count INTEGER,             -- blocked domains and pages
  skipped INTEGER, imported_at, version);   -- version: "<config version>; tolerance <n>"
```

Both tables live in the labels database but belong to `labels/domains.py`; the list is not a row in `datasets`, because everything that reads `datasets` (sanctions notes, `labels audit`, the hide list's dataset names) means address lists. A download is parsed fully, checked (decision 6) and then written in one transaction that deletes the source's old rows, so a reader sees the old list or the new one, never half. Lookups load the lists into in-memory sets once per process (0.07 s for the full list on the owner's machine). About 121k short rows: the labels database grows by about 8 MB.

### 3. Normalising an input

1. Take the host: parse `scheme://host[:port]/path` or a bare `host/path`; drop userinfo, port, path, query, fragment, a trailing dot.
2. Lower case; replace look-alike letters with `spam.plain()`; then IDNA-encode each label (`encodings.idna`, stdlib) so `оpensea.io` with Cyrillic о is checked both as typed (punycode) and as its Latin look-alike. Both are reported if they differ.
3. Reject what is not a host (no dot, label over 63 chars, characters outside `[a-z0-9_-]`) with "not a domain".

`_` is kept: the list contains such hosts. The path of a URL is kept (lower case, without query and fragment) for path entries (decision 4a).

### 4. Matching order (MetaMask's rules)

Per normalised host, in this order. Checked in task 1.1 against `@metamask/phishing-controller` `src/PhishingDetector.ts` and `src/utils.ts` (MetaMask/core, last change to the detector 210bfde28c, 2026-08-28), which `eth-phishing-detect`'s `detector.ts` delegates to:

1. **Allowlist**: the host or any parent domain is allowlisted → `allowlisted`.
2. **Blocklist**: the host or any parent domain is blocked → `blocked`, naming the matched entry ("subdomain of blocked x.app").
3. **Fuzzy**: the host without its last label (the TLD) and without a leading `www.` is within Levenshtein distance `tolerance` (1) of a fuzzy target without its TLD, distance 0 included → `lookalike`, naming the target. So `opensea.xyz` (form `opensea`) and `opensee.io` (`opensee`) are look-alikes of `opensea.io`; `opensae.io` (`opensae`, distance 2) and `login.opensea.xyz` (`login.opensea`) are not. MetaMask's own sites never reach this step: all 8 fuzzy targets are allowlisted (checked 2026-11-27), and the allowlist is checked first.
4. Otherwise `unlisted`.

Parent lookup is a set membership per suffix, so a lookup costs at most the number of labels plus 8 small distance checks.

### 4a. Path entries (ChainRecon's own)

1,843 blocklist entries are a host with a path: 1,842 on `sites.google.com/view/…` and 1 on `storage.googleapis.com`. MetaMask's legacy detector splits them on dots and so never matches them (its extension gets paths from another feed). ChainRecon stores them as list `path` and matches a URL when `host + path` equals the entry or starts with it followed by `/`. A bare `sites.google.com` is never blocked by them. Such a match says "known phishing page (path on the list)". A path entry is checked right after the blocklist step; the allowlist still wins.

### 5. Verdict words

| Verdict | Text |
|---|---|
| `blocked` | "known phishing domain (MetaMask eth-phishing-detect, downloaded 2026-11-27)" |
| `lookalike` | "looks like opensea.io (possible impersonation; not on the list)" |
| `allowlisted` | "not flagged: allowlisted by MetaMask eth-phishing-detect" |
| `unlisted` | "not on the list (a site missing from the list may still be phishing)" |
| `no-list` | "phishing domain list not downloaded: run chainrecon update-labels" |

A list older than 30 days adds "list is N days old". The wording never says the site's owner is a criminal, and never says a wallet is.

### 6. Download checks

Refused, keeping the previous copy, when: HTTP error; body over 50 MB; not JSON; `version` not 2 (new format: the line says "format changed upstream"); `blacklist` not a list or under 10,000 entries; `tolerance` not an integer 0–3. Entries that fail decision 3's host check are skipped and counted ("12 entries skipped"). The download uses `requests` like the other lists, streamed so the size cap holds before the body is read whole.

### 7. Token names

`find_domains(text)` returns host-like strings from free text with a general pattern (`label(.label)+` with a letter TLD of 2–24 chars, or an IPv4 address, after `spam.plain()`), at most 20 per text. `spam.verdict()`:

- keeps its current order and reasons;
- when it returns "link in its name (X)", appends the verdict for X if it is `blocked`, `blocked-page` or `lookalike` (a blocked domain elsewhere in the name is appended with its host);
- when `_URL` finds no link but `find_domains` finds a `blocked` domain or page in the name, returns, before the bait-word and counterfeit rules, "link to a known phishing domain in its name (X, MetaMask eth-phishing-detect)". This is the only new junk rule; a merely `unlisted` domain that `_URL` misses still does not make a token junk.

`verdict()` reads the table through a cached in-memory set loaded once per process (decision 2's rows, about 121k strings); without a list it behaves as today.

### 8. Cases

`case show` and `case export` run `find_domains` over the case notes and address notes and list each distinct domain (at most 200, the rest counted) with its verdict, where it was found (note time or address), under "Domains in notes". Blocked and look-alike domains come first. The HTML escapes the domain as text and never links it (`untrusted.py`). Nothing is fetched; the case JSON carries `domains: [{domain, verdict, matched, found_in}]` and the list's date.

### 9. Wrong entries

There is no local hide list for domains in this change. README says a wrong entry is fixed upstream (an issue or PR to MetaMask/eth-phishing-detect, whose `git log -S domain -- src/config.json` shows why it was added), and ChainRecon picks it up on the next `update-labels`. Because a domain verdict never changes a label or a score, a wrong entry costs a wrong line, not a frozen withdrawal.

## Risks / Trade-offs

- **Upstream format change.** Version check and the 10,000 floor keep the previous copy; the error says so.
- **False lookalikes.** Edit distance ≤ 1 without the TLD on 8 targets can hit a legitimate site (`opensea.io` vs `openseo.io`, or `etherscan` under another TLD). Shown as "possible impersonation; not on the list", never as blocked.
- **Coverage.** The list is MetaMask's, Ethereum-centric. `unlisted` says absence means nothing.
- **Look-alike letters.** Mapping Cyrillic to Latin could turn an innocent non-Latin domain into a blocked one. Both forms are shown, and a match found only through the mapping says "after replacing look-alike letters".
