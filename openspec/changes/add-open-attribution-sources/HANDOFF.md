# Handoff — add-open-attribution-sources

State on 2026-11-16, for continuing in a new session.

## Where things are

- Git repo: `chainrecon/` (the parent `ChainRecon/` folder and `SDD&&Skills/` are not in it). No remote.
- `main` = initial import (`bef7d69`). Work happens on branch **`feat/open-attribution-sources`**; commit there, one commit per step.
- Git author is set locally in this repo only.
- The change: `openspec/changes/add-open-attribution-sources/`
  - `proposal.md` — why, the 32 candidate sources, target architecture, affected commands.
  - `design.md` — four source surveys (licences, formats, freshness, verdicts), provenance model, confidence → strength/kind mapping, **decisions 1–14**.
  - `tasks.md` — the work list. Phase 0 (0.1–0.4) done.
  - `specs/address-labels/spec.md` — delta: "Imported labels keep provenance", "Attributions and heuristics stay apart".
- `openspec validate add-open-attribution-sources --strict` passes. No code has changed yet.

## Next step

Phase 1 starts with **task 1.1 — storage**: move imported labels from `~/.chainrecon/imported_labels.json` into the labels SQLite database (`src/chainrecon/labels/bulk.py`) with an `(address, dataset)` key and the provenance fields of design.md §2; migrate the JSON once. Then 1.2 (lookup priority, design.md decision 2), then the importers 2.1 OFAC all tickers → 2.8.

Use `/opsx:apply` (skill `openspec-apply-change`) to work through tasks.md.

Still open (task 0.5, can run in parallel): Etherscan terms for scraped labels; Elliptic++ / Elliptic2 data terms; XBlock terms; OpenSanctions crypto-address count; Midgard reachability.

## Rules to keep (from openspec/config.yaml and the decisions)

- Verify with `python selftest.py` (offline, no API keys, stub fetchers, fixtures — no live downloads) and `openspec validate --strict`.
- Record user-visible changes in `ЛОКАЛЬНІ-ЗМІНИ.md` (Ukrainian); leave `CHANGELOG.md` as crypttrace history. Specs are in English.
- No dataset is shipped; `update-labels` downloads them. PyYAML only as optional extra `[labels]`, only `yaml.safe_load`.
- `sanctioned` only from the current official list (decision 12); heuristics never become labels (decision 13); a stablecoin freeze is a fact, not a risk label (decision 10).
- Imported label text is untrusted: escape in HTML, neutralise in CSV.
