# Design

## Context

Risk today:

- `labels.risk_score(address)` = `RISK[type_of(address)]`, where `type_of` is the type of the one label `labels.lookup()` shows. `lookup()` → `attribution()` returns a curated `known.json` entry first, then the lowest-tier imported row (`bulk.lookup_imported()`: official lists, then self-published sets, then the strongest other row). `sanctioned_by` is computed only when the shown type is `sanctioned` (`labels.with_sanctions`).
- `assess.assess()` adds signal weights (sum, capped at 100): the address's own label (sanctioned 60, scam 55, mixer 45, bridge 10, exchange 5), automation, poisoning, and exposure from `chains.flows(address, chain, branching, "out")` — the top `branching` (default 5) outgoing counterparties by value, bucketed into sanctioned / mixer / exchange / bridge.
- Hidden rows (`bulk.hide`) and disputed curated entries give no type and no risk (spec address-labels).

Facts checked on 2026-11-21 in the owner's `~/.chainrecon/bulk_labels.sqlite` (no GraphSense or eth-labels imported there):

- Rows: ransomwhere 11,178 (`scam`), wallet-attribution exchange 3,466, scamsniffer phishing 2,530, wallet-attribution scam 1,932 / hack 169 / darknet 4 (`unknown`), `os-us_ofac_sdn` 1,033, `ofac-0xb10c` 1,030, `os-il_mod_crypto` 600, `os-gb_fcdo_sanctions` 59, `os-us_fbi_lazarus_crypto` 33 (`scam`/`hack`), `os-jp_mof_sanctions` 26, `os-fr_tresor_gels_avoir` 6.
- `imported.sanction` programmes (addresses): OFAC `CYBER2` 376, `ILLICIT-DRUGS-EO14059` 147, `FTO` 131, `TCO` 81, `DPRK4` 67, `CYBER4` 54, `SDGT` 48, `DPRK3` 33, `RUSSIA-EO14024` 19, `IRAN-EO13902` 14, `SDNTK` 12, `NPWMD` 12, `IFSR` 12, `DPRK2` 9, `CYBER3` 6; UK Global Human Rights 44, Counter-Terrorism 8, Russia 7; Israel `FO …` / `ASO …` orders; Japan one long programme name (its 26 wallets include Lazarus Group's).
- `sanction_holders.topics`: `["sanction"]` 123 holders, FBI Lazarus `["crime.fin","crime.cyber"]`. Topics are too coarse to give categories; programmes and the FBI holder id are not.
- 0 of the 818 curated `known.json` addresses have a current sanctions row while curated as another type, so the fail-closed change alters no current output on this machine.

## Goals / Non-Goals

**Goals:** name *why* an address is risky with a fixed vocabulary and the row that says so; keep the type and trace behaviour; make sanctions, DPRK and terrorism impossible to hide behind a curated label, a local hide, a dust amount or the branching limit; say when no sanctions list was screened.

**Non-Goals:** new label types; multi-hop exposure percentages; user-defined weights; name screening; any new data source.

## Decisions

### 1. Categories, not new types

`type` answers "what is this address in a trace" (stop at an exchange, hint at a DEX or bridge) and is read in ≈40 places (trace stop rules, drain, render colours, web COLORS, export NOTABLE, report colours). The roadmap's "new label types" would have to change all of them and decide trace behaviour for a "darknet" or "dprk" address. A separate list of risk categories answers "what wrongdoing does a source name" and touches only the risk output. Alternative considered: new types `ransomware`, `hack`, `darknet`, `terrorism`, `dprk`, `high-risk-exchange` — rejected for the churn and because one address can be both (an OFAC DPRK wallet that a hack list also has).

### 2. Vocabulary and weights

| Category | Weight | Meaning |
|---|---|---|
| `sanctions` | 100 | on a current official sanctions list |
| `dprk` | 100 | attributed to North Korean state actors |
| `terrorism` | 100 | listed for terrorism financing |
| `mixer` | 90 | a mixing service (as today) |
| `ransomware` | 85 | ransom payments reported to a ransomware family |
| `hack` | 85 | proceeds or wallets of a hack or exploit |
| `darknet` | 85 | a darknet market |
| `scam` | 85 | any other fraud (phishing, scam, Ponzi…) |
| `high-risk-exchange` | 70 | an exchange or OTC desk named in a sanctions or money-laundering action |

Score = max(`RISK[type]`, max(category weights)). A maximum, not a sum: two sources saying the same thing are not twice the risk, and every existing score stays the same or rises (a `scam` with `dprk` rises from 85 to 100; an `unknown` darknet row from 0 to 85).

### 3. Mapping tables (in `risk.py`)

- **Official sanctions rows** (tier 0, type `sanctioned`, any dataset): always `sanctions`. Programme → extra category: `DPRK*` → `dprk`; `SDGT`, `FTO`, text "Counter-Terrorism" → `terrorism`; dataset `os-il_mod_crypto` → `terrorism` (all NBCTF orders are terror-financing seizures). `CYBER*`, `ILLICIT-DRUGS*`, `TCO`, `SDNTK`, `RUSSIA*`, `IRAN*`, `NPWMD`, `IFSR` give only `sanctions` (the programme is shown as the basis).
- **FBI list** (`os-us_fbi_lazarus_crypto`): `dprk` and `hack`. Its holder ids are collected at lookup (one SQL query, cached per process); any other `os-*` row with the same holder (`imported.actor`) also gets `dprk` — this is how Japan's Lazarus wallets are recognised without matching names.
- **Shown label** (curated or imported, not disputed, not heuristic) by dataset and category, first match wins:
  - dataset `ransomwhere` or category starting `ransomware` → `ransomware`;
  - category `hack`, `heist`, `exploit`, `service_hack` or ending `-exploit` → `hack` (eth-labels `phish-hack` mixes phishing and hacks and stays `scam`; the selftest pins it);
  - category `darknet`, `darknet_market`, GraphSense abuse `dark_web` → `darknet`. GraphSense entity concept `market` gives nothing: the INTERPOL DW-VA taxonomy (checked 2026-11-21) defines it as any marketplace for "legitimate or illegitimate goods and services" (found in task 1.1);
  - category `terrorism`, `terrorist_financing`, `extremism` (GraphSense abuses `terrorism`, `extremism`; wallet-attribution categories) → `terrorism`;
  - type `scam` otherwise → `scam`; type `mixer` → `mixer`.
- **Curated entities**: an `entities.json` record with `"risk": "high-risk-exchange"` and a non-empty `risk_source` gives that category to an address whose shown label's entity resolves to the record (directly or through `same_as`). Records added: Garantex, Grinex, Cryptex, SUEX, Chatex, Bitzlato, Huione, each with its official source (OFAC press release, FinCEN 9714 or 311 order) and `same_as` to GraphSense actor ids that exist. Checked against the ActorPack in task 1.4: only `garantex`, `chatex` and `bitzlato` exist; `cryptexfinance` is an unrelated DeFi index and is not linked. The existing `cr:mexc` record gets the flag too: FinCEN's section 9714 order against MEXC Global was announced 2026-11-06 (Treasury sb0685); the owner chose to flag it, so every MEXC proof-of-reserves wallet scores 70 instead of 20 (found and decided during 1.4).

Rows that are not the shown label and not official sanctions rows give no category. `labels why` says so per row ("not the shown label — no risk"), so the investigator still sees them.

### 4. Sanctions fail closed

`risk.categories()` reads all imported rows of the address (`bulk.imported_rows`, which already returns hidden rows with `hidden` set) and does not start from `lookup()`. So:

- a curated entry of another type does not hide a current sanctions row: the type stays curated, `sanctions` is added, and the label object gets `sanctioned_by` (today computed only for type `sanctioned`; `with_sanctions` changes to "any current official row");
- a disputed curated entry gives no category of its own, but a sanctions row still does;
- a hidden official sanctions row still gives `sanctions` / `dprk` / `terrorism`, marked `hidden: true`, and the text says "(hidden on this machine)". Hiding remains for wrong *names*; screening must not be switched off by it (open question).

### 5. Screening status

`risk.screening()` reads `datasets` once per process: sanctions datasets are `ofac-0xb10c` and `os-*` except `os-us_fbi_lazarus_crypto`. `screened` = at least one is stored; `stale` = the newest `imported_at` is older than 30 days (0xB10C updates daily, OpenSanctions sources daily to weekly). Returned with every risk answer; text forms: "sanctions lists from 2026-11-20", "sanctions lists from 2026-09-01 — stale, run update-labels", "sanctions lists not loaded — not screened". The 30 days is a constant, not an option.

### 6. Exposure over every counterparty

`assess` already reads up to 1,000 transfers. It builds one map counterparty → (in value, out value, tx count) over all of them (same rules as `chains.flows`: no coinjoin or other `kind` rows; any value > 0, no dust floor), then:

- for every counterparty: categories via `risk.categories()`; any `sanctions` / `dprk` / `terrorism` counterparty is reported, in either direction, whatever its value or rank;
- for the top `branching` by value per direction (as today): `mixer`, `hack`, `ransomware`, `darknet`, `scam`, `high-risk-exchange`, plus the existing exchange and bridge signals.

Signals and weights (still summed and capped at 100, as `assess` does today; these replace "sanctions exposure" 50 and "mixer exposure" 40):

| Signal | Direction | Weight |
|---|---|---|
| sent to / received from sanctioned | out / in | 50 / 50 |
| sent to / received from DPRK-attributed | out / in | 50 / 50 |
| sent to / received from terrorism-listed | out / in | 50 / 50 |
| sent into mixer | out | 40 |
| received from hack / ransomware proceeds | in | 40 |
| sent to scam / hack / darknet | out | 25 |
| sent to high-risk exchange | out | 30 |

Largest structure: the counterparty map, ≤1,000 entries. Lookups are SQLite reads (≤1,000 per assessment, each a primary-key query). Nothing is cached beyond the existing per-process label cache; `--offline` and `--fresh` behave as for the transfers read.

### 7. Output shape

Label object (every place that already carries `sanctioned_by`): `risk_categories: [{category, weight, dataset, basis, hidden}]` ordered by weight then vocabulary order, `basis` being the list and programme ("OFAC SDN · DPRK3"), the dataset category ("ransomware: Locky") or the entity record ("cr:garantex — OFAC 2022-04-05"); and `screening`. Integers keep their names (`risk`, `risk_score`). Text lines: "risk 100/100 — sanctions (OFAC SDN · DPRK3), dprk". All `basis` text is upstream data and is escaped like other label text.

## Risks / Trade-offs

- **Scores go up** for FBI Lazarus wallets (85 → 100), terrorism rows (0 → 100), darknet rows (0 → 85), and assessments with small sanctioned counterparties. Intended; ЛОКАЛЬНІ-ЗМІНИ lists it.
- **Israel NBCTF orders as `terrorism`** rest on the order type, not on each wallet's role; some addresses may be exchange accounts of third parties. Mitigation: the basis names the order number; curated entries still set the type.
- **Fail-closed through hidden rows** may surprise a user who hid an OFAC row as wrong. Mitigation: the category is marked hidden and the user is told why it still counts; open question.
- **High-risk-exchange list is curated**, so it ages. Mitigation: each record carries its source and date; `labels audit` lists curated records with a risk flag.
- **More lookups in `assess`** (up to 1,000 SQLite reads): fast enough (selftest timing check, design target < 0.5 s on the owner's database).

## Open Questions

- Should a hidden official sanctions row keep counting (default here: yes, marked hidden), or should hiding switch it off as for other labels?
- Should Israel's NBCTF orders map to `terrorism` (default) or only to `sanctions`?
- Weight of `high-risk-exchange`: 70 (default) or the same as `scam` (85)?
