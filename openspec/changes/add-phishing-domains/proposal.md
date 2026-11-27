# Proposal

## Why

Victims usually report a phishing case as a website, not an address: "I connected my wallet on opensea-claim.app and it was drained". ChainRecon cannot say anything about that site today. Checked against the code on 2026-11-27:

- **Lists are addresses only.** `update-labels` imports ScamSniffer's address blacklist, OFAC and others into the labels database, keyed by address. No list of domains is read.
- **Token link bait is spotted but not checked.** `spam.verdict()` already pulls a link out of a token name ("USDT - usdtunlock.com") and hides the token as junk. It does not say whether that site is a known phishing site, and its TLD list misses common phishing TLDs (`.dev` and `.sbs` are not in `spam._URL`).
- **Case notes are free text.** A victim's report pasted into `case note` keeps the site name, and nothing looks at it.

MetaMask's `eth-phishing-detect` keeps the list MetaMask itself blocks with: on 2026-11-27 `src/config.json` (3.6 MB) had 120,952 blocked domains, 59 allowed domains and 8 fuzzy targets with tolerance 1, and was updated several times a day. Its licence is DBAD 1.2 (use it freely, cite where it came from, do not pass it off as your own). Phase-4 item 4.21 asks for it: domains, not addresses, with the list as provenance, downloaded on the user's machine like the other lists.

## What Changes

- **Download.** `update-labels` also downloads `config.json` from raw.githubusercontent.com (MetaMask/eth-phishing-detect, branch `main`) and stores its blocklist, allowlist and fuzzylist in a new table of the labels database, with the download date and the list's version. It prints "MetaMask eth-phishing-detect: N blocked domains". A failed, empty or malformed download keeps the previous copy, like the address lists.
- **Lookup.** `chainrecon domain check DOMAIN|URL ...` (new, offline, `--json`) normalises each input (URL → host, lower case, trailing dot, port, look-alike letters, IDN → punycode) and answers with MetaMask's own rules, in their order: allowlisted (the domain or a parent) → "not flagged, allowlisted by MetaMask"; blocked (the domain or a parent) → "known phishing domain (MetaMask eth-phishing-detect, downloaded DATE)"; within edit distance 1 of a fuzzy target such as `opensea.io` → "looks like opensea.io (possible impersonation; not on the list)"; otherwise "not on the list (absence is not a clean bill)". Without a downloaded list it says "phishing domain list not downloaded: run chainrecon update-labels".
- **Tokens.** Where `spam.verdict()` finds a link in a token name, the domain is checked: "link in its name (usdtunlock.com) — known phishing domain (MetaMask eth-phishing-detect)". Domains in token names are also found with a general host pattern, so a blocked `.dev` or `.sbs` domain marks the token as junk even when `spam._URL` does not list its TLD. `tokens`, drain and the step-trace "fake token" reason carry the new text.
- **Cases.** `case show` and the case file (HTML/PDF/JSON from `case export`) list the domains found in the case's notes and address notes, each with its verdict, under "Domains in notes". Nothing is looked up online.

A domain on the list is a fact about a website with its source. It is never a label on an address and never changes a risk score: a token that links to a phishing site was sent by someone, and the receiving wallet is usually the victim.

Not in scope: domains from contract metadata or ENS records (ChainRecon does not fetch them); MetaMask's hosted phishing API, ChainPatrol's search and any per-domain online lookup (each would send the investigated site to a third party); other domain lists (ScamSniffer's `domains.json`, CryptoScamDB) — the table can take them later as another `source`; a local allow/hide list for domains (wrong entries are reported upstream, see README); web UI changes beyond the token text it already shows.

Affected: CLI `update-labels`, `domain check` (new), `tokens`, `case show`, `case export`; `spam.verdict()` text and its domain finder; JSON from `tokens --json`, `domain check --json` and the case JSON.

**Network, keys, dependencies, files:** no new host, key or dependency. raw.githubusercontent.com is already contacted by `update-labels` only; the new download is one more file there (about 3.6 MB). `domain check`, `tokens` and cases never send a domain anywhere. `~/.chainrecon/bulk_labels.sqlite` (the labels database) gets one table, `phishing_domains`, and one row per download in `datasets`. No new file.

**Caps** (Resource limits): the download is refused above 50 MB and when the blocklist has fewer than 10,000 entries (a truncated or replaced file), keeping the previous copy. `domain check` takes at most 1,000 inputs per run. A case lists at most 200 distinct domains from its notes. Fuzzy matching compares only the registrable part (last two labels) against the fuzzy targets, so it costs at most a few dozen comparisons per domain.

## Capabilities

### New Capabilities
- `phishing-domains`: the downloaded domain list with provenance, the lookup rules (allowlist, blocklist with parents, fuzzy look-alikes), domains in token names and case notes, and domain findings kept apart from address labels and risk.

### Modified Capabilities
None. The address lists, their priority and risk scores are unchanged; the token junk rule only gains a reason.

## Impact

- Code:
  - `src/chainrecon/labels/domains.py` (new): download, parse, store, `check()`, `find_domains(text)`.
  - `labels/labels.py`: `update()` calls the domain download and reports it.
  - `labels/bulk.py`: the `phishing_domains` table.
  - `spam.py`: domain finder and verdict text.
  - `cli.py` (`domain check`), `render.py`, `case.py` / `casefile.py`, `selftest.py`.
- Docs: `openspec/docs/architecture.md` (module, table, caps, raw.githubusercontent.com line), `README.md` (phishing domains: what a match claims, DBAD attribution, how to report a wrong entry upstream), `ЛОКАЛЬНІ-ЗМІНИ.md`.
