# Tasks

## 1. Catalogue

- [x] 1.1 Research (network): pick the seed incidents (design decision 6), read each primary source, write the records; collect attacker addresses from law-enforcement notices and post-mortems. Verify: HANDOFF.md lists each incident with the pages read and the date; no fact without a URL.
- [x] 1.2 `hacks.py`: load and validate `labels/hacks.json` (decision 2), caps; `find()`; `known.json` `incident` field and new cited entries. Verify: selftest — shipped file loads; a record with a missing source kind, an unknown entity, a bad date or a duplicate id stops the load naming id and field; 1,001 records refused; a `known.json` entry with an unknown incident fails; an address in a record's `addresses` block that fails its checksum stops the load.

## 2. Addresses

- [x] 2.1 `hacks.addresses(id)` and `hacks.for_address(addr)`: cited and name-linked (decision 3). Verify: selftest on a fixture labels database — prefix match of a two-word alias links; a one-word alias is refused at load (179); a row on another chain or with a non-hack category is not linked; a row matching two incidents is linked to none and counted; FBI rows are not linked by actor.
- [ ] 2.2 CLI `hacks list` and `hacks show` with `--json` and the 1,000-row cap. Verify: selftest — text and JSON; filters; name lookup in any case; 1,001 linked rows show 1,000 and "and 1 more"; no network request (stubs raise).

## 3. Where incidents appear

- [ ] 3.1 `labels why` incident line via `audit.evidence` (decision 4, wording decision 5). Verify: selftest — cited, linked by name and none.
- [ ] 3.2 Cases: "Incidents touched" in `case show` and `case export` (HTML, PDF, JSON). Verify: selftest — a case with a cited and a linked address lists both incidents; 51 incidents list 50; HTML escapes names and refuses a `javascript:` URL.
- [ ] 3.3 Reference cases: `incident` in the three `case.json` files; `tools/reference_cases.py` prints it and fails on an unknown id. Verify: the offline reference-case run passes and shows the incident lines.

## 4. Checks and docs

- [ ] 4.1 Live check (owner's machine, no network): `hacks list`, `hacks show ronin-2022` and `bybit-2025` against the owner's labels database; `labels why` on one cited and one name-linked address. Verify: counts and output in HANDOFF.md; ambiguous rows looked at by hand.
- [ ] 4.2 Docs: `openspec/docs/architecture.md` (`hacks.py`, `hacks.json`, caps under Resource limits 4.15, why no hacks list is downloaded), `README.md` (incidents: what a record claims, cited vs linked by name, how to propose or correct one), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs say an incident never labels an address or changes risk.
- [ ] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-hacks-catalogue --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/hacks-catalogue` into `main` when the owner asks.
- Later: watch lists from an incident's addresses; incidents in the web UI.
- Separate change (owner left it to Claude, 2026-11-27): whether addresses a law-enforcement notice lists for an incident should become labels with risk (like the FBI Lazarus list already gives `dprk` and `hack`). Kept out of 4.15, where incidents stay context only.
