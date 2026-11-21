# Tasks

## 1. Categories

- [x] 1.1 `src/chainrecon/risk.py`: vocabulary and weights, mapping tables for sanctions programmes, the FBI list and shown-label dataset/category (design decisions 2, 3); check the GraphSense concept `market` (and any terrorism concept names) in the TagPack taxonomy and map `market` to `darknet` only if it means a darknet market. Verify: selftest — one fixture row per mapping (OFAC `DPRK3`, `SDGT`, `FTO`, `CYBER2`, UK Counter-Terrorism, Israel `FO 43/25`, ransomwhere, `hack`, `phish-hack` stays `scam`, `bybit-exploit`, `darknet`, `extremism`) gives the expected categories.
- [x] 1.2 `risk.categories(address)` over all imported rows (hidden official rows included and marked), the shown label and its entity; FBI holder ids collected once per process so Japan's Lazarus wallets get `dprk` (decisions 3, 4). Verify: selftest — curated `exchange` + `ofac-0xb10c` row → `sanctions`; disputed curated + OFAC row → `sanctions`; hidden OFAC row → `sanctions` hidden; community phishing row under a curated exchange → no category; heuristic row → none.
- [x] 1.3 `risk_score()` becomes the maximum of type weight and categories; `with_sanctions` fills `sanctioned_by` whenever a current official row exists; label object gains `risk_categories` (decisions 2, 4, 7). Verify: selftest — FBI-only Lazarus wallet: type `scam`, risk 100, no "Sanctioned" line; `bridge` with no category stays 40; existing selftest risk numbers unchanged except the ones this change means to raise (listed in the commit message).
- [x] 1.4 Curated `high-risk-exchange` records in `entities.json` (Garantex, Grinex, Cryptex, SUEX, Chatex, Bitzlato, Huione) with `risk`, `risk_source` and `same_as` only to GraphSense actor ids that exist in the ActorPack; `labels audit` lists flagged records and any without a source (decision 3). Verify: selftest — GraphSense `garantex` row → `high-risk-exchange`, type stays `exchange`; record without `risk_source` gives nothing and is listed. Review table of the records and their sources goes to the owner before the commit.
- [ ] 1.5 `risk.screening()`: stored sanctions datasets, `screened`, `stale` after 30 days (decision 5). Verify: selftest — empty database, fresh lists, 45-day-old lists.

## 2. Assessment and output

- [ ] 2.1 `assess`: counterparty map over every read transfer in both directions; `sanctions` / `dprk` / `terrorism` from every counterparty at any amount, other categories from the top `branching` per direction; new signals and weights replacing the old exposure buckets (decision 6). Verify: selftest with stubbed transfers — 40th sender from an OFAC wallet with 0.0001 BTC is reported in and out; `--offline` gives the same signals; a 1,000-transfer fixture assesses under 0.5 s.
- [ ] 2.2 Label JSON and trace findings: `risk_categories`, `screening` in `/api/label`, `/api/profile`, `/api/trace` nodes and findings, JSON reports, case files, evidence provenance (decision 7). Verify: selftest — JSON shape for a DPRK wallet and an unknown address with and without lists.
- [ ] 2.3 Text and HTML: `label` line "risk N/100 — …" and screening line, `labels why` per-row "gives <category>" / "not the shown label — no risk", case-file and evidence-pack risk table and screening line, side-panel chips. Verify: selftest — hostile category / programme text escaped in MD/HTML/PDF source and the panel template; unknown-address line with no lists says "not screened"; by hand in the web UI.

## 3. Checks and docs

- [ ] 3.1 Live check on the owner's database (no network): counts per category, number of scores that changed and in which direction, five sample addresses per new category, timing of `assess` on a busy address. Verify: numbers in HANDOFF.md.
- [ ] 3.2 Docs: `openspec/docs/architecture.md` (risk module, what it reads), `README.md` (risk categories, the score is a maximum, a category names what a source says, not proof; screening line), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian (scores that rise). Verify: docs name the vocabulary, the fail-closed rules and the screening line.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-risk-engine --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/risk-engine` into `main` when the owner asks.
- Later: multi-hop exposure on top of graph summaries and clustering (4.6/4.7); 4.14 custodial mixer seeds and 4.13 Tornado linking feed `mixer`; 4.19 Chainabuse as a community source.
