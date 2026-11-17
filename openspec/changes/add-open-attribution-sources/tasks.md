# Tasks

## 0. Research and design

- [ ] 0.1 For each source in proposal.md, record in design.md: licence, format, size, chains covered, update frequency, whether each label cites its own source, and whether ChainRecon may redistribute it or the user must download it.
- [ ] 0.2 Study GraphSense (TagPack schema, confidence levels, actor/entity model) and ChainQuery Sources; decide the provenance fields ChainRecon stores (dataset, upstream source URL, licence, import date, confidence, kind: confirmed / heuristic).
- [ ] 0.3 Study Chain Screener and chaintracer for screening and fund-flow ideas worth borrowing; note what not to copy.
- [ ] 0.4 Decide how many sources may know one address (store all, show all in `labels why`, keep the existing priority for the single label shown).

## 1. Phase 1 importers (load first: 1, 2, 3, 6, 8)

- [ ] 1.1 OFAC (0xB10C): import every chain in the list, not only ETH. Verify in `selftest.py` with a fixture containing BTC, ETH and TRX addresses.
- [ ] 1.2 wallet-attribution importer with provenance. Verify with a fixture file.
- [ ] 1.3 GraphSense TagPacks importer: keep per-tag source, confidence and category; map categories to ChainRecon types. Verify with a fixture TagPack.
- [ ] 1.4 eth-labels importer. Verify with a fixture file.
- [ ] 1.5 A failed or empty download keeps the previous copy; `update-labels` prints a count or error per list (existing rule, extend to new lists).
- [ ] 1.6 Elliptic++: script under `tools/` that loads the dataset from a user-given path and benchmarks clustering / risk heuristics; nothing shipped in the package.

## 2. Provenance and separation

- [ ] 2.1 `labels why ADDRESS` lists every source that knows the address with dataset, upstream source, licence, date and confidence.
- [ ] 2.2 Heuristic results (gas clusters, funder links, etc.) are shown as heuristic and never stored or presented as labels.
- [ ] 2.3 Case files (HTML/JSON/MD) and evidence packs carry the provenance of every label they show.
- [ ] 2.4 Imported names and categories are untrusted text: escaped in HTML, neutralised in CSV.

## 3. Later phases (separate OpenSpec changes)

- [ ] 3.1 Forta labelled datasets (scam, phishing, exploits).
- [ ] 3.2 DefiLlama `cex/` adapters as exchange-wallet source.
- [ ] 3.3 OpenSanctions: entities, sanctions, PEPs linked to addresses.
- [ ] 3.4 Extra sources: ImMike labels, HF OFAC cross-check, Bitquery (check terms), Kaggle Elliptic, Elliptic2.
- [ ] 3.5 Entity model: address → service → entity (attribution engine).
- [ ] 3.6 Clustering engine with method and confidence per cluster.
- [ ] 3.7 Investigation graph over transactions, addresses, entities, exchanges, mixers.
- [ ] 3.8 Risk engine: sanctions, scam, darknet, ransomware, hacks.
- [ ] 3.9 Chains not yet supported: BSC, Polygon, Arbitrum, Optimism, Base, XRP (check `chains.py` for current coverage first).

## 4. Checks and docs

- [ ] 4.1 Run `python selftest.py` (offline, no API keys) and `openspec validate add-open-attribution-sources --strict`.
- [ ] 4.2 Update `openspec/docs/architecture.md` (new data under `~/.chainrecon`) and `openspec/docs/security.md` (new hosts, untrusted label text); record user-visible changes in `ЛОКАЛЬНІ-ЗМІНИ.md`; add third-party licence notices if any data is shipped.
