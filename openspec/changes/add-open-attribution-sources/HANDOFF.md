# Handoff — add-open-attribution-sources

State on 2026-11-16 (after task 1.1), for continuing in a new session.

## Where things are

- Git repo: `chainrecon/` (the parent `ChainRecon/` folder and `SDD&&Skills/` are not in it). No remote.
- `main` = initial import (`bef7d69`). Work happens on branch **`feat/open-attribution-sources`**; commit there, one commit per step.
- Git author is set locally in this repo only.
- The change: `openspec/changes/add-open-attribution-sources/`
  - `proposal.md` — why, the 32 candidate sources, target architecture, affected commands.
  - `design.md` — four source surveys (licences, formats, freshness, verdicts), provenance model, confidence → strength/kind mapping, **decisions 1–14**.
  - `tasks.md` — the work list. Phase 0 (0.1–0.4) done.
  - `specs/address-labels/spec.md` — delta: "Imported labels keep provenance", "Attributions and heuristics stay apart".
- `openspec validate add-open-attribution-sources --strict` passes. Phase 0 done; phase 1 task 1.1 done.

## Next step

Task 1.1 (storage) is done: imported labels live in `bulk_labels.sqlite`, tables `imported` (key `(key, dataset)`, provenance per row) and `datasets`; `labels.migrate()` moves `imported_labels.json` once and renames it to `.migrated`. API in `src/chainrecon/labels/bulk.py`: `replace_dataset`, `imported_rows`, `lookup_imported`, `datasets`, `imported_count`. Each entry in `labels.SOURCES` carries its dataset, licence, upstream, confidence, strength and kind. Lookup today: `known.json` → strongest non-heuristic imported row → partial → OKX → explorer tags.

Next: **task 1.2** — lookup priority per design.md decision 2 (`known.json` → official lists → self-published sets such as OKX → other attribution by strength → explorer tags; heuristic rows never shown); verify with fixture rows of each strength. Then importers 2.1 OFAC all tickers → 2.8.

Running `selftest.py` needs the package installed (`pip install -e ".[web]"`); 258 checks pass after 1.1.

Use `/opsx:apply` (skill `openspec-apply-change`) to work through tasks.md.

Still open (task 0.5, can run in parallel): Etherscan terms for scraped labels; Elliptic++ / Elliptic2 data terms; XBlock terms; OpenSanctions crypto-address count; Midgard reachability.

## Rules to keep (from openspec/config.yaml and the decisions)

- Verify with `python selftest.py` (offline, no API keys, stub fetchers, fixtures — no live downloads) and `openspec validate --strict`.
- Record user-visible changes in `ЛОКАЛЬНІ-ЗМІНИ.md` (Ukrainian); leave `CHANGELOG.md` as crypttrace history. Specs are in English.
- No dataset is shipped; `update-labels` downloads them. PyYAML only as optional extra `[labels]`, only `yaml.safe_load`.
- `sanctioned` only from the current official list (decision 12); heuristics never become labels (decision 13); a stablecoin freeze is a fact, not a risk label (decision 10).
- Imported label text is untrusted: escape in HTML, neutralise in CSV.
