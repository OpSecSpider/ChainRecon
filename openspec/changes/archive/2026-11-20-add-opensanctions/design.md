# Design

## Context

Sanctions today come from one dataset, `ofac-0xb10c` (official-list, tier 0, type `sanctioned`), fetched per ticker from raw.githubusercontent.com. `bulk.lookup_imported()` shows the lowest-tier row; for a sanctioned address it borrows the sanctioned party's name from other datasets' sanctions tags (`sanction_claims()`, decision 12 of add-open-attribution-sources), and `sanctions_notes()` says "listed by OFAC per <dataset>; not on the current list" when only a weak dataset remembers a listing. The entity model (add-entity-model) stores entities in `bulk_labels.sqlite` (`entities`, `entity_aliases`), resolves an address's entity from the shown row's `actor` / `entity_how`, and prints FtM names.

Facts checked on 2026-11-20 (scratch downloads, not committed):

- `https://data.opensanctions.org/datasets/latest/<name>/index.json` redirects (307) to `/artifacts/<name>/<version>/index.json`, which has `version`, `last_change`, `updated_at`, `publisher {name, acronym, official}`, `coverage.frequency` and `resources[]` with `entities.ftm.json`, `targets.simple.csv`, `names.txt`, `senzing.json`, `targets.nested.json`. The catalog `datasets/latest/index.json` lists 507 datasets with `tags` and `collections`.
- `entities.ftm.json` is one FtM entity per line: `{id, caption, schema, properties{…}, datasets, referents, first_seen, last_seen, last_change, target}`. A wallet is `schema: CryptoWallet` with `publicKey`, `currency`, `holder` (entity id), `topics`, sometimes `accountId`, `managingExchange`, `sourceUrl`. The holder is in the same file (Person, Organization, Company, LegalEntity), with a canonical `NK-…` id when OpenSanctions has merged it across lists (Lazarus Group is `NK-Xv8CnM8sgddxx7QenotGtb` in the FBI file). `Sanction` entities point at the holder through `entity` and carry `authority`, `program`, `programId`, `reason`, `startDate`, `sourceUrl`, `country`.
- Per-source statistics (`statistics_url`) for all 463 sources in `default`: only seven have `CryptoWallet` things — `ransomwhere` 11,186, `il_mod_crypto` 1,732, `us_ofac_sdn` 1,081, `gb_fcdo_sanctions` 59, `us_fbi_lazarus_crypto` 33, `jp_mof_sanctions` 26, `fr_tresor_gels_avoir` 6. EU and UN lists and every PEP source have none.
- Currencies seen: OFAC `XBT` 533, `TRX` 273, `ETH` 124, `USDT` 94, `LTC`, `XMR` 11, `BCH`, `DASH`, `ZEC`, `SOL`, `USDC`, `DOGE`…; UK `TRON`, `ETH`, `BTC`; FBI `Bitcoin`, `Ethereum`, `BSC`, `Polygon`; Israel `USDT` 684, `BTC` 46 and 958 with no currency (those are `accountId` rows: exchange accounts, no `publicKey`).
- Holders named in wallet holders: OFAC — Grinex, GARANTEX EUROPE OU, Cryptex, SUEX OTC, CHATEX, Hydra Market, Blender.io, Xinbi Guarantee, ISIL Khorasan, Lazarus; UK — Xinbi, Garantex Europe OU, EXMO, Byex, Rapira; France — Garantex.
- Licence: the site footer says "Creative Commons 4.0 Attribution NonCommercial"; commercial use is sold separately.
- Holder properties include personal data the tool does not need: `birthDate`, `idNumber`, `passportNumber`, `taxNumber`, `registrationNumber`, `address`, `addressEntity`.

## Goals / Non-Goals

**Goals:** add the five government lists and the FBI list as official datasets; name every list and the listed party on a sanctioned address; store holders as FtM entities with minimal data; keep the download opt-in, small and incremental.

**Non-Goals:** the OpenSanctions API; screening counterparty names against sanctioned names; PEPs (no wallets); a DPRK or high-risk-exchange type (4.8); `ransomwhere` from OpenSanctions (already imported from Zenodo); linking OpenSanctions holders to GraphSense actors or curated entities.

## Decisions

### 1. Per-source exports, fixed list, opt-in flag

Download the six sources' own `entities.ftm.json` (≈117 MB together at most, mostly the OFAC file) instead of a collection file (`sanctions` 383 MB, `default` 2.6 GB). The list of sources is fixed in code (`OPENSANCTIONS_SOURCES`) because the only way to know which sources carry wallets is a statistics request per source; the catalog (one small request) is read to warn about any new `sector.crypto` source not in the list. The import runs only with `update-labels --opensanctions`: the licence is non-commercial and the user should choose it, as with `--okx` and `--etherscan-derived`.

Alternatives: the API (`api.opensanctions.org`) needs a key and sends the address under investigation — rejected by decision 7. `targets.simple.csv` is smaller but flattens wallets into a `crypto_wallets` column without currency or holder link per wallet.

### 2. Version check before download

Store each source's `version` in `datasets.version` (new column). On every run read `index.json` (≈5 KB); download `entities.ftm.json` only when the version differs or the dataset is missing. "Unchanged since <version>" leaves the rows untouched. This is the incremental extension: there is no partial update inside a source; a new version replaces the source in one transaction.

### 3. Streaming parse, two passes, bounded memory

The file is streamed with `requests` into a temporary file in `~/.chainrecon` (`opensanctions-<source>.tmp`), aborting past 200 MB, then read twice line by line:

1. collect wallets (`CryptoWallet` with `publicKey`), counting skipped ones, and the set of holder ids;
2. collect the holder entities and the `Sanction` entities whose `entity` is one of those holders.

The largest structure held is the wallet list plus the holders and their sanctions: for OFAC ≈1,100 wallets, ≈400 holders, a few hundred sanctions — well under 10 MB. A line that is not valid JSON fails the source (decision 7 of add-open-attribution-sources: never store a partial list). The temporary file is deleted in `finally`. Pass 2 also collects `Sanction` entities that point at a wallet: Israel's orders attach to wallets, not holders, and carry `authorityId` (order number), `provisions` (seizure / forfeiture) and `endDate`. A wallet whose own sanctions all ended before the import date is skipped and counted (174 of 774 addressed `il_mod_crypto` wallets on 2026-11-20 had only expired orders); the order number and provision stand in for the programme (found during 1.2).

### 4. Chain from currency, then address format

Map currency to candidate chains: `XBT`/`BTC`/`Bitcoin` → btc; `ETH`/`Ethereum` → eth; `TRX`/`TRON` → tron; `LTC` → ltc; `DOGE` → doge; `SOL` → sol; `TON` → ton; `BSC`/`BNB` → bsc; `Polygon` → polygon; `USDT`/`USDC` → tron, eth (format decides). An address that validates for none of them is tried against `OFAC_ANY_CHAIN`, as the 0xB10C importer does for misfiled tickers; still invalid → skipped. Currencies with no traced chain (`XMR`, `ZEC`, `DASH`, `BCH`, `XRP`, …) are skipped and counted by currency. EVM rows are stored the way the 0xB10C importer stores them, so lookup on another EVM chain finds them the same way.

### 5. Rows, types and tiers

One `imported` row per (address, `os-<source>`): `name` "<list short name> (sanctioned)" or "Lazarus Group — FBI attribution", `type` `sanctioned` (or `scam` / category `hack` for the FBI list), `source_kind` `official-list`, strength 3, kind `attribution`, `confidence` `authority_data`, `licence` "CC BY-NC 4.0 (OpenSanctions)" (the publisher is the `upstream`; the provenance note adds one "OpenSanctions (CC BY-NC 4.0), source: <publisher>" per list, so it is not repeated), `upstream` the publisher, `actor` `os:<holder id>`, `entity_how` `sanctions list`, and `sanction` JSON `{list, authority, program, startDate, sourceUrl}` from the holder's sanctions in that source.

`lookup_imported()` today orders by (tier, -strength, dataset). With several tier-0 rows a `sanctioned` row must win over the FBI `scam` row, so the key becomes (tier, not sanctioned, -strength, dataset). `sanction_claims()` keeps ignoring tier-0 rows, so decision 12 is unchanged: a GraphSense `aidecisions_ofac` tag still never makes an address sanctioned.

### 6. `sanctioned_by` and `sanctioned_as`

For a sanctioned address `sanctioned_by` is built from every non-hidden tier-0 `sanctioned` row: `ofac-0xb10c` gives `{list: "OFAC SDN", authority: "Office of Foreign Assets Control", program: "", dataset}`; an `os-*` row gives its stored sanction JSON. Duplicates by list are merged (OFAC from both copies is one entry naming both datasets). Lists are named in a fixed order — OFAC (either copy), UK, France, Japan, Israel, FBI — and the same order breaks ties when choosing the shown row, so a Garantex address is labelled from OFAC, not from whichever dataset sorts first (added during 2.1). `sanctioned_as` is the holder's name when any OpenSanctions row has a holder; otherwise the existing claim from other datasets. The label's `entity` is that holder (`how` `sanctions list`), per the modified entities requirement.

### 7. Holders in the entities table

Holders go into the existing `entities` table with id `os:<id>`, dataset `opensanctions`, and three new columns: `schema` (default `Organization` for existing rows), `topics` (JSON list) and `sanctions` (JSON list). Because one holder can be named by several sources and `entities` has one row per id, each source's view of its holders is kept in a new table `sanction_holders` (id, dataset, schema, name, aliases, jurisdictions, topics, sanctions, lastmod; key (id, dataset)), replaced with the source; the `entities` rows of dataset `opensanctions` are rebuilt from it in the same transaction (added during 1.1). Kept properties: `name`, `alias`, `weakAlias` (as aliases), `country`/`jurisdiction`/`nationality` (as jurisdictions), `website`, `topics`. Everything else is dropped at parse time (decision 3 pass 2 copies only the allowed keys). A holder's record is rebuilt from all stored `os-*` sources that name it, so dropping one source removes only its sanctions. Aliases feed `entity_aliases`, so `labels entity garantex` finds `os:` records next to GraphSense `garantex` and lists both as candidates.

### 8. OFAC copy comparison

After both OFAC datasets are stored, two SQL `EXCEPT` queries on `imported.key` give the counts printed as "OFAC copies: N only in OpenSanctions, M only in 0xB10C". No address list is printed (they can be large); `labels why` shows per address which copies have it.

### 9. Network and offline

New host `data.opensanctions.org`, contacted only by `update-labels --opensanctions`, with plain GETs: the catalog, six `index.json` files, and at most six `entities.ftm.json` artifacts (URLs taken from the index, accepted only when they are `https://data.opensanctions.org/…`). Nothing about the user or any investigated address is sent. Lookups read SQLite only; `--offline` changes nothing and `--fresh` does not apply (update-labels always checks versions).

## Risks / Trade-offs

- **Non-commercial licence.** Users who trace funds commercially must license the data from OpenSanctions. Mitigation: opt-in flag, licence printed on import and cited per label, README section. ChainRecon ships none of the data.
- **Israel's seizure orders as `sanctioned`.** They are administrative seizure orders against terror financing, not a sanctions list in the OFAC sense, and some may name addresses that pass through exchanges. Typing them `sanctioned` gives risk 100. Mitigation: programme named in `sanctioned_by`; curated `known.json` entries still win; open question below.
- **Upstream format drift.** OpenSanctions may rename currencies or move wallets to other sources. Mitigation: per-currency skip counts in the output, the "not imported" catalog warning, fixture-based selftest.
- **Two OFAC copies disagreeing** is shown, not resolved; either one flags the address (fail-closed for sanctions).
- **Holder names of persons** are personal data. They are already public on official lists; only the name, aliases, countries, topics and sanctions are kept.

## Open Questions

- Should `il_mod_crypto` be `sanctioned` (default in this proposal) or a separate weaker kind until the risk engine (4.8) adds a "seizure order" type?
- Should curated `entities.json` get `same_as` links from `cr:garantex` / GraphSense `garantex` to the OpenSanctions holders now, or after 4.8?
