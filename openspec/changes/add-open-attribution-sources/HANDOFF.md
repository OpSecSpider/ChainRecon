# Handoff — add-open-attribution-sources

State on 2026-11-19 (after tasks 3.1, 0.5, 2.9, 2.6, 3.2, 3.3 and 3.4), for continuing in a new session.

## Where things are

- Git repo: `chainrecon/` (the parent `ChainRecon/` folder and `SDD&&Skills/` are not in it). No remote.
- `main` = initial import (`bef7d69`). Work happens on branch **`feat/open-attribution-sources`**; commit there, one commit per step.
- Git author is set locally in this repo only.
- The change: `openspec/changes/add-open-attribution-sources/`
  - `proposal.md` — why, the 32 candidate sources, target architecture, affected commands.
  - `design.md` — four source surveys (licences, formats, freshness, verdicts), provenance model, confidence → strength/kind mapping, **decisions 1–14**.
  - `tasks.md` — the work list. Phase 0 (0.1–0.5) done (0.5: commit `2d8b5d2`); 1.1 done (commit `7bf739c`); 1.2 done (commit `2b73dfe`); 2.1 done (commit `79c5a2c`); 2.2 done (commit `c0895f6`); 2.3 done (commit `e1a9933`); 2.4 done (commit `e028c3f`); 2.7 done (commit `a36e999`); 2.8 done (commit `baaf289`); 2.5 done (commit `bc66e1d`); 3.1 done (commit `7fe8cbe`); 2.9 done (commit `5ae4b4f`); 2.6 done (commit `2a3dc7a`); 3.2 done (commit `a073e2a`); 3.3 done (commit `91ee431`); 3.4 done (commit see git log). Progress 20/42.
  - `specs/address-labels/spec.md` — delta: "Imported labels keep provenance", "Attributions and heuristics stay apart", "Imported label text is shown as text".
- `openspec validate add-open-attribution-sources --strict` passes. Phase 0 done; tasks 1.1, 1.2, 2.1–2.9, 3.1–3.4 done (phase 2 complete).

## Next step

Task 1.1 (storage) is done: imported labels live in `bulk_labels.sqlite`, tables `imported` (key `(key, dataset)`, provenance per row) and `datasets`; `labels.migrate()` moves `imported_labels.json` once and renames it to `.migrated`. API in `src/chainrecon/labels/bulk.py`: `replace_dataset`, `imported_rows`, `lookup_imported`, `datasets`, `imported_count`. Each entry in `labels.SOURCES` carries its dataset, licence, upstream, confidence, strength and kind. Task 1.2 (lookup priority, decision 2) is done: `labels.attribution()` picks the exact-match label `known.json` → official lists (`source_kind` official-list) → self-published (imported, then OKX) → other attribution by strength, ties by dataset name; `labels.lookup()` falls back to partial matches, then explorer tags. Tiers are `bulk.TIERS` / `bulk.tier()`; heuristic rows are never chosen. `audit.evidence` (`labels why`) and `labels.enrich` use `attribution()`, so they agree with what is shown. selftest section 38 covers every tier and strength.

Task 2.1 (OFAC every ticker) is done: `labels.OFAC_TICKERS` maps each 0xB10C ticker to the traced chains it may use (empty = counted and skipped); `labels._fetch_ofac` reads all tickers into the one dataset `ofac-0xb10c` — a traced ticker that fails keeps the previous copy of everything; a misfiled address is tried against every traced chain (`OFAC_ANY_CHAIN`). `labels.update()` now returns `(name, count, error, note)`; `update-labels` prints the note (skipped counts). selftest section 39.

Task 2.2 (GraphSense TagPacks) is done: third entry in `labels.SOURCES` (format `tagpacks`, dataset `graphsense-tagpacks`); `labels._fetch_tagpacks` downloads the repo zip (codeload.github.com), `_tagpack_rows` merges header + tag fields and maps confidence via `CONFIDENCE_STRENGTH`, type via `TAGPACK_TYPES`, chain via `TAGPACK_CURRENCIES`; coinjoin → heuristic; `black_list` skipped. PyYAML is the optional extra `[labels]` (`labels._yaml()` returns None without it). `bulk.lookup_imported` adds the SDN entity name from a `sanction` row to the OFAC label. Details and live numbers: design.md decision 6. selftest section 40.

Task 2.3 (eth-labels) is done: fourth entry in `labels.SOURCES` (format `eth-labels-csv`, dataset `eth-labels`, `source_kind` `explorer-tag`, strength 1). URL uses branch `v1` (the repo's default; `master` is 404). `labels._ethlabels_rows` maps chainId via `ETHLABELS_CHAINS`, type via `ETHLABELS_TYPES` (+ `*-exploit` → scam), one row per address (riskiest chain wins). `update()` now dispatches through `labels.FETCHERS`. Details and live numbers: design.md §1 "Etherscan-derived data". selftest section 41; sections 31/39/40 stub the eth-labels URL (`EL_URL`) as unreachable.

Task 2.4 (wallet-attribution) is done: fifth entry in `labels.SOURCES` (format `wallet-attribution-csv`, dataset `wallet-attribution`, `data/_all.csv.gz`). `labels._wa_rows` skips a row when any `+`-joined source maps through `WA_DIRECT` to a dataset in `SOURCES` (so Ransomwhere rows vanish automatically once 2.7 adds dataset `ransomwhere`), skips `frozen`, maps network via `WA_NETWORKS`, category via `WA_TYPES`, `high`/`medium` → strength 2/1; upstream `<source> (<source_url>)`. Details and live numbers: design.md decision 4. selftest section 42; sections 31/39/40/41 stub `WA_URL` as unreachable.

Task 2.7 (Ransomwhere) is done: sixth entry in `labels.SOURCES` (format `ransomwhere-json`, dataset `ransomwhere`, `source_kind` community, strength 1, CC BY 4.0), URL `zenodo.org/api/records/13999026/files/ransomwhere.json/content` (v1.1.0, still the latest on 2026-11-17). `labels._ransomwhere_rows` keeps the family as `ransomware: <family>` (Unlabeled not guessed; a named family wins over Unlabeled for the same address), `lastmod` from `updatedAt`, no transactions stored; accepts the `{"result": …}` export shape. wallet-attribution's `ransomwhere` rows are now skipped through `WA_DIRECT`. Details and live numbers: design.md decision 11. selftest section 43; sections 31/39/40/41/42 stub `RW_URL` as unreachable.

Task 2.8 (sanctions only from the current list) is done: importers store another dataset's sanctions tag as the row's claim (`imported.sanction`, JSON; `_upgrade()` adds the column to older databases); a sanctions tag never beats a typed tag (`labels._tag_rank`, wallet-attribution rank), so Tornado pools stay `mixer`. `bulk.sanction_claims(rows)` / `bulk.sanctions_notes(address)` give "listed by OFAC per <dataset>, <date> (as <name>); not on the current list (downloaded <date>)"; `audit.evidence()["sanctions"]`, printed by `labels why`. Details: design.md decision 12. selftest section 44. Note: YAML reads an unquoted `0x…` as an int, so TagPack fixtures quote EVM addresses.

Task 2.5 (update-labels report) is done: on success `update()` returns the note `licence: <licence>; <what was skipped>`; on a failed, empty or unreadable download or a database error it stores nothing and the error ends with `labels._kept(src)`: "kept the previous copy (N addresses, imported <date>)" or "no previous copy to keep". Fetchers return the bare error (no "kept…" suffix). ScamSniffer (plain `json-list`) counts invalid entries as skipped. selftest section 45.

Task 3.1 (`labels why` lists every source) is done: `audit.evidence()` returns `sources` — the `known.json` entry, every imported row (heuristic ones marked, never `shown`) and the OKX-style downloaded set (`bulk.lookup()` now also returns `dataset` = set name and `url`) — each with dataset, upstream, licence, imported/lastmod dates, confidence, strength, kind, source_kind, actor and `shown`. `labels why` prints them all, shown first; missing upstream → `audit.NO_UPSTREAM` ("no upstream source cited"); strength 1 → "weak"; imported text escaped for rich. Printed also when the address has no label (heuristic rows only). selftest section 46.

Task 0.5 (open questions) is done, see design.md §1 (rows 8, 9, "Etherscan terms") and decision 8: Elliptic++ actor ids are real BTC addresses, tx ids anonymised, no licence (benchmark reads the user's copy, writes aggregates only); Elliptic2 is CC BY-NC-ND 4.0 and holds clusters, not addresses; Etherscan's terms (2026-08-13) forbid reproducing its name tags and scraping. Decision 15: the owner chose **opt-in**.

Task 2.9 (Etherscan-derived labels opt-in, decision 15) is done: `labels.update(etherscan_derived=False)` skips eth-labels (count `None`, stored copy removed via `bulk.drop_dataset`), GraphSense `etherscan*` packs and label-cloud tags (`_etherscan_tag`), wallet-attribution `etherscan-labels` rows (`WA_ETHERSCAN`); `update-labels --etherscan-derived` quotes `ETHERSCAN_TERMS` and imports them. Sections 41, 42, 44 call `update(etherscan_derived=True)` / pass the flag. selftest section 47.

Task 2.6 (Elliptic++ benchmark) is done: `tools/elliptic_benchmark.py FOLDER [--max-inputs N] [--no-labels] [--json OUT]` reads the user's copy of the Actors Dataset and prints aggregates only (labels type × class; common-input clusters via union-find; one-hop exposure; each heuristic seeded by Elliptic illicit leave-one-out and by ChainRecon risky labels). Not yet run on the real dataset (the user downloads it). Details: design.md decision 8. selftest section 48 (loads the script with importlib, fixture CSVs, temp labels DB).

Task 3.2 (heuristics stay apart, decision 13) is done: `src/chainrecon/heuristics.py` holds `METHODS` (`offramp-forwarding`, `bridge-timing`, `first-funder`, `gas-funding`, `common-input`), `mark()`, `is_heuristic()`, `tag()`, `describe()`. `offramp.detect`, `funder.funding_chain` hops, `gascluster.cluster`, `bridges.find_arrivals` results carry `kind`/`method`; trace label findings carry `kind = "attribution"`; the off-ramp trace finding's label is "likely X deposit (heuristic: offramp-forwarding)" with `company`. Report headline / HTML "Act now" / investigate guidance say "probably" when only an off-ramp reaches an exchange. Nothing is written to the label DB. selftest section 49.

Task 3.3 (provenance in case files and evidence packs) is done: `audit.provenance(address)` = `evidence()` + the label `labels.lookup()` shows even for a partial match / explorer tag (`match`), `shown_source`, `weak` (`audit.is_weak`: strength 1, not heuristic), one-line `note` (`audit.describe`). `report.collect` fills `label_evidence` for graph nodes, subject, attribution findings, labelled counterparties and addresses with sanctions notes; `summary.label_source` / `label_weak`. MD/HTML: "Where each label comes from", "Sanctions claims not on the current list", "weak source" markers (MD cells via `report._md`, which escapes `|`). Evidence packs: `doc["label_evidence"]` (receiving address + exchange hot wallets), section "Where the labels come from" / "Откуда взяты метки" in HTML/MD/PDF; old packs without the key still render. `audit._known()` caches known.json per mtime. selftest section 50.

Task 3.4 (untrusted label text, decision 9) is done: `src/chainrecon/untrusted.py` — `html`, `md` (backslash-escapes markup chars, one line), `md_code`, `fence`, `csv` (apostrophe also after leading spaces; `export.csv_safe` is an alias), `xml`/`xml_text` (XML-forbidden chars removed), `rich`, `plain` (C0/C1 control codes removed). `bulk.replace_dataset` strips control codes on import. Used by `report.py` (`_e`, `_md`, `_code`, fenced tree), `investigate.guidance_markdown`, `evidence.render_markdown`/`render_html`, `export.py`, `render.py`, `cli.py` (`_t`), web UI `downloadCsv` (every cell quoted). PDF is plain text (fpdf2, no markdown). Markdown text keeps `\|` etc. — selftest section 50 now expects `Fixture \\| Phish 50` in the evidence pack MD too. selftest section 51.

Next: **task 3.5** (usage policy and wrong-label procedure, decision 14): README section, issue template, `disputed` flag in `known.json` honoured by lookup and reports, local hide list for imported labels; selftest: a disputed label is shown as disputed and does not set risk. Every new source with a live URL needs a stub in sections 31/39/40/41/42/43/44/45/47.

## How to start a new session

- Open the Claude session in **`chainrecon/`** (not the parent `ChainRecon/`): the `/opsx:*` commands and `openspec-*` skills live in `chainrecon/.claude/`, and `openspec` finds its root from there.
- First message: `Прочитай openspec/changes/add-open-attribution-sources/HANDOFF.md і продовжуй з задачі 3.5 через /opsx:apply`.

## Environment

- There is no `python` on PATH, only `python3` (3.12), and the package is not installed system-wide. For `selftest.py`, make a throwaway venv outside the repo: `python3 -m venv <tmp>/venv && <tmp>/venv/bin/pip install -e ".[web,pdf]"`, then `<tmp>/venv/bin/python selftest.py`. The `pdf` extra is needed for section 36, `labels` (PyYAML) for section 40.
- After task 3.4: **404 passed, 0 failed** (venv needs `.[web,pdf,labels]`).

Use `/opsx:apply` (skill `openspec-apply-change`) to work through tasks.md.

Still open (outside task 0.5, for later phases): XBlock terms; OpenSanctions crypto-address count; Midgard reachability.

## Rules to keep (from openspec/config.yaml and the decisions)

- Verify with `python selftest.py` (offline, no API keys, stub fetchers, fixtures — no live downloads) and `openspec validate --strict`.
- Record user-visible changes in `ЛОКАЛЬНІ-ЗМІНИ.md` (Ukrainian); leave `CHANGELOG.md` as crypttrace history. Specs are in English.
- No dataset is shipped; `update-labels` downloads them. PyYAML only as optional extra `[labels]`, only the safe loader (`safe_load` / `CSafeLoader`).
- `sanctioned` only from the current official list (decision 12); heuristics never become labels (decision 13); a stablecoin freeze is a fact, not a risk label (decision 10).
- Imported label text is untrusted: escape in HTML, neutralise in CSV.
