# Design

## Context

After add-open-attribution-sources and its follow-ups (spec `address-labels`):

- `labels.attribution(address)` returns the one label shown: `known.json` → official lists → self-published sets (imported, then OKX's signed addresses) → other imported attribution by strength. Heuristic and locally hidden rows are never chosen; a disputed curated entry is shown marked, typed `unknown`.
- `bulk_labels.sqlite` holds `labels`/`sets` (exchange-published sets), `imported` (one row per address and dataset, with provenance and an `actor` column that only the GraphSense importer fills), `datasets`, `freezes`.
- The GraphSense fetcher downloads `graphsense-tagpacks/archive/refs/heads/master.zip` and reads `packs/**/*.yaml` with the safe loader. The zip also holds `actors/graphsense.actorpack.yaml` (1.5 MB, 3,829 actors on 2026-11-20, `lastmod` 2026-10-14), not read today. An actor: `id`, `label`, `categories` (organization, exchange, defi_dex, service, mining_service, mixing_service, gambling…), `jurisdictions` (ISO codes), `uri`, `aliases` (other ids for the same actor: `okex` → `okx`, `huobi` → `htx`, `binance` → `binanceus`; 369 actors), `context` (`uris`, `legal_name` on 67, `coingecko_ids`, `defilama_ids`, `refs`, `images`, `twitter_handle`, `description`…). Ids keep old names but labels are mostly current (`okex` is labelled "OKX", `huobi` still "Huobi"); MEXC is `mxc` "MEXC Global". Checked 2026-11-21. 488 of the 489 actor ids used by tags exist in the pack.
- wallet-attribution rows carry `entity` (free text, 4,450 distinct values: `BitMEX`, `bitget`, `Sextortion Spam`, `genesis-address`, `token-contract`…); `_wa_rows` drops it.
- `labels.company(label)` derives a company name from label text by regex; used by `trace.py`, `offramp.py`, `investigate.py`, `evidence.py`, `report.py`.
- FollowTheMoney (checked 2026-11-20, `followthemoney/schema/CryptoWallet.yaml`): `CryptoWallet` has `publicKey`, `currency`, `holder` (range `LegalEntity`, reverse `cryptoWallets`) and a misspelt `mangingExchange`; `Ownership` links `owner` → `asset`; `Organization` has `name`, `alias`, `jurisdiction`, `website`.

## Goals / Non-Goals

**Goals:**
- One entity per address where a source says so, from the same source as the label shown, with provenance and how it was resolved.
- The company named to a victim comes from data, not from a regex over label text.
- Entity records and JSON shaped so OpenSanctions (4.3) and the graph (4.7) can use them without conversion.

**Non-Goals:**
- Legal owners above the entity, sanctions on entities (4.3); risk by entity (4.8); clustering (4.6); grouping nodes in the page (4.7).
- Entities for scam campaigns or ransomware families.
- Giving an address a label because its entity is known (no propagation).

## Decisions

### 1. Three levels, two stored

- **Address** (FtM `CryptoWallet`, `publicKey`): what ChainRecon looks up.
- **Service**: what the address is for the entity — the shown label's `type` and `category` ("exchange", "mining_service", "bridge"). Not a separate record: Binance's exchange wallets and Binance Pool's mining wallets are two services of one entity, and the label already says which.
- **Entity** (FtM `Organization`): the organisation behind the service, stored as a record. The address → entity link is FtM's `holder`.

Alternative: a service record per (entity, category). Rejected: GraphSense gives categories per actor, not per address, and a separate record adds a join without new information.

### 2. Entity records

Table `entities` in `bulk_labels.sqlite`:

`id TEXT PRIMARY KEY, name TEXT, categories TEXT (JSON list), jurisdictions TEXT (JSON list), website TEXT, aliases TEXT (JSON list of other website hosts, shown as FtM `alias`), source TEXT, dataset TEXT, lastmod TEXT, imported_at TEXT`

and `entity_aliases (alias TEXT, id TEXT, PRIMARY KEY (alias, id)) WITHOUT ROWID` with the normalised name, id and every website host (`uri` and `context.uris`), for matching (decision 4).

- **GraphSense**: ids as in the pack (`binance`), `dataset = graphsense-tagpacks`, `source` = the ActorPack's path in the repo, replaced in the same transaction as the dataset's tags. Only `id`, `label`, `categories`, `jurisdictions`, `uri`, top-level `aliases`, `context.uris` and `context.legal_name` are kept (aliases, legal name and other hosts go into `aliases` and `entity_aliases`); an id starting `cr:` is skipped; `images`, `refs`, `twitter_handle` and the CoinGecko/DefiLlama ids are not (not needed, and each is more untrusted text to escape).
- **Curated** `src/chainrecon/labels/entities.json`: `{"cr:htx": {"name", "categories", "jurisdictions", "website", "source", "added", "same_as": [GraphSense ids]}}`, loaded with `known.json`, never stored in SQLite. `same_as` records that a curated entity is the GraphSense one under another id (`cr:htx` same as `huobi`): lookups by either id, or by a GraphSense alias id of it, return the curated record with the GraphSense ids listed, and addresses tagged with the GraphSense id count for it. A curated entity is added only with a cited source (the exchange's own site, a regulator register, or the GraphSense record itself when it already says the new name), the way `known.json` entries are. Shipped: `cr:htx`, `cr:mexc`, `cr:kucoin`, `cr:ftx`, `cr:wormhole` (decision 5). A tag's actor id that is a GraphSense alias id (`binanceus`) resolves to the actor that lists it, when exactly one does.
- Without PyYAML the TagPacks are not read today; the ActorPack is not read either, and the report line says "entities: not read (install the [labels] extra)". Curated entities still work.

Largest structure in memory: the parsed ActorPack during `update-labels` (1.5 MB of YAML → about 10 MB of Python objects), freed after storing. Lookups read one row.

### 3. Resolving an address's entity

`attribution(address)` adds `entity: {id, name, how}` or `None`, taken from the source whose label is shown:

| Shown label from | Entity | `how` |
|---|---|---|
| `known.json` entry with `entity` | that id | `curated` |
| exchange-published set (`sets` row, OKX) | the set's `entity` (new column, filled by the set's importer: `okx` set → `okex`) | `set` |
| imported row with `actor` (GraphSense) | the actor | `actor tag` |
| imported wallet-attribution row whose `entity_name` matched (decision 4) | the matched id | `name match` |
| anything else | none | — |

A disputed curated entry gives no entity (its claim is under review; `labels why` says "entity withheld while the label is disputed"); heuristic and hidden rows are never the shown label, so they give none. An id that is in no entity record (the one tag pointing to `796`) gives `{id, name: id, how, missing: true}` and `labels why` says "entity record not found".

Other rows that know the address may name other entities. `labels why` lists each row's entity, and when they name different entities (after `same_as`) it prints "sources disagree on the entity: …". The shown entity does not change: one rule, the label's own source.

Alternative: pick the entity by majority or strength across rows. Rejected: the label and its entity could then come from different sources, and the provenance shown would not explain both.

### 4. Matching wallet-attribution names

`_wa_rows` keeps `entity` as `entity_name` for rows whose type is `exchange`, `mixer`, `bridge` or `service` (WA categories exchange, mixer, bridge, defi, gambling, mining, service); for scam/hack/ransomware the column names a campaign and is dropped, as are values that are not names (`genesis-address`, `token-contract`, `contract-deployer`, `take-action` and anything with no letter).

Normalisation: lowercase, strip accents, drop everything but letters and digits, drop a trailing `exchange`, `com`, `io`. Website hosts: lowercase, without `www.`. A name matches when exactly one entity (after `same_as`) has it as its normalised name, id, alias or a website host, and also when the name looks like a host (`binance.com`) and one entity has that host. A name with a parenthesis is also tried part by part — the text outside and each part inside ("OKX (OKEx)", "HTX (Huobi)") — and still has to lead to exactly one entity. Checked on the real data 2026-11-21: of the 89 distinct names on the 5,574 stored wallet-attribution rows, 78 matched before the parenthesis rule (2,024 rows); OSL is shared by two actors and stays unmatched. Zero or several → no match, `entity_how` stays empty and the row keeps `entity_name` for `labels why` ("named BitMEX by wallet-attribution; not matched to an entity record").

Matching runs at the end of `update-labels` over all stored wallet-attribution rows whenever wallet-attribution or GraphSense was replaced (an UPDATE per distinct name: 4,450 at most). The matched id goes into the row's `actor` column with `entity_how = name match`, so lookup is one path. A GraphSense row's `actor` keeps `entity_how = actor tag`.

`update-labels` reports, for example: "entities: 3,829 from GraphSense, 12 curated; wallet-attribution names: N matched, M not matched (top unmatched: …)".

Alternative: fuzzy matching. Rejected: a wrong entity on an exchange address names the wrong company to a victim; an unmatched name costs only the fallback to `company()`.

### 5. Curated labels and sets get entities

`known.json` entries gain an optional `entity` id. Task 1.4 fills it for the 792 exchange entries: `company(name)` gives a candidate, decision 4's matcher proposes an id, and every distinct company (a few dozen) is checked by hand and listed in the task's commit; the ones with no record get a curated entity or stay without. The `sets` table gains `entity`; each set importer names it. `tools/refresh_por.py` writes its family's entity on the labels it adds or renews.

Applied 2026-11-21 (owner approved, with curated renames for GraphSense names that read badly in contact lines): Binance (343) → `binance`, Bybit (278) → `bybit`, OKX (98) → `okex` "OKX", MEXC (41) → `cr:mexc` (same as `mxc` "MEXC Global"), HTX (27) → `cr:htx` (same as `huobi`), Tornado Cash (5) → `tornado`, Coinbase (3) → `coinbase`, KuCoin (1) → `cr:kucoin` (same as `kucoin` "KuCoin & KuCoin Futures"), FTX (1) → `cr:ftx` (same as `ftx` "Ftx"), Arbitrum (2) → `arbitrum`, Across (2) → `across`, Base (1) → `base`, Synapse (1) → `synapse`, Wormhole (1) → `cr:wormhole` (same as `portal`, alias `wormhole`), Celer (2) → `celerbridge` (by hand). Optimism, scam and sanctioned entries have none (12). Every id resolved against the 2026-10-14 ActorPack. The OKX set's entity is `okex`.

### 6. Company names in contact lines

`labels.company(label)` becomes `labels.company(label, address=None)`: when `address` is given and its entity is resolved, the entity's name; otherwise today's regex over the label. Callers pass the address they have. Output text stays the same shape ("…which holds its KYC"), only the name changes where an entity is resolved: the record's `name` as stored, so a tag with `actor: huobi` gives "HTX" through the curated `cr:htx` (`same_as: huobi`), and `actor: okex` gives GraphSense's "OKX". Callers that key a table by company name (`evidence.LE_PORTALS`) also accept the entity id, so "MEXC Global" (`mxc`) still finds MEXC's portal.

### 7. `labels entity` and `/api/entity`

`chainrecon labels entity QUERY [--chain C] [--limit 50] [--json]`:

- QUERY is an id (`binance`, `cr:htx`) or a name/host matched by decision 4's normalisation. One entity → its record; several → "N entities match QUERY:" and their ids and names (at most 20, "and K more"), exit 0, no addresses; none → "no entity matches QUERY", exit 1.
- The record: name, id, `same_as`, categories, jurisdictions, website (text), source, lastmod.
- Addresses known locally: `known.json` entries with that entity, `sets` rows of sets with that entity, `imported` rows (not hidden, not heuristic) whose `actor` is the entity or one of its `same_as` ids. Counted per chain and per source with SQL `COUNT` (an index on `imported(actor)`); then the first `--limit` (1–1000, default 50; out of range → CLI error) ordered by source priority, chain, address, each with its label and source. Capped: "showing 50 of 12,345 addresses; --limit up to 1000". `--chain` filters both. An address appears once (its shown label decides which row). Curated keys are listed as `known.json` spells them; imported and set keys are stored lower-case (existing behaviour of `bulk_labels.sqlite`), so a base58 key from them is listed as stored with `case_lost: true` and a footnote — found by hand on real data 2026-11-21.
- `--json`: `{"schema": "Organization", "id", "name", "alias", "jurisdiction", "website", "categories", "same_as", "source", "lastmod", "counts": {"by_chain", "by_source", "total"}, "addresses": [{"publicKey", "chain", "label", "source", "how"}], "shown", "capped"}`.

`GET /api/entity?q=…&chain=…&limit=…` returns the same JSON; several candidates → `{"candidates": [...]}` 200; none → 404; bad `limit` or chain → 400; same cross-site (403) and local-only rules as the other routes. Read-only, no network.

### 8. JSON and the page

The label object (`attribution`/`lookup` result as serialised by `/api/label`, `/api/profile`, JSON reports, case files, evidence-pack provenance) gains `entity` (`null` when none). `/api/trace` nodes gain `entity` (`{id, name}` or `null`); `/api/transfers` counterparty groups gain `cp_entity`. Exports (CSV, GraphML, GEXF) are unchanged. The page shows "Entity: <name>" under the label in the side panel (text, escaped) with the id as a tooltip; no grouping.

### 9. Untrusted text

Entity names, aliases, websites and categories come from third-party files: printed literally in the terminal (Rich markup escaped), escaped in HTML, neutralised in CSV (`untrusted.plain` on import, as label text today). A website is shown as text, never as a link. QUERY is never put into SQL text (parameters only) and never into a path.

### 10. Modes and caching

All lookups read `bulk_labels.sqlite` and the shipped JSON; `--offline` changes nothing, `--fresh` does not apply. Entities change only on `update-labels`. The `imported` and `sets` upgrade (`ALTER TABLE ADD COLUMN`) runs on first open, as the `sanction` column did; an old database without entities answers `entity: null` until the next `update-labels`.

## Risks / Trade-offs

- [GraphSense ids and some names are old brands (`okex`, `huobi`)] → curated entities with `same_as` give the current name; the GraphSense id stays visible.
- [A wallet-attribution name matches the wrong entity] → exact matches only, no fuzzy; ambiguity → no match; `labels why` shows the name and how it matched.
- [An entity record is wrong or stale] → its source and `lastmod` are shown; hiding a label row (`labels hide`) also hides its entity; disputing a curated entry removes its entity until reviewed.
- [ActorPack format changes] → unreadable pack: entities kept from the previous import, the report says "could not read the ActorPack", tags still imported.

## Open Questions

- Should `labels entity` also list addresses whose only source is a heuristic row with that actor (marked heuristic)? Default: no.
- The 792-entry review in task 1.4 is shown to the owner before commit.
