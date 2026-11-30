# Proposal

## Why

Phase-4 item 4.23: once an address resolves to an entity (4.5) — a GraphSense actor, a curated `cr:` record or an OpenSanctions holder (4.3) — the next question an investigator asks is whether that name shows up in the offshore-company leaks: a shell company in the Panama or Pandora Papers with the same name as an exchange, a sanctioned person named as an officer of a BVI company. Today that is a manual search on offshoreleaks.icij.org per name.

ICIJ publishes the whole Offshore Leaks Database as one bulk CSV archive. Checked on 2026-11-29:

- URL `https://offshoreleaks-data.icij.org/offshoreleaks/csv/full-oldb.LATEST.zip`, plain GET, no key, no account; 72,783,104 bytes, `Last-Modified: Thu, 26 Nov 2026 16:14:55 GMT`, a member `GENERATED_ON_20261126.txt` naming the build date.
- Members (compressed / uncompressed): `nodes-entities.csv` 26.6 / 198.9 MB (offshore companies: `node_id, name, original_name, former_name, jurisdiction, jurisdiction_description, company_type, address, …, status, service_provider, …, country_codes, countries, sourceID, valid_until, note`), `nodes-officers.csv` 10.6 / 91.0 MB (`node_id, name, countries, country_codes, sourceID, valid_until, note`), `nodes-intermediaries.csv` 0.8 / 4.1 MB, `nodes-others.csv` 0.05 / 0.4 MB, `nodes-addresses.csv` 11.6 / 72.5 MB (postal addresses), `relationships.csv` 23.1 / 259.2 MB.
- `sourceID` names the leak: "Panama Papers", "Bahamas Leaks", "Paradise Papers - Aruba corporate registry", …; `valid_until` says how current it is ("current through 2015").
- Licence (offshoreleaks.icij.org/pages/database): the database is under the Open Database License (ODbL), its contents under Creative Commons Attribution-ShareAlike; ICIJ must always be cited.

The data holds no crypto addresses. Its use here is a name pivot from an entity ChainRecon already knows to offshore records with the same name — a lead to check, never a label.

## What Changes

- **New opt-in import.** `chainrecon update-labels --icij` downloads the ICIJ archive (conditional GET: skipped when `Last-Modified` equals the stored one) into `~/.chainrecon/icij/full-oldb.zip`, then matches it. Without the flag nothing changes and offshoreleaks-data.icij.org is not contacted. The output prints the licence and citation once, the archive's build date, rows read per node kind, matches found and how many entities have any.
- **Matching, offline.** The names of every stored entity (name, aliases; GraphSense, curated and OpenSanctions records) are compared with the `name` of ICIJ entities, officers, intermediaries and others after normalising (case, accents, punctuation, spacing, and a trailing legal form such as `LTD`, `LIMITED`, `INC`, `LLC`, `OÜ`, `S.A.`). Only exact equality after normalising counts; no fuzzy matching. A person entity (`Person` schema) is compared only with officers and intermediaries and only when its normalised name has at least two words; names shorter than 4 characters and a short stop list ("exchange", "wallet", "bank", "trust", …) never match. Matching is redone, without network, whenever `update-labels` replaces GraphSense, curated or OpenSanctions entities and the archive is present.
- **What is stored.** Only matched nodes, in a new table `offshore_leaks` in `bulk_labels.sqlite`: entity id, ICIJ node id, node kind, name as ICIJ spells it, jurisdiction, countries, `sourceID`, `valid_until`, and which entity name matched. No postal addresses, no relationships, no unmatched rows. At most 100 matches per entity are kept; the count beyond is stored.
- **Output.**
  - `chainrecon labels entity QUERY` adds a section "Offshore Leaks (ICIJ) — same name only, not a finding": the count and the first 20 matches with name, kind, jurisdiction or countries, leak and its date note, and the node page `https://offshoreleaks.icij.org/nodes/<node_id>` as plain text.
  - `labels entity --json` and `GET /api/entity` gain `offshoreLeaks: {count, shown, matches: [{nodeId, name, kind, jurisdiction, countries, leak, validUntil, matchedOn, url}], source, licence, generated}`; `null` when the archive was never imported.
  - `labels why ADDRESS` adds one line when the resolved entity has matches: "ICIJ Offshore Leaks: N same-name records for <entity> — `labels entity <id>`".
- **No effect on labels or risk.** A match gives no label, type, category or risk, is not merged into the entity, and does not appear in traces, graphs, reports, case files or evidence packs.

Not in scope: OCCRP Aleph (needs an account and an API key; terms first); the ICIJ REST or Reconciliation API (would send the names under investigation to ICIJ); free-text search of the leaks by arbitrary name; walking ICIJ relationships (officer → company → address); fuzzy or transliterated name matching; showing matches in the web side panel or graph.

Affected: CLI `update-labels` (new `--icij`), `labels entity`, `labels why`; web route `/api/entity`. No output file changes.

**New network host:** `offshoreleaks-data.icij.org`, only on `update-labels --icij`. It receives one GET (with `If-Modified-Since` after the first download) for the public archive; no address, entity name, key or user data is sent. Needed because no other source publishes the Offshore Leaks names in bulk.
**No API key, no new dependency** (`zipfile`, `csv` from the standard library).
**New file under `~/.chainrecon`:** `icij/full-oldb.zip` (~73 MB), kept so that matching can be redone offline when entities change instead of downloading the archive again. `update-labels --icij --drop` deletes it and the table.
**Caps:** the download is refused above 200 MB (the previous archive and matches stay); a member is read as a stream, row by row, and members above 1 GB uncompressed are refused; 100 stored matches per entity; `labels entity` shows 20 matches (the JSON the same, with `count`). Caching: the archive and matches stay until the next `update-labels --icij`; lookups read SQLite only, so `--offline` gives the same output and `--fresh` does not apply. No graph walk.

## Capabilities

### New Capabilities
- `offshore-leaks`: the ICIJ import (`--icij`, conditional download, licence, caps), offline name matching against entities, what is stored, how matches are shown in `labels entity`, `/api/entity` and `labels why`, and that they never label or score an address.

### Modified Capabilities
- `network-access`: offshoreleaks-data.icij.org is contacted only by `update-labels --icij`.

## Impact

- Code: new `labels/icij.py` (download, stream parse, normalise, match), `labels/bulk.py` (table, re-match hook after entity replacement), `labels/entities.py` (`offshoreLeaks` in `describe`), `cli.py` (`--icij`, `--drop`, entity section, why line), `webapp.py` (nothing beyond `describe`), `selftest.py` (a small fixture zip, stubbed HTTP).
- Docs: `openspec/docs/architecture.md` (host, file, table), `openspec/docs/security.md` (new host, what is sent), `README.md` (what a match means, licence and citation), `licenses-third-party/icij/` (ODbL and CC BY-SA notice), `ЛОКАЛЬНІ-ЗМІНИ.md`.
