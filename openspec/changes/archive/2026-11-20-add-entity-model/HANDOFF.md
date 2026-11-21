# HANDOFF — add-entity-model (phase-4 item 4.5)

Branch `feat/entity-model` off main 7b008d7. All tasks 1.1–3.2 done; one commit per task (find them by message, "add-entity-model N.N"). Not archived, not merged, not pushed.

## State

- `PYTHONPATH=src .venv/bin/python3 selftest.py`: 1016 passed, 0 failed (main baseline 927; new sections 113–121).
- `openspec validate add-entity-model --strict`: valid.
- New spec `entities` (no modified specs).

## What was built

- Entities from the GraphSense ActorPack (inside the TagPacks zip, no new host) in `bulk_labels.sqlite` (`entities`, `entity_aliases`), replaced with the `graphsense-tagpacks` dataset, kept on a broken pack.
- Curated `src/chainrecon/labels/entities.json`: `cr:htx` (= huobi), `cr:mexc` (= mxc), `cr:kucoin`, `cr:ftx`, `cr:wormhole` (= portal). Owner chose curated renames 2026-11-21.
- `labels.attribution()` → `entity {id, name, how}` from the shown label's own source (curated / set / actor tag / name match); none for disputed, heuristic, hidden. The old sanctioned-entity string in the label object is now `sanctioned_as`.
- wallet-attribution `entity_name` kept for service types, matched exactly (normalised name, id, alias, host, parenthesised parts), re-matched after either import. Real data: 78/89 names, OSL ambiguous.
- `known.json`: `entity` on 806 entries; OKX set → `okex`; `tools/refresh_por.py` writes `ENTITIES[family]`.
- `labels why` entity block; `labels entity QUERY [--chain] [--limit 1–1000] [--json]`; `GET /api/entity`; `company(label, address)`; `entity` in `/api/label`, `/api/profile`, report summary, findings, evidence deposits; `/api/trace` nodes; `cp_entity` in `/api/transfers`; side panel line.

## Checked by hand

- `labels entity binance` offline on the real ActorPack + wallet-attribution in a scratch home: 356 addresses, found and fixed the lower-cased base58 spelling (curated keys now as written; imported ones marked `*`).
- Not checked by hand: the web UI side panel in a browser (covered by selftest source checks and route JSON only).

## Next

- Archive (`/opsx:archive`), sync the spec, merge into main when the owner asks.
- Later: 4.3 OpenSanctions over these records (`Ownership`), 4.7 entities in the graph panel / grouping, FtM export.
