# Proposal

## Why

`domain check`, token-name junk rules and the "Domains in notes" part of a case answer from one list: MetaMask's eth-phishing-detect (119,109 blocked hosts in the owner's copy, 2026-11-27). ScamSniffer publishes a much larger crypto-phishing list in the repository ChainRecon already downloads addresses from, `github.com/scamsniffer/scam-database`:

- `blacklist/domains.json`: a JSON array of 363,424 host names (9.3 MB, checked 2026-11-27), regenerated daily at about 05:30 UTC and published with a 7-day delay. GPL-3.0, like the address list.
- Only 10,386 of its hosts are also on MetaMask's blocklist: 352,745 are ScamSniffer-only, 108,723 MetaMask-only. Drainer kits live on free hosting (`pages.dev` 29,311 entries, `vercel.app` 8,312, `netlify.app` 4,999, `web.app` 4,542); no hosting provider's own domain is listed.
- Three of its hosts are on MetaMask's allowlist (`metamask.com`, `opensea.app`, `imtoken.metamask.tools`), so the two sources can disagree.

Checked the same day: ScamSniffer's README says `address.json` (ChainRecon's `scamsniffer` address dataset) and `combined.json` are "no longer updated (last update: February 2024)". ChainRecon still downloads `address.json` every `update-labels` and describes it as a list that changes daily.

## What Changes

- **Second domain source.** `update-labels` also downloads `blacklist/domains.json` into the existing `phishing_domains` table as source `scamsniffer-scam-database` (blocklist only), with its own row in `phishing_sources`. Each source is checked and replaced on its own: a failed ScamSniffer download keeps its previous copy and does not touch MetaMask's, and the other way round.
- **Verdicts name every list.** A blocked host names each list that blocks it and its download date ("known phishing domain (MetaMask eth-phishing-detect, 2026-11-27; ScamSniffer, 2026-11-27)"). `domain check --json` lists the sources and, per result, which lists matched.
- **Disagreement is shown, not resolved.** A host that MetaMask allowlists and ScamSniffer blocks gets a new verdict `disputed`: "listed as phishing by ScamSniffer; allowlisted by MetaMask eth-phishing-detect". It does not make a token junk and is listed in a case after blocked and look-alike domains.
- **Lookups from the database.** Blocklist lookups query the table by its primary key instead of loading about 480,000 hosts into memory (0.36 s and 44 MB measured for ScamSniffer's alone; 13 µs per key lookup). Allowlist, fuzzy and path entries stay in memory.
- **The 7-day delay is said.** `unlisted` adds that ScamSniffer's public list lags by 7 days.
- **Frozen address list said as frozen.** The `scamsniffer` address dataset's source text and `update-labels` line say it has not been updated upstream since February 2024. It is still imported; labels and risk scores are unchanged.

Not in scope: ScamSniffer's daily `archive/` files (a first-listed date per domain would need about 1,600 downloads); its paid real-time API; dropping or re-weighting the address list; a local hide list for domains.

Affected: `labels/domains.py`, `cli.py` (`update-labels`, `domain check`, `case show`), `casefile.py` (case JSON and HTML), `spam.py` (reason text), `labels/labels.py` (address source text), README, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`. The labels database grows by about 16 MB. Specs: `phishing-domains` modified, `address-labels` one requirement added.
