# HANDOFF — add-risk-engine (phase-4 item 4.8)

Branch `feat/risk-engine` off main 32a47d7. One commit per task (find them by message, "add-risk-engine N.N"). Not archived, not merged, not pushed.

## State

- `PYTHONPATH=src .venv/bin/python3 selftest.py` (no API keys in the environment): 1162 passed, 0 failed (main baseline 1081; new sections 130–137; sections 31, 39, 52 and 124 updated on purpose for the new label line and the FBI score).
- `openspec validate add-risk-engine --strict`: valid.
- New spec `risk-scoring`; modified `address-labels` (Risk by label type, hidden labels), `sanctions-lists` (FBI wallets risk 100 via dprk), `entities` (curated high-risk-exchange flag).
- Owner's decisions: approved the proposal's defaults (hidden official rows keep counting, Israel NBCTF → terrorism, high-risk-exchange 70); asked to flag MEXC after FinCEN's 9714 order (Treasury sb0685, 2026-11-06).

## What was built

- `risk.py`: vocabulary and weights, `program_categories`, `label_category`, `official_entries` (all imported rows, hidden marked; OFAC first and the row naming its programme first), `shown_entries`, `entity_entries`, `categories`, `screening` / `screening_line`, `categories_text` / `risk_text`.
- `labels.with_sanctions`: `sanctioned_by` whenever a current official row exists; `risk_categories` on every label object; `risk_score` = max(type weight, categories); `risk_categories(address)` works with no label shown.
- `entities.json`: cr:garantex (same_as garantex), cr:grinex, cr:suex, cr:chatex (same_as chatex), cr:cryptex, cr:bitzlato (same_as bitzlato), cr:huione with `risk` / `risk_source`; cr:mexc flagged. GraphSense `cryptexfinance` is a DeFi index, not linked.
- `assess.exposure_signals`: every counterparty for sanctions/dprk/terrorism in both directions at any amount; hack/ransomware proceeds in, scam/hack/darknet and high-risk exchange out, exchange and bridge from the top `branching`.
- Output: label line, `profile` risk cell, `labels why` per-row risk, provenance note, case-file table and screening row (MD/HTML), evidence-pack screening line, side-panel chips; JSON `risk_categories` / `screening`.

## Checked by hand (live, 2026-11-21, owner's ~/.chainrecon, no network)

- 21,630 addresses (imported + curated) looked up in 4.1 s (0.19 ms each).
- Addresses per category: ransomware 11,178; scam 4,434; sanctions 1,640; terrorism 777; hack 202; dprk 142; high-risk-exchange 41 (all MEXC; no GraphSense data on this machine); mixer 7; darknet 4.
- Score changes against the old per-type score: 85 → 100: 33 (FBI Lazarus wallets); 20 → 70: 41 (MEXC); 0 → 85: 4 (wallet-attribution darknet). Nothing went down.
- Samples: dprk from OFAC DPRK2/3/4 and the FBI list; terrorism from OFAC SDGT and Israel NBCTF orders; sanctions basis shows programmes (ILLICIT-DRUGS-EO14059, the French EU regulation…).
- `assess` on the busiest stored address (Tron, 512 rows, 151 counterparties): category lookups 0.015 s, whole assessment 0.87 s (most of it in other detectors).
- Web side panel checked in the browser (offline server): an OFAC DPRK3 wallet shows chips `sanctions` and `dprk` with basis "OFAC SDN · DPRK3" and "sanctions lists from 2026-11-20". Found there: the dprk basis first came from the Japanese list (alphabetical order of datasets); official rows are now read in list order, OFAC's row with a programme first.

## Known limits

- High-risk-exchange records without a GraphSense id (Grinex, SUEX, Cryptex, Huione) flag nothing until some source names them.
- Multi-hop exposure is not scored (later, on top of 4.6/4.7).
- `risk_categories` adds one `imported_rows` query per label lookup; measured above.
