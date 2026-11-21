# Proposal

## Why

ChainRecon knows *what* an address is (a label and a type) but not *who* stands behind it. "Binance 14 (hot wallet)", "binance reserve wallet" from wallet-attribution and a GraphSense tag with `actor: binance` are three unrelated strings; the tool turns them into a company with a regex (`labels.company()`: drop parentheticals, "hot wallet", trailing numbers). That is what the victim-facing outputs lean on ("deposit to Binance, which holds its KYC", the exchanges list in `investigate`, evidence packs), and it fails quietly on anything outside the pattern (`OKEx` vs OKX, Huobi vs HTX, lowercase `bitget`).

The data to do better is already downloaded and thrown away. The GraphSense TagPacks zip that `update-labels` fetches contains `actors/graphsense.actorpack.yaml`: 3,829 actors (checked 2026-11-20) with id, name, categories (exchange, mining_service, defi_dex, mixing_service…), jurisdictions and website; 41k tags in the packs point to 489 of them by `actor:`. ChainRecon stores that id in `imported.actor` and never uses it. wallet-attribution has an `entity` column (621,886 of 634,626 rows; 4,450 distinct, free text) that the importer drops.

Phase-4 item 4.5 asks for the entity model — address → service → entity — using FollowTheMoney schema names and GraphSense actors. It is what 4.3 (OpenSanctions entities and sanctioned exchanges), 4.8 (risk by entity) and the next parts of 4.7 (entities in the graph panel) build on.

## What Changes

- **Entities from the GraphSense ActorPack.** `update-labels` reads the ActorPack from the TagPacks zip it already downloads and stores each actor as an entity: id, name, categories, jurisdictions, website, aliases (alias ids, legal name, other websites), the pack's `lastmod`. They are replaced together with the `graphsense-tagpacks` dataset. A small curated `src/chainrecon/labels/entities.json` adds or renames what GraphSense lacks or names by an old brand (GraphSense's `huobi` is named "Huobi"; curated `cr:htx` gives "HTX"), each with a cited source; their ids are prefixed `cr:` so they never collide with GraphSense ids.
- **Address → service → entity.** An address's *service* is what the shown label says it is for the entity (exchange, mining pool, bridge… — the label's type and category); its *entity* is the organisation behind it. The entity is resolved from the **same source as the shown label**: a curated `known.json` entry's new `entity` field; a proof-of-reserves set's entity; an imported row's GraphSense `actor`; a wallet-attribution row's `entity` text when it matches exactly one entity by name, id or website (only for service types — exchange, mixer, bridge, service; for scams the column names a campaign, not an organisation). Heuristic, hidden and disputed rows give no entity. Every resolved entity says how it was resolved (`curated`, `set`, `actor tag`, `name match`).
- **Output.**
  - `labels why ADDRESS` shows the entity (name, id, categories, jurisdictions, website as text, source and how it was resolved) and the entity each other source names, with "sources disagree on the entity" when they do.
  - New `chainrecon labels entity QUERY [--chain C] [--limit 50] [--json]`: an entity by id or exact name (several candidates are listed, not guessed), its record, and the addresses known locally for it — counts per chain and source, then the first `--limit`.
  - Everything that names the company to contact (trace's KYC line, `investigate` exchanges, `offramp`, evidence packs, reports) uses the entity's name when one is resolved and falls back to today's `company()` otherwise.
  - JSON: the label object gains `entity: {id, name, how}` (or `null`) in `/api/label`, `/api/profile`, `investigate`/`profile` JSON reports and case files; `/api/trace` nodes and `/api/transfers` counterparty groups carry `entity` so the graph can group by entity later (4.7). The web side panel shows the entity name. New read-only route `GET /api/entity?q=…&chain=…&limit=…` returns what `labels entity --json` prints.
  - `update-labels` reports entities stored and wallet-attribution names matched / not matched.
- **FollowTheMoney names.** The entity JSON uses FtM's `Organization` property names (`name`, `jurisdiction`, `website`, `alias`) and `schema: "Organization"`; an address's link to it is FtM's `holder` (`CryptoWallet.holder`), so 4.3 can merge OpenSanctions entities without conversion. No FtM dependency; an FtM export file is not in scope.

Not in scope: OpenSanctions and legal-owner chains above the entity (4.3 adds `Ownership` links); entity-wide risk or propagating a label to all addresses of an entity (4.8; decision 13 of add-open-attribution-sources still holds — heuristics never become labels); clustering (4.6); grouping graph nodes by entity in the page (4.7); entities for scam campaigns and ransomware families; an FtM export.

Affected: CLI `update-labels`, `labels why`, new `labels entity`, and every command that names an exchange to contact (`trace`, `investigate`, `offramp`, `report`, `evidence`); web routes `/api/label`, `/api/profile`, `/api/trace`, `/api/transfers`, new `GET /api/entity`; output files: JSON reports, case files and evidence packs gain the `entity` object.

No new network host (the ActorPack is inside the TagPacks zip already downloaded from `codeload.github.com` / `github.com`), no API key, no new dependency (PyYAML stays the optional `[labels]` extra; without it there are no GraphSense entities and `update-labels` says so, as it does for TagPacks today). No new file under `~/.chainrecon`: two tables (`entities`, `entity_aliases`) and two columns on `imported` (`entity_name`, `entity_how`) are added to the existing `bulk_labels.sqlite`, upgraded in place.

**Caps** (Resource limits; this change walks no graph): `labels entity` and `/api/entity` list at most `--limit` / `limit` addresses (default 50, 1–1000; out of range is a CLI error / HTTP 400) after counting all of them with SQL; a capped listing says "showing 50 of 12,345 addresses; --limit up to 1000". A name query returns at most 20 candidate entities. Caching: the entities are stored once per `update-labels`, replaced with the TagPacks dataset; wallet-attribution names are re-matched whenever either dataset is replaced; lookups read SQLite only, so `--offline` behaves the same and `--fresh` does not apply.

## Capabilities

### New Capabilities
- `entities`: entity records (GraphSense ActorPack + curated), resolving an address's entity from its shown label, `labels why` entity block, `labels entity`, `GET /api/entity`, the `entity` object in JSON outputs, entity names in contact lines, untrusted entity text.

### Modified Capabilities
- (none — the label priority, provenance and dispute requirements in `address-labels` are unchanged; entities are resolved after them)

## Impact

- Code: `labels/labels.py` (ActorPack reading in the TagPacks fetcher, WA `entity` kept, `attribution()` adds `entity`, `company()` prefers it), `labels/bulk.py` (tables, upgrade, matching, entity lookups), `labels/audit.py` (entity in evidence and provenance), new `labels/entities.json`, `labels/known.json` (`entity` field), `cli.py` (`labels why`, `labels entity`, `update-labels` report), `webapp.py` (`/api/entity`, `entity` in JSON), `trace.py`, `investigate.py`, `offramp.py`, `evidence.py`, `report.py`, `web/index.html` (panel), `selftest.py`.
- Docs: `openspec/docs/architecture.md` (Layers: entities; data files), `README.md` (labels, `labels entity`), `ЛОКАЛЬНІ-ЗМІНИ.md`.
