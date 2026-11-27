# Proposal

## Why

An investigator who meets a wallet labelled "Ronin Bridge Exploiter 3" or "hack" gets a word, not a story: which incident, when, how much was taken, who the authorities name, where the post-mortem is. ChainRecon has no record of incidents. Checked against the code and the owner's labels database on 2026-11-27:

- **Hack labels exist, incidents do not.** The labels database holds about 430 addresses typed as hacks: wallet-attribution `hack` 169, GraphSense `service_hack` 228, FBI Lazarus (OpenSanctions) 33. `known.json` has about ten more with sources (Coldcard, AFX Trade, Ronin). Each is a separate label with its own spelling of the incident ("Ronin Bridge Exploiter 3", "Ronin bridge exploiter 4"); nothing ties them to one event, its date or its sources.
- **Reference cases describe incidents by hand.** `tools/fixtures/cases/{bybit-2025,ronin-2022,dmm-2024}/case.json` carry titles and source links that nothing else can read.
- **The risk engine already scores hack labels** (category `hack`, 85). What is missing is context, not a score.

Phase-4 item 4.15 asks for a hacks catalogue for case context, with attacker addresses only from cited post-mortems. Sources were checked on 2026-11-27 and the owner chose a curated catalogue of ChainRecon's own:

- **DefiLlama** (`api.llama.fi/hacks`, 1,378 incidents, 2011–2026) has dates, amounts, chains and techniques, but no post-mortem links (`source` is empty in every row) and no addresses. Its Terms of Use (24 June 2025) grant use "for personal, non-commercial purposes" only, forbid automated access and republishing the data, and the free API documentation does not list `/hacks` (it is a Pro endpoint). Not used.
- **SlowMist Hacked** (hacked.slowmist.io) publishes no API, export or terms. Not used.

## What Changes

- **Catalogue.** A new curated file `src/chainrecon/labels/hacks.json` ships with ChainRecon: one record per incident with an id (`bybit-2025`), name, date, victim (and its entity id when there is one), chains, loss as stated by a named source, how it happened in a sentence of our own, attribution with who made it, and the sources (victim statement, law enforcement, court, research), each with a URL. Text is written for ChainRecon (MIT); no third-party catalogue is copied. The first release covers 13 incidents with a law-enforcement or vendor source, including the three reference cases, and 967 addresses listed by FBI notices.
- **Addresses.** An address belongs to an incident in two ways, kept apart in every output:
  - *cited*: an address list in the record copied from a law-enforcement, court, victim or vendor document (e.g. the 51 addresses of FBI PSA I-022625-PSA for Bybit), checksum-verified; or a `known.json` entry with `"incident": "<id>"` and its own source;
  - *linked by name*: an imported label typed as a hack whose name matches one of the incident's `names` (e.g. "ronin bridge exploiter" for `ronin-2022`). Read at run time from the labels database, never copied into the repository, and marked "linked by name".
- **CLI.** `chainrecon hacks list [--chain C] [--since DATE] [--json]` and `chainrecon hacks show ID [--json]` (the record, its sources, and its addresses by chain with how each is linked). Offline.
- **Where incidents appear.** `labels why ADDRESS` adds an `incident` line. `case show` and `case export` (HTML/PDF/JSON) list "Incidents touched": incidents whose addresses are among the case's addresses. The reference cases name their incident id and the checker prints it.

An incident is context with sources. It never adds a label, changes a label's type, or changes a risk score: the labels the risk engine already reads are unchanged.

Not in scope: downloading any hacks list (DefiLlama, SlowMist, rekt.news); incidents found automatically from on-chain data; tracing an incident's funds (that is `trace`/`case`); a web UI page for incidents; watch lists built from an incident (can follow).

Affected: CLI `hacks list`, `hacks show` (new), `labels why`, `case show`, `case export`; JSON from `hacks ... --json` and the case JSON; `tools/reference_cases.py` output for cases that name an incident.

**Network, keys, dependencies, files:** none new. Nothing is fetched. The repository gains `labels/hacks.json` (about 67 KB); eight `known.json` entries gain an `incident` field. `~/.chainrecon` is unchanged.

**Caps** (Resource limits): the catalogue is refused at load above 1,000 records or 2 MB. `hacks show` lists at most 1,000 addresses per incident and says how many more. Name links are made only for labels typed as hacks, and an incident alias must be at least two words; a case lists at most 50 incidents.

## Capabilities

### New Capabilities
- `hack-incidents`: the curated incident catalogue with sources, cited and name-linked incident addresses kept apart, the `hacks` commands, incidents in `labels why` and cases, and incidents kept apart from labels and risk.

### Modified Capabilities
None. Labels, their priority and risk scores are unchanged; `known.json` entries only gain an optional field.

## Impact

- Code:
  - `src/chainrecon/labels/hacks.json` (new) and `src/chainrecon/hacks.py` (new): load and validate the catalogue, `find(id)`, `addresses(id)`, `for_address(addr)`.
  - `labels/known.json`: `incident` on attacker entries; new cited entries.
  - `labels/audit.py` (evidence gains `incident`), `cli.py` (`hacks` group, `labels why` line), `case.py` / `casefile.py`, `tools/reference_cases.py`, reference `case.json` files, `selftest.py`.
- Docs: `openspec/docs/architecture.md` (module, caps under Resource limits 4.15, why no hacks list is downloaded), `README.md` (incidents: what an entry claims, cited vs linked by name, how to report a wrong one), `ЛОКАЛЬНІ-ЗМІНИ.md`.
