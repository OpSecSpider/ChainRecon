# Tasks

## 1. Data

- [x] 1.1 Research (network): re-read the DBAD licence and `src/config.json` at the current commit (counts, version, tolerance, entry shapes); read `@metamask/phishing-controller`'s `PhishingDetector` for the order of checks, parent-domain matching and the fuzzy rule (which labels are compared, tolerance). Verify: rules, counts and the commit/version read in HANDOFF.md; design decisions 3–4 updated where they differ.
- [x] 1.2 `labels/domains.py`: normalise (decision 3), parse and check a config (decision 6), `phishing_domains` and `phishing_sources` tables in the labels database (decision 2). Verify: selftest — URL/port/trailing dot/upper case/IDN/look-alike inputs normalise as expected; non-hosts refused; a 9,999-entry or version-3 config is refused and the old rows stay; a good config replaces the old rows in one transaction; skipped entries counted.
- [x] 1.3 `update-labels` downloads the list and prints its line (count, skipped, or the error). Verify: selftest with a stubbed HTTP — success line, failure keeps the previous copy, oversize body refused.

## 2. Lookup

- [x] 2.1 `domains.check(host)` with the order of decision 4 and the words of decision 5, including list age. Verify: selftest on a fixture config — blocked exact, blocked parent, allowlisted parent wins over a blocked subdomain, lookalike at distance 0 under another TLD and at 1, not at 2; an allowlisted fuzzy target is allowlisted; a path entry matches its page and not the bare host; unlisted, no list, 31-day-old list.
- [x] 2.2 CLI `domain check DOMAIN|URL ...` with `--json` (source, url, licence, downloaded, matched entry) and the 1,000-input cap. Verify: selftest — text and JSON; 1,001 inputs refused before any lookup; no network request (stubs raise).

## 3. Where domains appear

- [ ] 3.1 `find_domains(text)` and `spam.verdict()` per decision 7. Verify: selftest — "USDT - usdtunlock.com" with usdtunlock.com blocked gets the appended verdict; a token named "claim at xyz-airdrop.dev" (TLD not in `_URL`) is junk only when that domain is blocked; without a list every existing spam test gives the same result as before.
- [ ] 3.2 Cases: "Domains in notes" in `case show` and `case export` (HTML, PDF, JSON), decision 8. Verify: selftest — a note with a blocked URL and an address note with a lookalike list both, blocked first; 201 domains list 200 and count one; the HTML has the domain as escaped text with no link.

## 4. Checks and docs

- [ ] 4.1 Live check (network, owner's machine): `update-labels`, then `domain check` on three blocked entries from the list, one allowlisted, one lookalike of a fuzzy target, one known-good site; `tokens` on an address holding a link-bait token. Verify: output and timings in HANDOFF.md.
- [ ] 4.2 Docs: `openspec/docs/architecture.md` (`labels/domains.py`, table, caps under Resource limits 4.21, raw.githubusercontent.com line), `README.md` (phishing domains: what a match claims and does not, DBAD credit, reporting a wrong entry upstream), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: the docs name the source, the caps and that a domain never labels an address.
- [ ] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-phishing-domains --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/phishing-domains` into `main` when the owner asks.
- Later: ScamSniffer `domains.json` or other domain lists as another `source`; a local hide list for domains if wrong entries turn out to matter.
