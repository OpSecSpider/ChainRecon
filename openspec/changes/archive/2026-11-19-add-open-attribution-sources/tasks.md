# Tasks

## 0. Research and design

- [x] 0.1 For each source in proposal.md, record in design.md: licence, format, size, chains covered, update frequency, whether each label cites its own source, and whether ChainRecon may redistribute it or the user must download it.
- [x] 0.2 Study GraphSense (TagPack schema, confidence levels, actor/entity model) and ChainQuery Sources; decide the provenance fields ChainRecon stores (dataset, upstream source URL, licence, import date, confidence, kind: confirmed / heuristic).
- [x] 0.3 Study Chain Screener and chaintracer for screening and fund-flow ideas worth borrowing; note what not to copy.
- [x] 0.4 Decide how many sources may know one address (store all, show all in `labels why`, keep the existing priority for the single label shown).
- [x] 0.5 Open questions from design.md: Etherscan terms for scraped label data; Elliptic++ / Elliptic2 data terms and whether Elliptic++ ids are real BTC addresses.

## 1. Storage

- [x] 1.1 Move imported labels into the labels SQLite database with an `(address, dataset)` key and the provenance fields from design.md §2; migrate `imported_labels.json` once. Verify in `selftest.py`: an old JSON file is migrated, ScamSniffer and OFAC ETH labels still answer `chainrecon label`, and one address can hold two datasets.
- [x] 1.2 Lookup picks the shown label by the priority in design.md decision 2; heuristic rows are never shown as the label. Verify with fixture rows of each strength.

## 2. Phase 1 importers

- [x] 2.1 OFAC (0xB10C): every ticker; keep addresses that validate for a supported chain, count and skip the rest. Verify in `selftest.py` with a fixture containing BTC, ETH, TRX, USDT (0x and T…) and XMR addresses.
- [x] 2.2 GraphSense TagPacks (optional `[labels]` extra, `yaml.safe_load`): per-tag source, confidence, category/abuse, actor, lastmod; confidence → strength/kind per design.md §2; OFAC entity names from `aidecisions_ofac`. Verify with a fixture TagPack covering header-level and tag-level fields, a `heuristic` tag, and a missing PyYAML.
- [x] 2.3 eth-labels (`data/csv/accounts.csv`): chainId → chain, strength 1, upstream "Etherscan-family label cloud". Verify with a fixture CSV.
- [x] 2.4 wallet-attribution: import rows whose `source` is not imported directly (decision 4), keep `source`/`source_url` as upstream. Verify with a fixture that includes a `graphsense` row (skipped) and a `defillama-cex` row (kept).
- [x] 2.7 Ransomwhere from Zenodo (`ransomwhere.json`, CC BY 4.0): address, family as category, type `scam` (design.md decision 11), strength 1; wallet-attribution's `ransomwhere` rows skipped. Verify with a fixture including an `Unlabeled` family.
- [x] 2.8 Sanctions only from the current official list (design.md decision 12). Verify in `selftest.py`: a fixture GraphSense/wallet-attribution row tagging a Tornado Cash pool as OFAC-sanctioned, with that address absent from the OFAC fixture, leaves the address `mixer` and `labels why` shows "not on the current list".
- [x] 2.9 Etherscan-derived labels only with `update-labels --etherscan-derived` (design.md decision 15): eth-labels not downloaded and its stored copy removed by default; GraphSense `etherscan-*` packs / label-cloud tags and wallet-attribution `etherscan-labels` rows skipped and counted; the flag quotes Etherscan's terms. Verify in `selftest.py` with fixtures for all three sources.
- [x] 2.5 A failed or empty download keeps the previous copy; `update-labels` prints count, skipped count, licence or error per list.
- [x] 2.6 Elliptic++: script under `tools/` that reads the dataset from a user-given folder and benchmarks clustering / risk heuristics; nothing downloaded or shipped.

## 3. Provenance and separation

- [x] 3.1 `labels why ADDRESS` lists every source that knows the address with dataset, upstream, licence, dates, confidence, strength and kind.
- [x] 3.2 Heuristic results (gas clusters, funder links, cluster-derived tags) are shown as heuristic and never stored or presented as labels.
- [x] 3.3 Case files (HTML/JSON/MD) and evidence packs carry the provenance of every label they show, and mark strength-1 labels as weak.
- [x] 3.4 Imported names, categories and URLs are untrusted text: escaped in HTML, neutralised in CSV. Verify with a fixture label containing `<script>` and `=HYPERLINK(`.
- [x] 3.5 Usage policy and wrong-label procedure (design.md decision 14): README section, issue template, `disputed` flag in `known.json` honoured by lookup and reports, local hide list for imported labels. Verify in `selftest.py` that a disputed label is shown as disputed and does not set risk.

## 4. Later phases (separate OpenSpec changes)

- [ ] 4.1 Forta labelled datasets (stale since 2023; already inside wallet-attribution).
- [ ] 4.2 More exchange proof-of-reserves sources: extend `tools/refresh_por.py` (Binance, HTX, MEXC, Bybit today) and the OKX import to more exchanges, instead of parsing DefiLlama JS or using Dune `cex.flows`.
- [ ] 4.3 OpenSanctions (CC BY-NC 4.0): entities, EU/UK/UN sanctions, PEPs linked to addresses, including `us_fbi_lazarus_crypto` (33 FBI-attributed Lazarus wallets); names of sanctioned exchanges/OTC (Garantex, Grinex) through it.
- [ ] 4.4 Benchmarks: Elliptic2 (MITIBMxGraph), Kaggle Elliptic (CC BY-NC-ND 4.0).
- [ ] 4.5 Entity model: address → service → entity (attribution engine), using FollowTheMoney schema names (`CryptoWallet`, `Organization`, ownership) and GraphSense actors.
- [ ] 4.6 Clustering engine with method and confidence per cluster. Caps and caching per "Resource limits" in openspec/docs/architecture.md.
- [ ] 4.7 Investigation graph over transactions, addresses, entities, exchanges, mixers. Caps and caching per "Resource limits" in openspec/docs/architecture.md. Builds on the step-by-step graph of 4.20.
- [ ] 4.8 Risk engine: sanctions (fail-closed), scam, darknet, ransomware, hacks, DPRK/Lazarus, high-risk exchanges/OTC; new label types.
- [ ] 4.10 More sources from the second survey: BitcoinHeist (UCI), XBlock (terms first), mempool mining pools, RolodETH (check overlap), IBM AML-Data for pattern-detector tests.
- [ ] 4.11 Stablecoin freeze facts in reports ("blacklisted by Tether") from wallet-attribution rows, per design.md decision 10.
- [ ] 4.12 CoinJoin detector in BTC tracing (Whirlpool 5×5 equal outputs, Wasabi, JoinMarket rules from the papers in design.md); marks the trail as obscured, `heuristic`. Test against crocs-muni `false_cjtxs.json` and BlockSec Wasabi transactions.
- [ ] 4.13 Tornado Cash deposit↔withdrawal linking (Tutela heuristics from the paper, UZH FIFO rule), `heuristic` with method and confidence; decide the data source (Etherscan logs vs Dune, which adds a host and a key). Caps and caching per "Resource limits" in openspec/docs/architecture.md.
- [ ] 4.14 Custodial mixers (ChipMixer, Blender, Sinbad, Bitcoin Fog): OFAC and court-document addresses as seeds, expansion only as `heuristic` clusters.
- [ ] 4.15 Hacks catalogue (DefiLlama `api.llama.fi/hacks`, terms to verify) for case context; attacker addresses only from cited post-mortems. Second source: SlowMist Hacked (hacked.slowmist.io), whose entries carry descriptions, links to post-mortems and sometimes attacker addresses; no documented API or terms seen on 2026-11-20, so check terms and a stable export before parsing the page.
- [ ] 4.16 THORChain via the keyless Midgard API: follow swaps across chains as explicit links.
- [ ] 4.17 Trace marks dead ends (Lightning channel open, swap to Monero) instead of showing them as unknown.
- [ ] 4.18 Reference cases (Ronin, Bybit, DMM): freeze their chain data as offline fixtures and add regression checks for trace heuristics to `selftest.py`.
- [ ] 4.19 Chainabuse reports as `community` labels (needs an API key; terms first).
- [ ] 4.20 Step-by-step tracing in the web UI (OpenSpec change `add-step-trace-ui`): the graph starts with the investigated address alone; clicking a node opens its transfers in the side panel, and the transfers the investigator picks add their counterparties to the graph, one step at a time, with undo and a saved investigation file.
- [ ] 4.9 Chains not yet supported: XRP and others from the target list (check `chains.py` first).
- [ ] 4.21 Phishing domains: MetaMask `eth-phishing-detect` (`src/config.json`, 121,625 blacklisted domains, 59 whitelisted, fuzzylist on 2026-11-20; DBAD licence, read it before importing). Domains, not addresses: mark a domain found in a case (victim's report, contract metadata, token name) as known phishing, with the list as provenance. Downloaded on the user's machine like the other lists, not shipped.
- [ ] 4.22 Social identity links (address ↔ X / Farcaster account), e.g. bluepages.fyi (6M+ addresses, 4M+ accounts). Its API is paid per query (x402, USDC on Base) and every query sends the address under investigation to a third party, which design.md decision 7 rules out by default. Only as an explicit opt-in per lookup with a warning, or from a bulk export if one appears; results are `heuristic` leads, never labels.
- [ ] 4.23 Off-chain entity pivots after 4.5: ICIJ Offshore Leaks bulk CSV (ODbL database, contents CC BY-SA, cite ICIJ) matched offline against entity names; OCCRP Aleph needs an account and API key, terms first. Matches are shown as leads with their source, not merged into entities.

## 5. Checks and docs

- [x] 5.1 Run `python selftest.py` (offline, no API keys) and `openspec validate add-open-attribution-sources --strict`.
- [x] 5.2 Update `openspec/docs/architecture.md` (labels database) and `openspec/docs/security.md` (untrusted label text, raw.githubusercontent.com during `update-labels` only); record user-visible changes in `ЛОКАЛЬНІ-ЗМІНИ.md`.
