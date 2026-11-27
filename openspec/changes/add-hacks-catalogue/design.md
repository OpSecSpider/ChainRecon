# Design

## Context

- **Labels.** `labels.lookup(addr)` returns the one shown label: `known.json` first, then imported lists (`imported` table of `bulk_labels.sqlite`, with `dataset`, `name`, `type`, `category`, `actor`). Hack-like categories today: wallet-attribution `hack` (169 rows on the owner's machine), GraphSense `service_hack` (228), `os-us_fbi_lazarus_crypto` `hack` (33). `risk.py` maps them to the `hack` category (85).
- **Curated records.** `labels/entities.json` holds curated entities; custodial mixers (4.14) are entity records with a `mixer` block whose addresses are cited `known.json` entries plus sanctions rows read at run time (`mixers.py`). The catalogue follows that pattern.
- **Evidence.** `audit.evidence(addr)` feeds `labels why`.
- **Cases.** `case.py` keeps the case's addresses; `casefile.py` renders HTML/PDF/JSON; untrusted text goes through `untrusted.py`.
- **Reference cases.** `tools/fixtures/cases/<id>/case.json` (title, seed, sources, facts) checked by `tools/reference_cases.py`.

## Goals / Non-Goals

**Goals:**
- Name the incident behind an address, with date, loss, how, attribution and sources.
- Keep every incident address traceable to a cited source, or marked as linked by name.

**Non-Goals:**
- Downloading a hacks list (decision 1).
- Labels or risk from the catalogue.
- Complete coverage: the catalogue is curated and says so.

## Decisions

### 1. Own curated catalogue, no download

Checked 2026-11-27. DefiLlama `api.llama.fi/hacks` returns 1,378 incidents (810 KB) with `name`, `date`, `amount`, `chain`, `classification`, `technique`, `targetType`, `description`; `source` is empty in all rows and only one description holds an address. defillama.com/terms (effective 24 June 2025) covers the public API, licenses use "for personal, non-commercial purposes", forbids automated access, mirroring and republishing the data; the free API docs (api-docs.defillama.com) do not list `/hacks`, the Pro list does. SlowMist Hacked publishes no API, export or terms. The owner chose a curated catalogue (2026-11-27). Records are written for ChainRecon from primary sources; amounts and dates are taken from the cited source, not from DefiLlama. DefiLlama may be cited as a secondary source URL in a record, like any web page, but nothing is fetched from it.

### 2. Record format

`labels/hacks.json` is a JSON list:

```json
{
  "id": "bybit-2025",
  "name": "Bybit",
  "date": "2025-02-21",
  "victim": {"name": "Bybit", "kind": "exchange", "entity": "bybit"},
  "chains": ["eth"],
  "loss": {"usd": 1460000000, "stated": "about 401,000 ETH and staked ETH", "source": "<url>"},
  "how": "One sentence in our own words.",
  "attribution": {"actor": "DPRK (TraderTraitor / Lazarus)", "by": "FBI PSA 250226", "url": "<url>"},
  "names": ["bybit exploiter", "bybit hacker"],
  "sources": [{"title": "...", "url": "...", "kind": "victim|law-enforcement|court|research"}],
  "case": "bybit-2025",
  "checked": "2026-11-28"
}
```

Required: `id` (lower-case slug, `<victim>-<year>`, `-2` suffix for a second incident that year), `name`, `date` (ISO; month precision allowed as `2023-06`), `chains` (ChainRecon chain ids, may include chains ChainRecon does not read, listed as given), `how`, `sources` (at least one of kind `victim`, `law-enforcement` or `court`), `checked`. Optional: `victim.entity` (must exist in `entities.json`), `loss`, `attribution` (must name who attributes it), `names`, `case`. `victim.kind`: `exchange`, `bridge`, `defi`, `wallet`, `custodian`, `chain`, `other`. A record that fails validation stops the load with the record's id and the field; selftest loads the shipped file.

### 3. Addresses: cited and linked by name

- **Cited.** A `known.json` entry with `"incident": "<id>"`. It keeps its own `source` and `source_kind`; attacker entries get `type: scam` as today (no label change), and are added only from a cited post-mortem, law-enforcement notice or court filing named in `source`. An unknown incident id fails selftest.
- **Linked by name.** An `imported` row whose category maps to `hack` in `risk.py` and whose normalised name (`bulk.normalise`) starts with a normalised `names` alias of exactly one incident, and whose chain is one of the incident's chains. Aliases must be at least two words and no alias may be a prefix of another incident's alias (selftest). Rows matching aliases of two incidents are linked to none and counted as ambiguous in `hacks show`. Read per call, never stored.
- **Not linked:** FBI Lazarus rows by actor alone (one actor, many incidents), freezes, clusters, Tornado pairings.

### 4. Outputs

- `hacks list`: date, id, name, victim kind, chains, loss (stated), number of cited and name-linked addresses; newest first; `--chain`, `--since`; `--json` with the records and counts.
- `hacks show ID` (id, or name in any case): the record, sources with kinds, attribution with who made it, then addresses by chain: `cited` rows with their source, `linked by name` rows with dataset and upstream name. Max 1,000 rows, then "and N more". `--json` carries everything with `"link": "cited" | "name"`.
- `labels why ADDR`: `incident   : Bybit, 2025-02-21 (bybit-2025) — cited in known.json` or `— linked by name from wallet-attribution "Bybit Exploiter 12"`.
- Cases: "Incidents touched" — each incident whose cited or linked addresses are in the case, with the case addresses that tie it, at most 50 incidents. In HTML, URLs pass `_safe_url` and names go through the escaping used for case text.
- Reference cases: `case.json` gains `"incident"`; `reference_cases.py` prints the incident line and fails when the id is unknown.

### 5. Wording

An incident line says what sources state: "Bybit (2025-02-21): about 401,000 ETH and staked ETH taken, per Bybit; attributed to DPRK by the FBI". A name link says "linked by name — the upstream label's name matches the incident; not checked against a post-mortem". No output says an address "is the hacker".

### 6. Seed

Task 1.1 picks about 30 incidents from 2016–2026 with a victim or law-enforcement source: at least the three reference cases (Bybit 2025, Ronin 2022, DMM 2024), incidents already in `known.json` (Coldcard 2026, AFX Trade 2026), and large ones whose attacker addresses a law-enforcement notice lists (e.g. Harmony Horizon 2022, Atomic Wallet 2023, Stake 2023, Alphapo 2023, WazirX 2024). Each record's facts and every new address are read from the cited page on the day in `checked`; HANDOFF.md lists what was read.

## Risks / Trade-offs

- **Coverage is small.** A wallet from an uncatalogued hack keeps its label and gets no incident. Outputs never say "no incident" as if it meant "not a hack".
- **Name links can be wrong.** Upstream names vary; the two-word alias rule, the chain check and the ambiguity rule limit it, and every name link is marked.
- **Upkeep.** New incidents need a record; README says how to propose one (issue with a primary source).
