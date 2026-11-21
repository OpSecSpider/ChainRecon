# Tasks

## 1. Data

- [x] 1.1 Columns `datasets.version`, `entities.schema` / `topics` / `sanctions`, table `sanction_holders`, in-place upgrade; existing entities read as `schema` `Organization` with empty sanctions (design decisions 2, 7). Verify: selftest — an old database opens, gains the columns, and `labels entity binance --json` keeps its shape plus `sanctions: []`.
- [x] 1.2 OpenSanctions fetcher: fixed source list, catalog check for new `sector.crypto` sources, `index.json` version check, streamed download to a temporary file with the 200 MB cap, two-pass parse, currency → chain mapping, skip counts, one transaction per source, temporary file removed (decisions 1–4). Verify: selftest with stubbed `requests` and fixture FtM files (no network) — counts, "unchanged since", account-id / XMR / invalid skips, USDT on Tron, truncated line and oversize file keep the previous copy, one failed source does not stop the others, artifact URL on another host refused.
- [x] 1.3 Rows per source with type, tier, `sanction` JSON and holder as `actor` (`entity_how` `sanctions list`); FBI rows `scam`/`hack`; `lookup_imported()` order puts a `sanctioned` tier-0 row before other tier-0 rows (decision 5). Verify: selftest — FBI-only address is `scam` risk 85 with no sanctioned line; FBI + OFAC address is `sanctioned`; delisted wallet loses its row; `aidecisions_ofac` tag alone still not sanctioned.
- [x] 1.4 Holders stored as `os:` entities with only the allowed properties, merged across sources, aliases indexed (decision 7). Verify: selftest — fixture Person with `birthDate` / `passportNumber` stored without them; one holder in three sources is one record with three sanctions; dropping a source removes only its sanctions.
- [x] 1.5 `update-labels --opensanctions` CLI flag, licence line, per-source lines, OFAC copy comparison (decision 8). Verify: selftest — output lines with stubbed fetcher; without the flag no request goes to data.opensanctions.org (stub records hosts).

## 2. Output

- [x] 2.1 `sanctioned_by` / `sanctioned_as` and the holder entity in the label object (`/api/label`, `/api/profile`, `/api/trace` node labels, JSON reports, case files, evidence provenance); "Sanctioned: <lists> — <holder>" in text output (decision 6). Verify: selftest — Garantex on three lists, only-0xB10C address, not-sanctioned address gives `[]` and `""`.
- [x] 2.2 `labels why` shows publisher, programme, source URL (http/https only), OpenSanctions version and licence per row; `labels entity` / `GET /api/entity` give the stored FtM `schema` and `sanctions`. Verify: selftest — hostile alias and `javascript:` URL shown as text with no link in HTML; `Person` schema in JSON; `--offline` output identical.
- [ ] 2.3 Citation "OpenSanctions (CC BY-NC 4.0), source: <publisher>" in reports and evidence packs; side panel lists the sanctioning lists as escaped text. Verify: selftest on the HTML/MD/JSON report of a fixture address; by hand in the web UI.

## 3. Checks and docs

- [ ] 3.1 Live check once (not in selftest): run `update-labels --opensanctions` on the owner's machine, record per-source counts and skips, the OFAC comparison, and that Garantex/Grinex addresses resolve; adjust the currency map if anything unexpected is skipped. Verify: numbers written to HANDOFF.md.
- [ ] 3.2 `openspec/docs/architecture.md` (host, tables, flag), `openspec/docs/security.md` (new host, what is sent), `README.md` (`--opensanctions`, licence, non-commercial note), `licenses-third-party/` OpenSanctions notice, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the flag, host, licence and that nothing is sent but GETs for public files.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-opensanctions --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/opensanctions` into `main` when the owner asks.
- Later: 4.8 risk types for DPRK and high-risk exchanges using `sanctioned_by` and holder topics; curated `same_as` between OpenSanctions holders and GraphSense/curated entities; 4.23 name pivots against holders.
