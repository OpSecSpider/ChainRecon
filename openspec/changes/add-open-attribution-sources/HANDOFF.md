# Handoff — add-open-attribution-sources

State on 2026-11-16 (after task 2.1), for continuing in a new session.

## Where things are

- Git repo: `chainrecon/` (the parent `ChainRecon/` folder and `SDD&&Skills/` are not in it). No remote.
- `main` = initial import (`bef7d69`). Work happens on branch **`feat/open-attribution-sources`**; commit there, one commit per step.
- Git author is set locally in this repo only.
- The change: `openspec/changes/add-open-attribution-sources/`
  - `proposal.md` — why, the 32 candidate sources, target architecture, affected commands.
  - `design.md` — four source surveys (licences, formats, freshness, verdicts), provenance model, confidence → strength/kind mapping, **decisions 1–14**.
  - `tasks.md` — the work list. Phase 0 (0.1–0.4) done; 1.1 done (commit `7bf739c`); 1.2 done (commit `2b73dfe`); 2.1 done (commit "labels: OFAC every ticker (task 2.1)"). Progress 7/41.
  - `specs/address-labels/spec.md` — delta: "Imported labels keep provenance", "Attributions and heuristics stay apart".
- `openspec validate add-open-attribution-sources --strict` passes. Phase 0 done; tasks 1.1, 1.2, 2.1 done.

## Next step

Task 1.1 (storage) is done: imported labels live in `bulk_labels.sqlite`, tables `imported` (key `(key, dataset)`, provenance per row) and `datasets`; `labels.migrate()` moves `imported_labels.json` once and renames it to `.migrated`. API in `src/chainrecon/labels/bulk.py`: `replace_dataset`, `imported_rows`, `lookup_imported`, `datasets`, `imported_count`. Each entry in `labels.SOURCES` carries its dataset, licence, upstream, confidence, strength and kind. Task 1.2 (lookup priority, decision 2) is done: `labels.attribution()` picks the exact-match label `known.json` → official lists (`source_kind` official-list) → self-published (imported, then OKX) → other attribution by strength, ties by dataset name; `labels.lookup()` falls back to partial matches, then explorer tags. Tiers are `bulk.TIERS` / `bulk.tier()`; heuristic rows are never chosen. `audit.evidence` (`labels why`) and `labels.enrich` use `attribution()`, so they agree with what is shown. selftest section 38 covers every tier and strength.

Task 2.1 (OFAC every ticker) is done: `labels.OFAC_TICKERS` maps each 0xB10C ticker to the traced chains it may use (empty = counted and skipped); `labels._fetch_ofac` reads all tickers into the one dataset `ofac-0xb10c` — a traced ticker that fails keeps the previous copy of everything; a misfiled address is tried against every traced chain (`OFAC_ANY_CHAIN`). `labels.update()` now returns `(name, count, error, note)`; `update-labels` prints the note (skipped counts). selftest section 39.

Next: **task 2.2** — GraphSense TagPacks (optional `[labels]` extra, `yaml.safe_load`), then 2.3 → 2.4 → 2.7 → 2.8 → 2.5. For 2.5, `update()` already returns a note per list; add the licence there.

## How to start a new session

- Open the Claude session in **`chainrecon/`** (not the parent `ChainRecon/`): the `/opsx:*` commands and `openspec-*` skills live in `chainrecon/.claude/`, and `openspec` finds its root from there.
- First message: `Прочитай openspec/changes/add-open-attribution-sources/HANDOFF.md і продовжуй з задачі 2.2 через /opsx:apply`.

## Environment

- There is no `python` on PATH, only `python3` (3.12), and the package is not installed system-wide. For `selftest.py`, make a throwaway venv outside the repo: `python3 -m venv <tmp>/venv && <tmp>/venv/bin/pip install -e ".[web,pdf]"`, then `<tmp>/venv/bin/python selftest.py`. The `pdf` extra is needed for section 36.
- After task 2.1: **279 passed, 0 failed**.

Use `/opsx:apply` (skill `openspec-apply-change`) to work through tasks.md.

Still open (task 0.5, can run in parallel): Etherscan terms for scraped labels; Elliptic++ / Elliptic2 data terms; XBlock terms; OpenSanctions crypto-address count; Midgard reachability.

## Rules to keep (from openspec/config.yaml and the decisions)

- Verify with `python selftest.py` (offline, no API keys, stub fetchers, fixtures — no live downloads) and `openspec validate --strict`.
- Record user-visible changes in `ЛОКАЛЬНІ-ЗМІНИ.md` (Ukrainian); leave `CHANGELOG.md` as crypttrace history. Specs are in English.
- No dataset is shipped; `update-labels` downloads them. PyYAML only as optional extra `[labels]`, only `yaml.safe_load`.
- `sanctioned` only from the current official list (decision 12); heuristics never become labels (decision 13); a stablecoin freeze is a fact, not a risk label (decision 10).
- Imported label text is untrusted: escape in HTML, neutralise in CSV.
