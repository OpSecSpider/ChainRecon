# Design

## Context

Entities live in `bulk_labels.sqlite` (`entities`, `entity_aliases`; add-entity-model): 3,829 GraphSense actors, the curated `cr:` records and 125 OpenSanctions holders on the owner's machine (3,867 `Organization`, 86 `Person`, 1 `Company`). `labels entity` / `GET /api/entity` go through `entities.describe()`. The ICIJ archive (facts in proposal.md) is ~73 MB zipped, ~625 MB unzipped, ~1.6 M named nodes.

## Decisions

### 1. Opt-in flag, conditional download, archive kept

`update-labels --icij` sends one GET to `offshoreleaks-data.icij.org/offshoreleaks/csv/full-oldb.LATEST.zip`, with `If-Modified-Since` set to the stored `Last-Modified` once there is one. 304 → no download, the report says "unchanged since <date>". 200 → stream to `icij/full-oldb.zip.part` with the 200 MB cap, check it opens as a zip with the five `nodes-*.csv` members, then rename over `icij/full-oldb.zip`. Any failure keeps the old archive and old matches and prints the error. Redirects are followed only to the same host.

The archive is kept (~73 MB) because matching depends on the entities, which change on every `update-labels`; re-downloading 73 MB to re-match would be wasteful and would contact ICIJ without `--icij`. Alternative considered: store only matches and re-download on each `--icij` — rejected for the reason above. `--icij --drop` deletes the archive, the table and the dataset row.

What is sent: an HTTP GET with ChainRecon's generic User-Agent and the date header. No address, entity name or key.

### 2. Stream parse, nothing unzipped to disk

`zipfile.ZipFile.open(member)` wrapped in `io.TextIOWrapper(encoding="utf-8", errors="replace")` and `csv.DictReader`, with `csv.field_size_limit` raised to 1 MB per field. Members read: `nodes-entities.csv`, `nodes-officers.csv`, `nodes-intermediaries.csv`, `nodes-others.csv` (kinds `entity`, `officer`, `intermediary`, `other`). `nodes-addresses.csv` (postal addresses) and `relationships.csv` are not read. A member whose uncompressed size is above 1 GB, or a header missing `node_id`, `name` or `sourceID`, fails the import before anything is replaced. Largest structure in memory: the dict of normalised entity names (~12 k keys) plus the match list; rows are never held.

### 3. Normalisation and match rule

`icij_norm(name)`: untrusted-text plain → NFKD, drop accents → lower case → every non-alphanumeric run to one space → strip → drop trailing legal-form tokens repeatedly from a fixed list (`ltd limited inc incorporated corp corporation co company llc llp lp plc sa ag gmbh bv nv oy ou as sarl srl spa pte pty sdn bhd kk`; dotted forms such as `S.A.` and `B.V.` reach this list as `s a`, `b v` and are dropped as pairs; `oü` becomes `ou` after accent folding). `holdings`, `group` and `international` stay: they distinguish names. Result compared by equality.

Rules:
- Every stored entity contributes its `name` and its aliases (`entity_aliases` keeps bulk-normalised forms without spaces, so the raw alias strings from the entity record are used instead).
- A form shorter than 4 characters, or equal to a stop word (`exchange wallet bank trust capital finance crypto bitcoin coin token global`), is not matched.
- `Person` entities: only against `officer` and `intermediary` nodes, and only forms with at least two words. Officer names in ICIJ come in both orders ("KIM SOO IN", "DAVID, RONALD"); a comma form "LAST, FIRST" is also compared as "FIRST LAST". No other reordering.
- Organisation entities (any other schema): against all four kinds.
- One ICIJ node can match several entities; each pair is stored.

Expected volume: GraphSense actor names are mostly brands (`binance`, `kucoin`), so matches will be few and mostly real companies with that brand name — or unrelated namesakes; that is why output says "same name only". The live check (task 3.1) records counts and a sample for the owner to judge; if one entity collects absurd numbers (a generic name), it goes on the stop list.

### 4. Storage

```
offshore_leaks (entity_id TEXT, node_id TEXT, kind TEXT, name TEXT, jurisdiction TEXT,
                countries TEXT, leak TEXT, valid_until TEXT, matched_on TEXT,
                PRIMARY KEY (entity_id, node_id)) WITHOUT ROWID
offshore_leaks_counts (entity_id TEXT PRIMARY KEY, total INTEGER) WITHOUT ROWID
```
plus a `datasets` row `icij-offshore-leaks` (title, source URL, licence "ODbL 1.0 (database), CC BY-SA (contents)", `version` = GENERATED_ON date, `count` = matches, `imported_at`) and the stored `Last-Modified`. `jurisdiction` is `jurisdiction_description` for entities/others; officers and intermediaries have `countries` only. Replaced in one transaction per match run. At most 100 rows per entity, the first in archive order (members read in the order entity, other, intermediary, officer; rows in each file come by node id); `offshore_leaks_counts` keeps the full number.

### 5. Re-match hook

After `update-labels` replaces the GraphSense, curated or OpenSanctions entities, if `icij/full-oldb.zip` exists, matching runs again from the archive (no network) and the report prints "ICIJ matches redone: N". A match whose entity no longer exists is dropped by the rerun. Cost: one pass over ~300 MB of CSV; to be timed in task 3.1 (expected well under a minute). If it is slow, the fallback is to re-match only when `--icij` is given and mark the matches "as of <date>".

### 6. Output

All ICIJ text is untrusted (it is leaked registry data): Rich-escaped in the terminal, JSON strings as-is, never rendered as HTML by this change. The node URL is built by ChainRecon from the numeric `node_id` (a node id that is not all digits gives no URL) and printed as text. Each block carries the citation "Source: ICIJ Offshore Leaks Database (ODbL; contents CC BY-SA), <leak>, <valid_until>".

`labels why` line only when the resolved entity has matches; it names the count, never the matches, so a namesake cannot crowd the label view.

### 7. Personal data

The officer file names private people. Only rows whose name equals a stored entity name are kept, and only for `Person` entities that are already in ChainRecon (today: sanctioned persons from OpenSanctions). Postal addresses and relationships are never read. The archive itself is kept unchanged under `~/.chainrecon` like other downloaded datasets; `--drop` removes it.

### 8. Licence

ODbL requires attribution and share-alike for a publicly used derived database; ChainRecon keeps the derived table on the user's machine and does not publish it. `licenses-third-party/icij/NOTICE` names ICIJ, the two licences and the citation rule; the README tells users who publish matches to cite ICIJ and keep share-alike.

## Risks

- Namesakes: an exchange brand equal to an unrelated BVI shell. Mitigated by wording ("same name only, not a finding"), no label/risk effect, and the live sample review.
- ICIJ renaming the archive or members: the import fails with the missing-member error and keeps the previous data.
- ODbL obligations if a user publishes exported matches: documented, not enforced.

## Open questions for the owner

1. Keep the 73 MB archive for offline re-matching (default), or download it again on every `--icij`?
2. Match `Person` entities (sanctioned persons) against ICIJ officers (default: yes, two-word names only), or organisations only?
