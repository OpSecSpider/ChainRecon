# Tasks

## 1. Source and lookup

- [x] 1.1 Sources table and download (decisions 1–2): `DOMAIN_SOURCES`, ScamSniffer parser and checks, per-source store and `phishing_sources` row; `update-labels` prints one line per source. Re-read ScamSniffer's LICENSE and README at the downloaded commit; record in HANDOFF.md. Verify: selftest — a fixture array is stored as source `scamsniffer-scam-database`; a 500-entry array, a non-array, a body over the cap and an HTTP error each keep the previous ScamSniffer copy and leave MetaMask's rows untouched; `pqwnsa.top:448`-style entries are skipped and counted.
- [x] 1.2 Database lookups for blocklists (decision 3). Verify: selftest — verdicts on a fixture are equal to the in-memory way; a host and a parent match; measured time and memory of `domain check` on the owner's database in HANDOFF.md.
- [x] 1.3 Matching across sources and `disputed` (decisions 4–5). Verify: selftest — blocked by one list, by both (both named), by a parent in one and the host in the other; MetaMask-allowlisted and ScamSniffer-blocked → `disputed`; allowlisted by MetaMask and on no other list → `allowlisted`; look-alike letters still work; only one source stored → verdicts name that one and `unlisted` says which list is missing.

## 2. Outputs

- [x] 2.1 `domain check` text and `--json` (decision 6). Verify: selftest — JSON `sources` and `listed_by`; text names each list and date; stale age per source.
- [x] 2.2 Token reasons and case domains (decisions 4–6): `spam.verdict` names the matching lists; `disputed` never makes a token junk; `case show`/`case export` rank and show `disputed`, case JSON `listed_by` and `sources`. Verify: selftest — a ScamSniffer-only domain in a token name hides it with a reason naming ScamSniffer; a disputed one does not; case ordering.
- [x] 2.3 Frozen address list (decision 7). Verify: selftest — `labels why` on a ScamSniffer address shows the new source text; label and risk score unchanged.

## 3. Live, docs, checks

- [x] 3.1 Live: `update-labels` on the owner's machine (copy of the labels database first): both lines, counts, database size before and after; `domain check` on a ScamSniffer-only host, a host on both, `metamask.com`, and `example-unknown.xyz`. Verify: results in HANDOFF.md.
- [ ] 3.2 Docs: README (sources, GPL credit, 7-day delay, where to report wrong entries, frozen address list), `openspec/docs/architecture.md` (sources, lookup, size), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: no doc says the domain list is MetaMask's alone or that `address.json` changes daily.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, 0 failed), `openspec validate add-scamsniffer-domains --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change (Purpose of `phishing-domains` by hand: two lists) and merge `feat/scamsniffer-domains` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` (2.1, 2.2, 3.2) until the owner's `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
