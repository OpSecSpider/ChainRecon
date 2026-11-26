# Tasks

## 1. Catalogue and seeds

- [x] 1.1 Research (by hand, with sources): the primary documents for each mixer: OFAC designations of Blender.io (2022) and Sinbad (2023), DOJ/Europol ChipMixer takedown (2023), DOJ Bitcoin Fog case and court filings. Record the end dates, how each service ended, and every Bitcoin address printed in a primary document. Verify: each date and address has a URL (and page or exhibit). The list of documents checked goes into the record's `mixer.checked`. No address comes from a secondary source.
- [x] 1.2 `entities.json`: add `cr:blender`, `cr:sinbad`, `cr:chipmixer`, `cr:bitcoin-fog` (decision 1). `known.json`: add document seeds from 1.1 only (decision 2). Check that `same_as` with an `os:` id resolves through `labels.curated_for()` and fix it if not. Verify: selftest — a Blender.io OFAC row gets entity `cr:blender`, document seeds pass address validation, and `labels audit` shows no unsourced mixer record.
- [x] 1.3 `risk.ENTITY_RISKS` gains `mixer` (decision 3). Verify: selftest — an OFAC Blender.io address has `sanctions` and `mixer`, score 100, type `sanctioned`. A record without `risk_source` gives nothing and is listed by `labels audit`.
- [x] 1.4 `src/chainrecon/mixers.py`: `catalogue()`, `find(name)`, `seeds(entity_id)` (official-list rows by holder, `known.json` document rows, "no list seeds" hint). Verify: selftest with stub `imported` rows — 45 and 2 seeds by holder, 0xB10C-only rows give no seed, no import gives the hint, unknown name gives an error with the catalogue names.

## 2. Seeded clusters

- [ ] 2.1 `store.py`: `clusters.seed_entity` and `seeds` columns via `ALTER TABLE` on open (old stores keep working), lookup of a seeded cluster by entity, member lookup returning `seed_entity`. Verify: selftest — open a 4.6-era store and add the columns; reload a seeded cluster.
- [ ] 2.2 `cluster.grow()` seeded mode (decision 4) covering: all seeds at distance 0 read first; own seeds and members expanded; other services not expanded; probable-service stop off; caps 25 / 2,000 (max 500 / 10,000); stop text with seeds and members left; new seed added and gone seed marked (decision 5). Verify: selftest with stubbed `raw_txs` — two seeds and a co-signer; an exchange is not expanded; 45 seeds stop at 25 reads with the stated text; the second run reads the 20 remaining seeds first; a cut member; `--offline` makes no request; a cap above the maximum is refused before reads.
- [ ] 2.3 Ordinary growth stops at mixer seeds and seeded clusters, and nothing is merged into them. A seeded run absorbs an ordinary cluster. Two mixers are not merged (decision 6). Verify: selftest — each of the three cases, with the output text, and the existing 4.6 merge checks unchanged.

## 3. Leads and output

- [ ] 3.1 `heuristics.METHODS["mixer-cluster"]`, `mixers.lead()`, the lead in `label` / `profile` text and JSON (`heuristics`), the trace finding and `graphfacts` `seeded_from` (decision 7). Verify: selftest — an unlabelled member keeps type `unknown` with no category and gets the lead. A trace through it has the finding and the same followed edges as without the cluster. Graph facts for 100 addresses come with no fetcher called (stubs raise). A seed shows its own label and no lead.
- [ ] 3.2 CLI `mixers list|show|grow` with `--json` and `--show`; `cluster` and `store clusters` name the mixer of a seeded cluster; `render` output (decision 8). Verify: selftest — text and JSON of `list`/`show`, an unknown name, "no published addresses found" for a mixer without seeds, and the EVM `cluster` output unchanged.
- [ ] 3.3 Web: `/api/cluster` and `/api/graph-facts` carry `seeded_from`. The side panel cluster line and graph tooltips say "<mixer> mixer cluster (heuristic)". No web route grows a seeded cluster. Verify: selftest — route JSON. The page's tooltip template runs under node with the curated name. By hand: offline on a stored seeded cluster.

## 4. Checks and docs

- [ ] 4.1 Live check (network, owner's machine): run `mixers grow blender` twice and `mixers grow sinbad` once, and record reads, requests, time, size, confidence, members cut and stop reasons. Run `--offline mixers show blender`, then a trace or `label` of one member. Verify: numbers in HANDOFF.md.
- [ ] 4.2 Docs: `openspec/docs/architecture.md` (`mixers.py`, the new columns, caps under Resource limits), `README.md` (custodial mixers: the catalogue, what a seed claims, what a mixer cluster claims, that leads are not labels; usage policy line), and `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: the docs name the caps, the sources and that a member is never labelled.
- [ ] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-custodial-mixers --strict` and `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/custodial-mixers` into `main` when the owner asks.
- Later: more custodial mixers (Helix and others) as catalogue entries with their own sources; Tornado Cash linking (4.13).
