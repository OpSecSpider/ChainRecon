# HANDOFF — add-opensanctions (phase-4 item 4.3)

Branch `feat/opensanctions` off main f371aeb. All tasks 1.1–3.3 done; one commit per task (find them by message, "add-opensanctions N.N"). Not archived, not merged, not pushed.

## State

- `PYTHONPATH=src .venv/bin/python3 selftest.py`: 1081 passed, 0 failed (main baseline 1016; new sections 122–129).
- `openspec validate add-opensanctions --strict`: valid.
- New spec `sanctions-lists`; modified `network-access` (Known hosts only) and `entities` (entity from a sanctions-list holder; FtM schema and sanctions in entity JSON).
- Owner's open questions left at the proposal's defaults: `il_mod_crypto` typed `sanctioned`; no `same_as` between OpenSanctions holders and GraphSense/curated entities yet.

## What was built

- `labels/opensanctions.py`: six sources → datasets `os-<source>`; `index.json` version check (`datasets.version`); `entities.ftm.json` streamed to `~/.chainrecon/opensanctions-<source>.tmp` (200 MB cap, removed after); two-pass parse; currency → chain then address format; skip counts (account ids, untraced chains, expired orders, invalid); only https URLs on data.opensanctions.org followed; catalog checked for new `sector.crypto` sources.
- Types: five government lists `sanctioned`, FBI `scam`/`hack`; all `official-list`, strength 3. Lookup order among official rows: sanctioned first, then the row naming a holder, then `bulk.LIST_ORDER` (OFAC, UK, France, Japan, Israel, FBI).
- Holders: `sanction_holders` (per list) → `entities` rows `os:<id>` (dataset `opensanctions`, `schema`/`topics`/`sanctions`), rebuilt on every store/drop; only name, aliases, countries, website, topics, sanctions kept.
- Output: `sanctioned_by` / `sanctioned_as` in the label object (`/api/label`, `/api/profile`, report summary, trace findings and nodes, provenance); "Sanctioned: …" line in `label` and `labels why`; `labels why` rows show list, authority, programme/order, date, entry URL (http/https only), OpenSanctions version; `labels entity` shows schema and sanctions; provenance note cites "OpenSanctions (CC BY-NC 4.0), source: <publisher>" once per publisher; side panel line.
- `update-labels --opensanctions`: licence line, per-source lines, "OFAC copies: N only in OpenSanctions, M only in 0xB10C".
- Fixed in passing: `entities._counts()` left a transaction open on the shared connection, so a write later in the same process hit "database is locked" (came from add-entity-model).

## Checked by hand (live, 2026-11-20, owner's ~/.chainrecon)

- Imported: OFAC 1033 (33 untraced: XMR 11, BCH 7, DASH 5, ZEC 4…; 1 invalid), UK 59, France 6, Japan 26, Israel 600 (958 account ids, 16 untraced, 154 expired orders, 4 invalid), FBI 33; 125 holders; ~6 s in total.
- OFAC copies: 3 only in OpenSanctions, 0 only in 0xB10C.
- Garantex: one record (`os:NK-ddgkduLoXLMdkW59mNmsKB`, name "GARANTEX EUROPE OU") with OFAC, UK and France sanctions, 18 addresses (bsc 1, btc 5, eth 8, tron 4); some only on the French list. Grinex: 7 Tron addresses, OFAC CYBER4.
- Found and fixed during the check: holder websites were listed as aliases (now the record's website, matched by host); sanctions now read in list order.
- Not checked by hand: the web UI side panel in a browser (selftest checks the page source and the route JSON). The owner's database has no GraphSense entities (TagPacks not imported on this machine since 4.5), so "entities: 0 from GraphSense" there is expected.

## Known limits

- Imported Tron/base58 keys are stored lower-case (existing limit of `bulk_labels.sqlite`); `labels entity` marks them `*`.
- `labels entity lazarus` finds nothing: names are matched exactly ("lazarus group" works).

## Next

- Archive the change and sync the specs; merge `feat/opensanctions` into `main` when the owner asks.
- Later: 4.8 risk types (DPRK, high-risk exchanges) from `sanctioned_by` and holder topics; curated `same_as` for OpenSanctions holders; 4.23 name pivots.
