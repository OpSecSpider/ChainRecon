# Tasks

## 1. Data

- [x] 1.1 `entities` and `entity_aliases` tables, `imported.entity_name`/`entity_how`, `sets.entity`, index on `imported(actor)`, in-place upgrade (decisions 2, 10). Verify: selftest — an old database opens, gains the columns and answers `entity: null`.
- [x] 1.2 Read the ActorPack from the TagPacks archive and store entities with the dataset; curated `labels/entities.json` with `same_as`; report line; no-PyYAML and unreadable-pack paths (decision 2). Verify: selftest with a stub archive — entities stored, replaced on the next import, previous kept on a broken pack, `cr:htx` same as `huobi`, alias ids resolve.
- [x] 1.3 Resolve the entity in `attribution()` from the shown label's source, with `how`; none for disputed, heuristic, hidden; missing record marked (decision 3). Verify: selftest — one case per row of the decision 3 table, disputed, heuristic-only, hidden, missing id.
- [x] 1.4 Keep wallet-attribution `entity_name` for service types, exact matching with normalisation, re-match on either import, matched/unmatched counts (decision 4). Verify: selftest — `bitget`→`Bitget`, host form, ambiguous name, scam row, junk values, re-match after GraphSense replaced.
- [x] 1.5 `entity` in `known.json` exchange entries and on exchange-published sets; curated entities for exchanges GraphSense lacks, each with a source (decision 5). Verify: the company → entity review table shown to the owner before commit; selftest — every `entity` in `known.json` resolves to a record.

## 2. Output

- [x] 2.1 `labels why`: entity block, each source's entity, "sources disagree", "entity record not found", withheld when disputed (decision 3). Verify: selftest on stub data; hostile name printed literally.
- [x] 2.2 `labels entity QUERY [--chain] [--limit] [--json]` and `GET /api/entity` (decision 7). Verify: selftest — id, name, host, several candidates, none (exit 1 / 404), limit 0 and 5000 refused, capped message, `--offline` same output, 400/403 on the route.
- [x] 2.3 `company(label, address)` prefers the entity; callers in `trace.py`, `investigate.py`, `offramp.py`, `evidence.py`, `report.py` pass the address (decision 6). Verify: selftest — `huobi` tag → HTX in the KYC line; label without entity unchanged; reference cases replay unchanged except entity names they now resolve.
- [x] 2.4 `entity` in the label object (`/api/label`, `/api/profile`, JSON reports, case files, evidence-pack provenance), `/api/trace` nodes, `/api/transfers` `cp_entity`; page side panel shows the entity as text (decisions 8, 9). Verify: selftest — JSON shapes, exports unchanged, hostile name escaped in the page and HTML report; by hand in the web UI.

## 3. Checks and docs

- [x] 3.1 `openspec/docs/architecture.md` (Layers: entities, tables in `bulk_labels.sqlite`), `README.md` (`labels entity`, entities in `labels why`), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the command, route, tables, `--limit` range and that no host is added.
- [x] 3.2 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-entity-model --strict`; HANDOFF.md. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the specs; merge `feat/entity-model` into `main` when the owner asks.
- Later: 4.3 OpenSanctions entities and `Ownership` links over these records; 4.7 entities in the graph panel and grouping by entity; an FtM export of a case.
