# Proposal

## Why

ChainRecon's risk is one number per label type (`labels.RISK`: sanctioned 100, mixer 90, scam 85, bridge 40, exchange 20, the rest 0), taken from the one label shown for an address. Three things follow from that, checked against the code and the owner's label database on 2026-11-21:

- **Wrongdoing is flattened into `scam`.** Ransomware (ransomwhere, 11,178 addresses), hacks (wallet-attribution `hack` 169, eth-labels `*-exploit`, GraphSense `service_hack`) and the FBI's 33 Lazarus wallets are all type `scam` with the original category kept as text; wallet-attribution `darknet`, `terrorism` and `extremism` rows and GraphSense concepts with no type stay `unknown`, risk 0. The design of add-open-attribution-sources (decisions 3, 11, task notes) and add-opensanctions left these to "the risk engine".
- **The sanctions programme is stored but not used.** OpenSanctions rows carry the programme: on the owner's machine OFAC `CYBER2` 376 addresses, `ILLICIT-DRUGS-EO14059` 147, `FTO` 131, `TCO` 81, `DPRK4` 67, `SDGT` 48, `DPRK3` 33, `DPRK2` 9; the UK counter-terrorism regulations 8; Israel's NBCTF orders 600. Nothing tells the investigator that an address is DPRK- or terror-financing-related rather than "sanctioned".
- **Sanctions do not fail closed.** (a) A curated `known.json` entry is shown before any official list, so a curated address with another type that OFAC later lists keeps that type and gets neither risk 100 nor a `sanctioned_by` line (none today: 0 of 818 curated addresses, but nothing prevents it). (b) A hidden official row stops counting. (c) `assess` checks sanctions exposure only among the top `--branching` (default 5) outgoing counterparties by value and never among senders, so a small payment to or from a sanctioned wallet is not seen. (d) Nothing says when no sanctions list is loaded at all: an unknown address reads "risk 0/100" whether or not the user ever ran `update-labels`.

Phase-4 item 4.8 asks for a risk engine: sanctions (fail-closed), scam, darknet, ransomware, hacks, DPRK/Lazarus, high-risk exchanges/OTC.

## What Changes

- **Risk categories beside the type.** The label `type` stays what it is now (exchange, mixer, sanctioned, scam, bridge, dex, service, unknown): it drives trace decisions (where the trail stops, DEX and bridge hints), colours and filters, and splitting `scam` would change all of them. Instead every address gets a list of **risk categories** from a fixed vocabulary — `sanctions`, `dprk`, `terrorism`, `ransomware`, `hack`, `darknet`, `scam`, `mixer`, `high-risk-exchange` — each with its weight, the dataset and the row that gave it (list, programme or source category). The risk score becomes the maximum of the type's existing weight and the categories' weights, so no score goes down; it is never a sum.
- **Where categories come from** (fixed mapping tables in code, listed in design.md):
  - `sanctions` 100: every current official sanctions row for the address (`ofac-0xb10c`, `os-*` sanctions datasets), whatever label is shown — also when a curated entry is shown, when it is disputed, and when the row is hidden on this machine (shown as hidden, still counted).
  - `dprk` 100: OFAC programmes `DPRK*`; the FBI Lazarus list; any OpenSanctions row whose holder is a holder of the FBI list (Japan's Lazarus wallets).
  - `terrorism` 100: OFAC `SDGT` and `FTO`; the UK Counter-Terrorism regulations; Israel's NBCTF orders; shown-label categories `terrorism`, `extremism` and GraphSense terrorism concepts.
  - `ransomware`, `hack`, `darknet`, `scam` 85: from the shown label's dataset and category (ransomwhere and `ransomware:*`; `hack`, `heist`, `exploit`, `*-exploit`, `service_hack`, the FBI list; `darknet` and GraphSense `dark_web` (its `market` concept covers legitimate markets too, so it gives nothing); any other `scam`).
  - `mixer` 90: shown type `mixer` (unchanged weight).
  - `high-risk-exchange` 70: the shown label's entity is a curated `cr:` record marked `"risk": "high-risk-exchange"` with a cited source (sanctions notice, FinCEN section 311 finding). Curated records for Garantex, Grinex, Cryptex, SUEX, Chatex, Bitzlato and Huione are added, and the existing MEXC record is flagged after FinCEN's 2026-11-06 section 9714 order, with `same_as` to the GraphSense ids that exist (to verify against the ActorPack).
  Other rows that are not shown keep not raising risk (they stay visible in `labels why`), so a community tag on an exchange hot wallet cannot turn it red. Heuristic rows never give a category.
- **Sanctions screening status.** Every risk answer says whether sanctions lists are loaded and how old they are: `screening` = the stored sanctions datasets with their import dates, `screened` (at least one official sanctions dataset present) and `stale` (the newest one older than 30 days). With none loaded the text is "sanctions lists not loaded — not screened" instead of a bare "risk 0/100"; with stale lists, "sanctions lists from <date>".
- **Exposure checks see every counterparty.** `assess` (and the profile, investigate and report outputs built on it) check every counterparty in the history it already read, in both directions and for any amount, for `sanctions`, `dprk` and `terrorism`; other categories keep the top-N rule. New signals "received from sanctioned / DPRK / terrorism-listed wallet" and per-category outgoing exposure replace the four fixed exposure buckets; weights in design.md. A dust floor or the `--branching` limit never hides a sanctions, DPRK or terrorism counterparty.
- **Output.**
  - `chainrecon label ADDRESS`: "risk 100/100 — sanctions (OFAC SDN · DPRK3), dprk"; the unknown-address line adds the screening state.
  - Label JSON (`/api/label`, `/api/profile`, `/api/trace` node labels, JSON reports, case files, evidence provenance) gains `risk_categories: [{category, weight, dataset, basis, hidden}]` and `screening: {screened, stale, lists: [{dataset, imported_at}]}`; the integer `risk` / `risk_score` keeps its name and meaning (now the maximum).
  - Trace findings carry `risk_categories`; case files (Markdown, HTML) and evidence packs get a "Risk categories" table per subject and finding and the screening line; the web side panel shows the categories as chips (escaped text).
  - `labels why` lists, per row, which category it gives or that it gives none because it is not the shown label.

Not in scope: new label types or changes to trace decisions; indirect (multi-hop) exposure percentages — a later step on top of 4.7/4.6 graphs; PEPs and name screening (4.23); a user-editable weights file; Tornado Cash linking (4.13) and custodial mixer seeds (4.14), which will feed `mixer` later; Chainabuse (4.19).

Affected: CLI `label`, `labels why`, `profile`, `assess` output inside `investigate` / `report` / `evidence`, `trace` findings; web routes `/api/label`, `/api/profile`, `/api/trace`, `/api/report`, the side panel; output files: JSON reports, case files (MD/HTML/JSON) and evidence packs (JSON/HTML/MD/PDF).

**Network, keys, dependencies, files:** none. Categories are computed from rows already in `bulk_labels.sqlite` and from `known.json` / `entities.json`; nothing new is downloaded or stored under `~/.chainrecon` (no new table or column: the programme is already in `imported.sanction`, categories are derived at lookup). `entities.json` gains a `risk` field and `risk_source` on a few curated records.

**Caps** (Resource limits): this change walks no graph. The exposure check reuses the transfers `assess` already reads (its existing limit of 1,000 rows per address) and looks up each distinct counterparty once in SQLite — at most 1,000 lookups per assessed address, no network; nothing new is cached. `--offline` behaves the same; `--fresh` only affects the transfers read, as today.

## Capabilities

### New Capabilities
- `risk-scoring`: the category vocabulary and weights, where each category comes from, the score as a maximum, sanctions fail-closed (curated, disputed and hidden), screening status, exposure over every counterparty, and how categories appear in label JSON, text, case files and the web UI.

### Modified Capabilities
- `address-labels`: "Risk by label type" — the score is the maximum of the type weight and the risk categories; an unknown address states the screening state. "Imported labels can be hidden locally" — a hidden official sanctions row still counts for risk.
- `sanctions-lists`: "FBI attribution is not a sanction" — an FBI-only Lazarus wallet stays type `scam` without a "Sanctioned" line, but its risk is 100 from category `dprk`.
- `entities`: "An address's entity comes from its label's source" — an entity still gives no label; a curated record marked `high-risk-exchange` adds that risk category to addresses whose shown label names it.

## Impact

- Code: new `src/chainrecon/risk.py` (vocabulary, mapping tables, `categories(address)`, `screening()`), `labels/labels.py` (`risk_score` → maximum, label object gains categories), `labels/bulk.py` (rows incl. hidden official ones, programme read), `labels/entities.json` and `labels/entities.py` (`risk` field), `labels/audit.py` (`labels why`), `assess.py` (exposure over every counterparty, new signals), `trace.py` (findings), `cli.py`, `render.py`, `webapp.py`, `report.py`, `evidence.py`, `web/index.html`, `selftest.py`.
- Docs: `openspec/docs/architecture.md` (risk module, data flow), `README.md` (risk categories, what a score claims and does not), `ЛОКАЛЬНІ-ЗМІНИ.md`.
