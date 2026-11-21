# Proposal

## Why

ChainRecon's only sanctions source is 0xB10C's extract of the US OFAC SDN list: one flat list of addresses per ticker, with no name of who was listed, under which programme, or whether any other government listed the same wallet. The sanctioned party's name comes only from weaker datasets' tags (GraphSense `aidecisions_ofac`, wallet-attribution), and an address listed by the UK, France or Japan but not by OFAC is not flagged at all.

OpenSanctions republishes the official lists in FollowTheMoney (FtM) form, where every crypto wallet is a `CryptoWallet` entity whose `holder` is the listed Person or Organization, with the `Sanction` records (authority, programme, source URL) attached to that holder. Checked on 2026-11-20 against `data.opensanctions.org`: the `default` collection has 14,123 wallets, all from seven source datasets:

| Source dataset | Wallets | Holders (examples) | Export size |
|---|---|---|---|
| `il_mod_crypto` (Israel NBCTF seizure orders) | 1,732 (958 exchange account ids only, no address) | persons, exchangers; terror financing | 2.5 MB |
| `us_ofac_sdn` | 1,081 | Garantex Europe OU, Grinex, Cryptex, SUEX, Chatex, Hydra, Blender.io, Lazarus | 54 MB |
| `gb_fcdo_sanctions` | 59 | Xinbi, Garantex Europe OU, EXMO, Rapira | 21 MB |
| `us_fbi_lazarus_crypto` | 33 | Lazarus Group (Stake.com theft) | 19 KB |
| `jp_mof_sanctions` | 26 | Lazarus Group, Wu Huihui | 8.8 MB |
| `fr_tresor_gels_avoir` | 6 | Garantex | 31 MB |
| `ransomwhere` | 11,186 | — (already imported directly from Zenodo) | — |

The EU and UN consolidated lists and the PEP collection carry no wallets today, so "EU/UK/UN sanctions, PEPs linked to addresses" in phase-4 item 4.3 shrinks to the UK, France and Japan lists plus Israel's orders and the FBI Lazarus list. Each source's export is small; the whole `default` file (2.6 GB) is not needed.

The entity model (4.5, `entities` spec) was built with FtM names so these holders can be stored as entities without conversion. 4.3 is the item that uses it.

## What Changes

- **New opt-in import.** `chainrecon update-labels --opensanctions` downloads, for each of six OpenSanctions source datasets (all of the above except `ransomwhere`), that dataset's `index.json` and, when its `version` differs from the stored one, its `entities.ftm.json`. Each source becomes its own ChainRecon dataset (`os-us_ofac_sdn`, `os-gb_fcdo_sanctions`, …), replaced in one transaction like every other list; a failed or unreadable download keeps the previous copy. Without the flag nothing changes and data.opensanctions.org is not contacted. The output prints the licence (CC BY-NC 4.0, non-commercial; commercial use needs a licence from OpenSanctions) once, per dataset the wallet count, skipped rows (account ids without an address, currencies ChainRecon does not trace, invalid addresses) and "unchanged since <version>" when nothing was downloaded, and lists any new OpenSanctions source tagged `sector.crypto` that is not imported.
- **Types.** Wallets from the four government sanctions lists (OFAC, UK, France, Japan) are typed `sanctioned`, strength 3, `official-list`. Israel's NBCTF seizure orders are typed `sanctioned` too, with their programme named (OpenSanctions files them under its `sanctions` collection; see design open question). FBI's Lazarus wallets are typed `scam` with category `hack` (the existing mapping for a service hack), strength 3, since the FBI attributes a theft, not a sanction. Decision 12 of add-open-attribution-sources stays: `sanctioned` comes only from the current download of an official list; a wallet removed upstream loses the flag on the next import.
- **Holders as entities.** Each wallet's holder is stored as an entity with id `os:<OpenSanctions id>` (canonical ids, so Garantex in the US, UK and French lists is one record), FtM `schema` (`Person`, `Organization`, `Company`, `LegalEntity`), name, aliases, countries, topics and its sanctions (authority, programme, list, start date, source URL). Nothing else from the holder is kept: no birth dates, identity or tax numbers, postal addresses. For a sanctioned address the entity is its holder, resolved as `how` `sanctions list`.
- **Output.**
  - The label of a sanctioned address names every current list that has it: `sanctioned_by` in label JSON (`/api/label`, `/api/profile`, JSON reports, case files, evidence provenance) as `[{list, authority, program, dataset}]`, and `sanctioned_as` with the holder's name. Text output: "Sanctioned: OFAC SDN, UK FCDO — GARANTEX EUROPE OU".
  - `labels why` shows each OpenSanctions row with its source publisher, programme, source URL, the OpenSanctions version and the licence, and the holder entity.
  - `labels entity garantex` finds OpenSanctions holders alongside GraphSense and curated entities (several candidates are listed, not merged); `--json` / `GET /api/entity` return the holder's FtM `schema` instead of always `Organization`, and its sanctions.
  - `update-labels` notes how many OFAC addresses are only in 0xB10C's copy or only in OpenSanctions' copy; either copy makes the address sanctioned.
  - Reports and evidence packs cite "OpenSanctions (CC BY-NC 4.0), source: <publisher>" for every label taken from it.

Not in scope: the OpenSanctions API (needs a key and would send addresses under investigation to a third party — decision 7); the full `default`, `peps` or `sanctions` collection files; entity-name screening of counterparties (a name match is not an address match; later, with 4.23); OpenSanctions `ransomwhere` (already imported); merging OpenSanctions holders into GraphSense or curated entities (a curated `same_as` may be added later); a DPRK or high-risk-exchange risk type (4.8); ownership chains above the holder.

Affected: CLI `update-labels` (new `--opensanctions`), `label`, `labels why`, `labels entity`, and every command that prints a label (`trace`, `investigate`, `profile`, `report`, `evidence`); web routes `/api/label`, `/api/profile`, `/api/entity`, `/api/trace` nodes (label carries `sanctioned_by`); output files: JSON reports, case files and evidence packs gain `sanctioned_by` and the OpenSanctions citation.

**New network host:** `data.opensanctions.org`, only on `update-labels --opensanctions`. It receives plain GET requests for public files (`/datasets/latest/<name>/index.json`, then the artifact URL the index names, and the catalog `/datasets/latest/index.json`); no address, key or user data is sent. Needed because no other host publishes these lists with their holders in one format. No API key. No new dependency (the FtM JSON lines are parsed with `json`). No new file under `~/.chainrecon`: rows go to the existing `imported` table, holders to the existing `entities` table (new columns `schema`, `topics`, `sanctions`) with each source's view in a new table `sanction_holders`, versions to the existing `datasets` table (new column `version`), all upgraded in place in `bulk_labels.sqlite`; downloads are streamed to a temporary file in `~/.chainrecon` and deleted after the import.

**Caps** (Resource limits; this change walks no graph): downloads are capped at 200 MB per file (larger is an error that keeps the previous copy; the largest today is 54 MB); `labels entity` keeps its existing caps (default 50, 1–1000 addresses, 20 candidates). Caching: each dataset is stored until the next `update-labels --opensanctions` and re-downloaded only when OpenSanctions publishes a new version; lookups read SQLite only, so `--offline` behaves the same and `--fresh` does not apply.

## Capabilities

### New Capabilities
- `sanctions-lists`: the OpenSanctions import (`--opensanctions`, sources, version check, licence, skipped rows), types per source, holder entities with minimal personal data, `sanctioned_by` / `sanctioned_as` in label output, citations, OFAC copy comparison.

### Modified Capabilities
- `network-access`: "Known hosts only" adds data.opensanctions.org, only on `update-labels --opensanctions`.
- `entities`: an address's entity can come from a sanctions list's holder (`how` `sanctions list`); entity JSON gives the FtM schema of the record (`Person` for an OpenSanctions person) and its sanctions.

## Impact

- Code: `labels/labels.py` (OpenSanctions fetcher, source list, OFAC copy comparison), `labels/bulk.py` (columns, upgrade, `sanctioned_by`, holder as entity), `labels/entities.py` (schema, sanctions in records and JSON), `labels/audit.py` (citation, provenance), `cli.py` (`update-labels --opensanctions`, `labels why`, label line), `webapp.py`, `report.py`, `evidence.py`, `web/index.html` (side panel lists), `selftest.py` (fixture FtM files, no network).
- Docs: `openspec/docs/architecture.md` (hosts, data), `openspec/docs/security.md` (new host, what is sent), `README.md` (`--opensanctions`, licence), `licenses-third-party/` (OpenSanctions notice), `ЛОКАЛЬНІ-ЗМІНИ.md`.
