# Design

Phase 0 research, done on 2026-11-16 from each project's repository, README, licence file and sample data. Facts below were read from those files on that date; anything not confirmed is marked **to verify**.

## Context

Today (see `src/chainrecon/labels/`):

- `known.json` — curated, shipped, one entry per address with `source` and `source_kind`.
- `imported_labels.json` in `~/.chainrecon` — ScamSniffer + OFAC ETH, **one label per address**; a later list overwrites an earlier one.
- `bulk.py` — SQLite (`labels(key PRIMARY KEY, chain, set_name)` + `sets`) for the OKX proof-of-reserves set; also one set per address.
- `audit.py` — source strength by `source_kind`: self-published / official-list 3, explorer-tag / research 2, community 1, none 0.
- Label types: sanctioned 100, mixer 90, scam 85, bridge 40, exchange 20, dex / service / unknown 0.
- Policy already in the code: third-party lists are **downloaded on the user's machine, not shipped** (ScamSniffer is GPL).

The new sources hold ~0.5–1M addresses each, several sources per address, so the one-label JSON file does not scale and cannot show provenance from more than one source.

## 1. Source survey (task 0.1)

| # | Source | Data licence | Format, size | Chains | Updated | Per-label source? | Verdict |
|---|---|---|---|---|---|---|---|
| 1 | prettydeath/wallet-attribution | Code MIT; **data keeps each upstream's licence** (stated in LICENSE) | CSV/JSON per chain, 9 columns `address,network,entity,label,category,source,source_url,confidence,last_updated`; `_all.csv.gz` 17 MB, ~635k addresses | 48 | 2026-10-01, rebuilt from upstream | Upstream name + URL, confidence high/medium/low | **Phase 1**, only for its upstreams we do not import directly |
| 2 | graphsense/graphsense-tagpacks | MIT | 87 YAML TagPacks, ~30 MB; ActorPack 1.5 MB | BTC mostly, also ETH, TRX, BCH, LTC, ZEC, XRP… | daily (2026-11-16) | **Yes**: `source` URL per tag/pack, `confidence` from a 14-level taxonomy, `category`/`abuse`, `actor`, `lastmod` | **Phase 1**, primary source |
| 3 | dawsbot/eth-labels | MIT (repo) | `data/csv/accounts.csv` 12 MB (`address,chainId,label,nameTag`), tokens.csv 7.7 MB | 9 EVM | 2026-09-25 | **No** — scraped from Etherscan-family label clouds | **Phase 1**, weak (explorer-tag); see Etherscan note |
| 4 | ImMike/crypto-wallet-address-labels | MIT (repo) | 7 small folders re-packaging other repos (219–6,700 rows each) | ETH, BSC, SOL, BTC | 2026-03 | Points to upstream repos | **Skip** — mostly duplicates of Forta/Etherscan data; take upstreams directly if needed |
| 5 | forta-network/labelled-datasets | MIT | 4 CSVs, ~1.4 MB (phishing, malicious contracts + deployer, exploit/heist) | ETH, Optimism | **2023-01, stale** | Column `source`; tags come from Etherscan/Luabase | Phase 3; already inside wallet-attribution |
| 6 | 0xB10C/ofac-sanctioned-digital-currency-addresses | MIT; data is US government public record | `lists` branch: one TXT/JSON per ticker (XBT, ETH, TRX, USDT, USDC, LTC, BCH, SOL, ARB, BSC, XRP, XMR, ZEC, DASH, ETC, BSV, BTG, XVG) | 18 tickers | nightly | Treasury SDN; **no entity names** | **Phase 1**, extend from ETH to all tickers |
| 7 | DefiLlama-Adapters `cex/` | **No LICENSE file** in the repo | JavaScript adapters; many fetch the address list live from the exchange (e.g. Bybit PoR CSV) | many | daily | Exchange's own PoR page | **Do not parse JS**. Use wallet-attribution's extracted `defillama-cex` rows, or add exchange PoR importers like the existing OKX one |
| 8 | git-disl/EllipticPlusPlus | **No licence** in the repo (all rights reserved by default); the Hugging Face mirror `AI4FinTech/ellipticpp` says `license: unknown`; its transactions are the Kaggle Elliptic set (CC BY-NC-ND 4.0) | Data on Google Drive (repo CSVs are Git-LFS pointers); actors 822,942 addresses, classes illicit 14,266 / licit 251,088 / unknown 557,588, 56 features; 49 time steps. Checked 2026-11-17: actor ids are **real BTC addresses** (39/39 sampled from `AddrTx_edgelist.csv` pass ChainRecon's checksum check, e.g. `14YRXHHof4BY1TVxN5FqYPcEdpmXiYT78a`) and block heights are real (sample 439,586–485,959, Nov 2016 – Sep 2017); **transaction ids are Elliptic's anonymised integers** (`230325127`), not txids | BTC | 2023-11 | No — class only, no entity | **Benchmark only**, user downloads; never imported as labels |
| 9 | Elliptic2 — correct repo is **MITIBMxGraph/Elliptic2** (git-disl/Elliptic2 does not exist) | Code Apache-2.0; data on Kaggle `ellipticco/elliptic2-data-set` under **CC BY-NC-ND 4.0** (checked 2026-11-17; elliptic.co/elliptic2 no longer describes it) | `nodes.csv`, `edges.csv`, `background_nodes.csv`, `background_edges.csv`, `connected_components.csv`; ~88 GB, last updated 2024-04-23. Nodes are **clusters**, not addresses (49M clusters, 196M edges, 122K labelled subgraphs, 1 year of data; features binned "to protect the intellectual property of Elliptic") — nothing maps to an address ChainRecon can look up | BTC | — | No | Phase 3 benchmark |
| 10 | Kaggle ellipticco/elliptic-data-set | **CC BY-NC-ND 4.0** | ~700 MB, 203,769 transactions with anonymised ids (**to verify**) | BTC | 2019-07 | No | Phase 3 benchmark only, needs Kaggle account; never redistributed |
| 11 | HF ai-decisions/ofac-sdn-crypto-addresses | Apache-2.0 | parquet + TagPack YAML | multi | 2026-09 | Treasury SDN URL, entity name | Same data as GraphSense pack `aidecisions_ofac.yaml` (1,005 tags with SDN entity names) — take it from GraphSense |
| 12 | Bitquery address labels | **Commercial: $12,000** one-time; free sample only | Parquet ~4.9 GB, 192.6M rows, 38 chains | 38 | 2026-10 | — | **Not a free source.** Drop from the backlog; the sample may be used to check the schema |
| 13 | OpenSanctions | **CC BY-NC 4.0**; commercial use needs a licence | FollowTheMoney JSON / CSV, `default` dataset ~3.9M entities; crypto wallets as their own entities (**to verify** schema) | multi | daily | Per-entity source datasets | Phase 3: entity names, EU/UK/UN lists beyond OFAC; show the NC licence to the user |
| 14 | stephenrodrick17-cloud/chaintracer | none | — | — | 2026-06 | — | **Not relevant**: a supply-chain transparency project, not crypto tracing. Drop |
| 15 | GraphSense org | MIT (graphsense-lib) | — | — | active | — | Reference: TagPack schema, confidence taxonomy, actor model |

### Etherscan-derived data

eth-labels, Forta, the GraphSense `etherscan-*` packs and wallet-attribution's `etherscan-labels` rows all come from scraping Etherscan-family label pages. Their quality is uneven: GraphSense's `etherscan-wordcloud-exchange.yaml` types ordinary token contracts ("2GT_token", "A2A Token") as `exchange`. Decision: never ship it; the user downloads it with `update-labels`, as with ScamSniffer.

**Etherscan terms** (task 0.5, checked 2026-11-17 at etherscan.io/terms, "Last updated: August 13, 2026"): section 8 forbids any "robot, spider, crawler, scraper or other automated means" except search indexing, forbids "the reproduction of any content posted (such as public labels or name tags)" without Etherscan's consent, and forbids using Etherscan data "directly or indirectly" for AI or machine learning; section 10 claims copyright in the site's content and allows excerpts only with "full and clear accreditation" to Etherscan. So Etherscan treats its label clouds as its own content: eth-labels, the GraphSense `etherscan-*` packs, wallet-attribution's `etherscan-labels` rows and XBlock's phishing accounts are copies made against these terms. ChainRecon never ships them, but `update-labels` makes a local copy on the user's machine and `labels why` reproduces the name tag. How ChainRecon treats these sources: decision 15 (opt-in).

**eth-labels import** (task 2.3, 2026-11-16): `data/csv/accounts.csv` from the repository's default branch `v1` (`master` returns 404). chainId → chain for ChainRecon's EVM chains (1, 56, 137, 42161, 10, 8453); other chainIds (Avalanche, World Chain, Celo, Gnosis) and truncated addresses are counted and skipped. Strength 1, kind attribution, confidence empty, upstream "Etherscan-family label cloud (<explorer host>)", `source_kind` `explorer-tag`. Type only from slugs naming a category (phish-hack, scam, heist, exploit, `*-exploit` → `scam`; tornado-cash, mixer → `mixer`; exchange, dex, bridge; gambling, mining → `service`); the ~760 service-name slugs stay `unknown` with their name (bitget: 19,070 addresses, 31 with the `exchange` slug — mostly deposit addresses). OFAC slugs never give `sanctioned` (decision 12). An address on several chains keeps the chain whose slugs give the riskiest type, ties Ethereum first; that chain's slugs go into `category`. Live file 2026-11-16: 144,378 rows → 99,823 addresses (eth 86,905, base 5,859, bsc 3,011, arbitrum 2,648, optimism 1,400); 10,874 rows on untraced chains, 15 truncated; parse ~1 s.

### Duplication

wallet-attribution already contains eth-labels, GraphSense, Forta, OFAC (0xB10C) and DefiLlama CEX. Two rows from it and from its own upstream are **one** piece of evidence, not two. ChainRecon must never present that as agreement between sources.

### Second survey (2026-11-16)

A second list of candidates, checked the same way:

| # | Source | Data licence | Format, size | Updated | Verdict |
|---|---|---|---|---|---|
| 16 | Ransomwhere — [Zenodo 13999026](https://zenodo.org/records/13999026) (same data as the `api.ransomwhe.re/export` endpoint) | **CC BY 4.0** | `ransomwhere.json` 5.6 MB: 11,178 BTC addresses, each once, with `family` (Locky 7,037, NotNevada 2,802, Unlabeled 721, Conti 103…), transactions, amounts (wallet-attribution carries 11,186 `ransomwhere` rows) | version 1.1.0, last `updatedAt` 2024-10-27 (checked 2026-11-17: still the latest version), frozen since | **Phase 1**: small, free, cites the ransomware family. Crowdsourced → strength 1. Import directly and skip wallet-attribution's `ransomwhere` rows (decision 4). Download from zenodo.org (versioned, licence stated) |
| 17 | BitcoinHeist, [UCI 526](https://archive.ics.uci.edu/dataset/526/bitcoinheist+ransomware+address+dataset) | **CC BY 4.0** | 2,916,697 rows of address-per-day features, 2009–2018; ransomware labels from the Montreal, Princeton and Padua studies | 2020 | Phase 3: benchmark; its ransomware addresses as `research` (strength 2) labels only after checking the overlap with Ransomwhere |
| 18 | IBM AML-Data ([GitHub](https://github.com/IBM/AML-Data), Kaggle `ealtman2019/ibm-transactions-for-anti-money-laundering-aml`) | Repo Apache-2.0; **data CDLA-Sharing-1.0** | synthetic bank transactions, not crypto | 2025 | Phase 3, low priority: only to test pattern detectors (cycles, fan-in/fan-out) with complete labels; never labels |
| 19 | XBlock (xblock.pro): Ethereum phishing (1,262 accounts) and Ponzi (3,794 contracts) | **to verify** (site is a JS app; download terms not readable without it) | — | academic | Phase 3: check terms; phishing accounts come from Etherscan tags, so treat like other Etherscan-derived data |
| 20 | [vile/ofac-sdn-list](https://github.com/vile/ofac-sdn-list) | **no licence**; data US government public record | release assets JSON/TOML/CSV/TXT, checked daily | 2026-11-14 | **Skip**: same Treasury SDN XML as 0xB10C. At most a cross-check of the count (0xB10C has 1,074 addresses on 2026-11-16) |
| 21 | USDT/USDC blacklist (on-chain `AddedBlackList`/`RemovedBlackList`, `Blacklisted`/`UnBlacklisted` events) | on-chain data | ~7,268 USDT addresses blacklisted in 2023–2025 (BlockSec / AMLBot reports, **to verify**) | live | Already covered twice: `chainrecon freeze` checks one address live (`freeze.py`), and wallet-attribution replays the events with unfreezes applied. Import wallet-attribution's rows; **a freeze is not a label of wrongdoing** (see decision 10) |
| 22 | [brianleect/etherscan-labels](https://github.com/brianleect/etherscan-labels) | MIT (repo) | JSON/CSV dumps of Etherscan-family label pages | **2023-10, stale** | Skip direct import; already inside wallet-attribution as `etherscan-labels` |
| 23 | [verynifty/RolodETH](https://github.com/verynifty/RolodETH) | MIT | 144 MB, Ethereum | **2023-01, stale** | Phase 3 at most; check overlap with eth-labels first |
| 24 | PyTorch Geometric `EllipticBitcoinDataset` | as Kaggle Elliptic: **CC BY-NC-ND 4.0** | loader for the same three CSVs | — | Convenient way to load the Elliptic benchmark in `tools/`; adds a heavy optional dependency, so only as an alternative to reading the CSVs |
| 25 | [mempool/mining-pools](https://github.com/mempool/mining-pools) (found via ChainQuery) | MIT | JSON of coinbase tags and pool payout addresses | 2026-11-14 | Phase 3: small, maintained BTC source for `service` (mining pool) labels |

Notes:

- `qwqw3535/EllipticPlusPlus` is a fork (now `donggyu-lee1/EllipticPlusPlus`) of `git-disl/EllipticPlusPlus`; use the original.
- Elliptic2 (paper arXiv 2404.19109): 122k labelled subgraphs in a background graph of 49M clusters and 196M transactions — the most relevant benchmark for laundering shapes. Data terms still **to verify** (task 0.5).
- OpenSanctions: the count of 14,049 crypto addresses comes from that conversation, not from OpenSanctions data — **to verify** when the importer is written.

### Mixers (third survey, 2026-11-16)

Most mixer material is **methods**, not labels: it belongs to the clustering engine (task 4.6) and its output is `heuristic`, never a label.

| # | Source | Licence | What it is | Updated | Verdict |
|---|---|---|---|---|---|
| 26 | Dune Spellbook `tornado_cash.deposits` / `tornado_cash.withdraws` | Dune terms; needs a Dune account / API key | All Tornado Cash deposits and withdrawals on Ethereum, BSC, Avalanche, Arbitrum, Optimism, Gnosis | live | Later: input for deposit↔withdrawal linking. A new host and an API key → own change with its own reason. Alternative without a key: read pool events through the Etherscan key ChainRecon already uses |
| 27 | Tutela ([pareto-xyz/tutela-app](https://github.com/pareto-xyz/tutela-app); `TutelaLabs/tutela-app` redirects) | **no licence** (all rights reserved) | 2 general Ethereum + 5 Tornado-specific heuristics linking deposits to withdrawals; data from BigQuery | 2024-01 | Use the **published heuristics** (arXiv 2201.06811) as a reference; do not copy code |
| 28 | UZH, "Clustering Deposit and Withdrawal Activity in Tornado Cash" (arXiv 2510.09433, 2025) | paper | Address reuse, transactional linkage and a FIFO time-matching rule across Ethereum, BSC, Polygon | 2025 | Reference for the same linking feature |
| 29 | [blocksecteam/bitcoinmixing](https://github.com/blocksecteam/bitcoinmixing) (WWW'21) | **no licence** | 2.1 MB JSON: ChipMixer mixing transactions, ShapeShift crawl, Wasabi transactions | 2021-04 | Research reference and test data for detectors only; not imported as labels (no licence, historical) |
| 30 | "Unmixing the Mix" (DFRWS EU 2025) | paper | Identifies depositors, withdrawers and internal mixer addresses by wallet fingerprints | 2025 | Reference for custodial-mixer clustering |
| 31 | [crocs-muni/coinjoin-analysis](https://github.com/crocs-muni/coinjoin-analysis) (PETS 2026) | **MIT** | Scripts over CoinJoins extracted by the Dumplings tool (Wasabi 1.x/2.x, Whirlpool, JoinMarket); ships per-protocol `false_cjtxs.json` lists | 2026-11, active | Phase 3: its false-positive lists are useful test data for a CoinJoin detector |
| 32 | CoinJoin detection papers (Stütz et al., arXiv 2109.10229; Schnoering & Vazirgiannis, arXiv 2311.12491) | papers | Rules with >99% precision; Whirlpool = 5 inputs / 5 equal outputs | — | Phase 3: implement a CoinJoin transaction detector in BTC tracing |
| — | Blender, Sinbad, ChipMixer, Bitcoin Fog | — | No open dataset; only the few addresses in OFAC / court documents | — | Seeds only; expanding them is clustering (heuristic) |

Context that affects labels:

- **Tornado Cash was removed from the SDN list on 2025-03-21.** Verified: none of the four Tornado Cash addresses in `known.json` are in the current 0xB10C ETH list, and `known.json` types them `mixer`, not `sanctioned`. But aggregators keep old copies: a 2022 GraphSense or wallet-attribution row can still say "OFAC sanctioned". See decision 12.
- CoinJoin coordinators changed in June 2024 (zkSNACKs Wasabi and Samourai Whirlpool shut down; independent Wasabi 2.x coordinators since). A CoinJoin transaction shows coins were mixed, not that a participant is a mixer operator or a criminal.
- Gaps: no open data for Railgun, Privacy Pools, mixers on Tron and Solana, or instant-swap services used as mixers.

### Beyond labels (fourth survey, 2026-11-16)

Suggestions checked against what ChainRecon already does:

| Suggestion | Already in ChainRecon | Finding | Verdict |
|---|---|---|---|
| Exchange exit points | `offramp.py` finds per-user deposit addresses by behaviour; `known.json` has 295 EVM, 172 BTC, 116 Tron, 103 Solana exchange labels; `tools/refresh_por.py` refreshes Binance, HTX, MEXC, Bybit PoR wallets; OKX PoR import | Dune `cex.flows` / `labels` need a Dune account and API key, and Dune's terms apply | Skip Dune. Grow the PoR importers (task 4.2) and wallet-attribution's `defillama-cex` rows |
| Risky exchanges / OTC (Garantex, Grinex, Huione) | — | Their addresses come only through sanctions lists; Huione was named under FinCEN section 311, which is **not** an address list (**to verify** whether any list carries its addresses) | Via OFAC/OpenSanctions entity names (decisions 5, 12); a "high-risk service" type belongs to the risk engine |
| Tron and USDT | Tron fetcher, TRC-20 transfers, `chainrecon freeze` (live USDT/USDC blacklist check), Tronscan red tags | Bulk USDT blacklist is in wallet-attribution (events replayed, unfreezes applied) | Covered by decision 10 and task 4.11; no new module |
| Hacks database | — | DefiLlama `api.llama.fi/hacks`: 1,358 incidents (104 bridge hacks) with date, amount, chain, technique — **no addresses and an empty `source` field**; latest entry 2026-11-15; data terms **to verify**. SlowMist Hacked and rekt.news are websites without a download | Phase 3: incident catalogue for case context only; attacker addresses must be taken from post-mortems with a citation, as `known.json` does (e.g. Ronin Bridge Exploiter) |
| DPRK / Lazarus | `known.json`: Ronin Bridge Exploiter (Lazarus), from OFAC | OpenSanctions `us_fbi_lazarus_crypto`: 33 wallets + 1 organisation, all from the FBI note on the $41M Stake.com theft; updated 2026-11-11; OpenSanctions licence (CC BY-NC 4.0) | Part of the OpenSanctions change (task 4.3); a DPRK risk category belongs to the risk engine |
| Victim scam reports | ScamSniffer imported; `investigate` already advises reporting to chainabuse.com | Chainabuse API answers 401 without a key | Phase 3 at most, `community` strength 1; needs a key and its terms checked |
| THORChain | `bridges.py` matches same-address transfers across chains | Midgard API is public and keyless; its hosts did not answer from this machine (**to verify**) | Later cross-chain change: follow THORChain swaps (ETH→BTC after hacks) as an explicit link, not a heuristic |
| Lightning, Monero | — | — | Small task: trace marks the point where the trail ends (Lightning channel open, swap to XMR) instead of showing it as unknown |
| Solana labels | 103 exchange labels in `known.json` | wallet-attribution and eth-labels add little for Solana | Gap remains; note in README |
| FollowTheMoney entity model | — | MIT, active (2026-11-11); has `CryptoWallet` (`publicKey`, `currency`), `Organization`, ownership links | Use its schema names for the entity-model change (task 4.5) so OpenSanctions data needs no conversion and exports open in Aleph; no dependency required |
| Reference cases as regression tests | `cases/coldcard-2026`, `cases/fragment-api-ton-2026` | `selftest.py` must not call live APIs | Freeze the chain data of 3–5 public cases (Ronin, Bybit, DMM) as offline fixtures once, then assert trace results |
| Usage policy and appeal | README ends with "an investigative aid, not evidence of wrongdoing"; Contributing says "a wrong label is worse than no label" | No way to report a wrong label | Decision 14 |

## 2. Provenance model (task 0.2)

Every imported label row stores:

| Field | Example |
|---|---|
| `dataset` | `graphsense-tagpacks`, `ofac-0xb10c`, `wallet-attribution`, `eth-labels` |
| `upstream` | the source the dataset itself cites: a URL (TagPack `source`), or a name (`defillama-cex`); empty when none |
| `licence` | SPDX id or text, e.g. `MIT`, `US-Gov public record`, `CC-BY-NC-4.0`, `upstream licences` |
| `imported_at` | download date |
| `lastmod` | the upstream's own date for the tag, when given |
| `confidence` | the upstream's value verbatim (`authority_data`, `web_crawl`, `medium`…) |
| `strength` | ChainRecon's 0–3 scale, mapped below |
| `kind` | `attribution` or `heuristic` |
| `category` | upstream category verbatim (`ransomware`, `coinjoin`, `mining_pool`…) and the ChainRecon `type` it maps to |
| `name`, `actor` | label text and the GraphSense actor id when present |

Confidence → strength / kind (the GraphSense taxonomy is used as the reference vocabulary):

| Upstream confidence | strength | kind |
|---|---|---|
| `ownership`, `override`, `ledger_immanent`, `manual_transaction`; exchange's own PoR | 3 | attribution |
| `authority_data` (OFAC etc.) | 3 | attribution |
| `service_api`, `forensic_investigation`, `service_data`, `trusted_provider`, `forensic`; wallet-attribution `high` | 2 | attribution |
| `untrusted_transaction`, `web_crawl`; wallet-attribution `medium`; eth-labels | 1 | attribution (weak) |
| `heuristic`, `unknown`; WalletExplorer-style cluster expansion; CoinJoin output addresses | 0 | **heuristic** |

`is_cluster_definer` is stored but never used to spread a label to other addresses.

## 3. Reference projects (task 0.3)

- **GraphSense**: adopt the TagPack confidence taxonomy and the idea of an actor separate from a tag; do not adopt its cluster-wide tag propagation in phase 1.
- **ChainQuery Sources**: assigns its own confidence per source, separate from the source's claim — the same approach as `strength` above. It lists WalletExplorer (38M rows, scraped, clustering-based) as its largest source; for ChainRecon that would be `heuristic`.
- **Chain Screener** (a plan, 0 stars, not production code): ideas worth borrowing for the later risk engine: a sanctions check is fail-closed (missing data never reads as clear); a small (dust) amount never erases a sanctions hit; screening never declares an address "clean". Already ChainRecon's stance ("unknown, risk 0" is not a clearance).
- **wallet-attribution**: its "honest limitations" match ours: Bitcoin exchange tags are mostly cluster-derived and historical (2013–2020); CoinJoin outputs show coins were mixed, not that the owner is a mixer; per-user exchange deposit addresses are not in public lists.

## 4. Decisions (task 0.4)

1. **Storage**: move imported labels into the existing SQLite database (`bulk.py`), with a `(address, dataset)` key so one address can carry many sources. `imported_labels.json` is migrated once and then retired. OKX stays as it is.
2. **Lookup**: keep the current priority for the one label shown: `known.json` → official lists → self-published sets → other attribution by strength → explorer tags. Heuristic rows are never chosen as the label. `labels why` lists every row. Implemented for `labels why` in task 3.1 (2026-11-17): `audit.evidence()["sources"]` holds every source that knows the address — the `known.json` entry, each imported row (heuristic rows too, marked "heuristic — not a label") and a downloaded exchange set — each with dataset, label and type/category, upstream (or "no upstream source cited"), licence (or "not recorded"), import date and upstream date, confidence, strength, kind, source kind and actor; `shown` marks the one whose label is shown, and strength-1 attributions are marked weak.
3. **Risk**: `sanctioned` comes only from strength-3 official lists. Risk follows the shown label's type; a strength-1 label is shown with a "weak source" marker. New upstream categories (ransomware, darknet, hack, gambling, mining) map to existing types in phase 1 (`scam`, `service`…) with the original category kept; new risk types belong to the risk-engine change.
4. **Independence**: rows from wallet-attribution whose `source` is a dataset ChainRecon imports directly (graphsense, eth-labels, ofac, forta) are skipped; the rest are stored with `dataset = wallet-attribution` and `upstream = <its source>`. Implemented in task 2.4 (2026-11-17):
   - "Imported directly" is checked against `labels.SOURCES` at import time (`WA_DIRECT` maps `graphsense` → `graphsense-tagpacks`, `eth-labels`, `ofac-sdn` → `ofac-0xb10c`, `ransomwhere`, `forta`). Ransomwhere rows are skipped since task 2.7 added its dataset (live 2026-11-17: 11,186 rows, wallet-attribution 15,168 → 11,439 addresses); Forta rows are kept until task 4.1.
   - wallet-attribution merges records per `(address, network)` and joins their sources with `+`; the merged row keeps the most severe category and only the first source's `source_url`, so it cannot be split back into parts. A merged row with **any** directly imported part is skipped whole: its category may come from that part. Live: this drops 25k `etherscan-labels+eth-labels` and 7.5k `graphsense+ransomwhere` rows, which the direct imports cover.
   - Upstream is `<source> (<source_url>)`; confidence verbatim, `high` → strength 2, `medium` → 1, anything else → 0 and heuristic. `last_updated` (the aggregator's rebuild date) goes to `lastmod`. `source_kind` is `research`.
   - Type: scam, hack, ransomware → `scam`; exchange, mixer, bridge as such; defi, gambling, mining, service → `service`; sanctioned, terrorism, extremism, darknet, mev, entity → `unknown` with the category kept (decision 12 for `sanctioned`). `frozen` rows are skipped and counted (decision 10, task 4.11).
   - Networks map to ChainRecon chains (ethereum, bsc, polygon, arbitrum, optimism, base, tron, bitcoin, litecoin, dogecoin, solana, ton); others counted and skipped. One row per address: riskiest type, then higher confidence, then network order.
   - Download: `data/_all.csv.gz` (one 17 MB snapshot) from raw.githubusercontent.com.
   - Quality note: wallet-attribution categorises free-form labels by keyword, so a few rows are wrong, e.g. a Forta "deployer of a malicious contract" typed `mixer` because its token was named "$TORNADO". They are strength 1.
   - Live run 2026-11-17 (data built 2026-10-01): 634,626 rows → 15,168 addresses (polygon 4,759, btc 4,503, eth 4,479, sol 318, bsc 317, tron 298, ltc 228, arbitrum 72, doge 70, optimism 49, ton 40, base 35); types scam 5,879, unknown 5,268, exchange 3,519, service 320, bridge 173, mixer 9; confidence high 3,506, medium 11,662. Skipped: 607,345 rows citing a direct source, 9,760 freezes, 1,965 on untraced chains, 37 invalid. Parse ~2 s.
5. **OFAC**: import every ticker; keep only addresses that validate for a chain ChainRecon supports (XMR, ZEC, DASH, XVG, BTG, BSV, ETC, BCH, XRP are counted and skipped). Entity names come from GraphSense's `aidecisions_ofac` pack when it has the address; the sanctioned flag comes from the 0xB10C list. All tickers form **one** dataset (`ofac-0xb10c`) and are replaced together: if a traced ticker cannot be fetched, the previous copy of every ticker stays, so a partial download never drops sanctions labels. Token lists (USDT, USDC) mix chains, so each address takes the first chain it validates for. An address filed under the wrong ticker (on 2026-11-16 a Tron `T…` address under XBT, on no other list) is kept with the traced chain it validates for: sanctions fail closed. Live check 2026-11-16: 1,030 addresses kept (btc 534, tron 352, eth 127, ltc 13, sol 4), 32 skipped on untraced chains.
6. **YAML**: TagPacks need a YAML parser. Add PyYAML as an optional extra (`pip install -e ".[labels]"`), always with `yaml.safe_load`; without it `update-labels` skips GraphSense and says how to enable it. Implemented in task 2.2 (2026-11-16):
   - The safe loader only: `yaml.load(text, Loader=CSafeLoader)` (libyaml's version of `safe_load`, same rules) when present, else `SafeLoader`. Pure-Python parsing of all 87 packs takes over a minute; libyaml takes ~6 s.
   - Download: one repository archive, `github.com/graphsense/graphsense-tagpacks/archive/refs/heads/master.zip` (redirects to `codeload.github.com`, ~14 MB), not 87 raw files: one consistent snapshot, and no file list to fetch from `api.github.com`. This is the one exception to decision 7's `raw.githubusercontent.com`; still contacted during `update-labels` only.
   - Each tag inherits the pack header's fields it does not set. One row per address; when several tags name it, the strongest attribution is kept.
   - Type: `abuse` wins over `category`. Fraud concepts (ransomware, sextortion, phishing, scam, ponzi/pyramid scheme, investment fraud, service_hack) → `scam`; exchange → `exchange`; mixing_service → `mixer`; defi_dex → `dex`; miner, gambling, defi, defi_lending, wallet_service, service, organization → `service`; anything else (market, user, sanction, terrorism, extremism) → `unknown` with its name, until the risk engine (task 4.8) adds types. The verbatim concept is kept in `category`.
   - Heuristic: confidence `heuristic`, `unknown`, missing or unrecognised; and category `coinjoin` whatever its confidence (§2).
   - Skipped and counted: currencies with no traced chain, `black_list` tags (the USDT blacklist, including the zero address: decision 10, task 4.11), invalid addresses, packs that do not parse.
   - OFAC entity names: when the shown label is the official list's `sanctioned` row, a `sanction` row from another dataset supplies the entity name ("OFAC SDN (sanctioned): <entity>").
   - `is_cluster_definer` is not stored yet (§2 says it is never used); it is added with the clustering engine (task 4.6).
   - Live run 2026-11-16: 87 packs, 499,651 addresses (btc 483,438, eth 15,767, tron 361, ltc 59, bsc 15, sol 5, doge 5, polygon 1); 37,223 heuristic; 211 on untraced chains, 774 blacklist tags, 29 invalid skipped; ~14 s; the database grows by ~150 MB.
7. **Shipping**: no dataset is shipped. Everything is downloaded by `update-labels` from `raw.githubusercontent.com` (GitHub-hosted lists) — no address under investigation is sent anywhere. Non-commercial licences (OpenSanctions, Kaggle Elliptic) are shown in `update-labels` output and `labels why`. Implemented for `update-labels` in task 2.5 (2026-11-17): each stored list prints its count, then `licence: <licence>` and what was skipped and why; a failed, empty or unreadable download, or a database error, stores nothing (each dataset is replaced in one transaction) and the error ends with "kept the previous copy (N addresses, imported <date>)" or "no previous copy to keep". The fetchers no longer word this themselves; `labels._kept()` does it once. The plain-list importer (ScamSniffer) counts entries that are not valid addresses as skipped.
8. **Benchmarks**: Elliptic++ / Elliptic2 / Kaggle Elliptic are read from a folder the user points to (`tools/`), never downloaded by ChainRecon and never turned into labels. Checked in task 0.5 (2026-11-17): Elliptic++ has no licence and builds on CC BY-NC-ND data, so the `tools/` script only reads the user's own copy, writes aggregate numbers (counts, precision/recall, no per-address rows) and says the data is for non-commercial research. Its actor ids are real BTC addresses, so the benchmark can compare ChainRecon's labels and heuristics with Elliptic++ classes address by address; its transaction ids are anonymised, so it cannot fetch those transactions from the chain — the address↔transaction edges in the dataset are the graph to work on. Elliptic2 holds clusters only, so it cannot be joined to ChainRecon's addresses; it stays a later graph-model benchmark (task 4.4). Implemented in task 2.6 (2026-11-17) as `tools/elliptic_benchmark.py FOLDER [--max-inputs N] [--no-labels] [--json OUT]`: finds `wallets_classes.csv`, `AddrTx_edgelist.csv` and (optional) `AddrAddr_edgelist.csv` anywhere under the folder and scores, against the illicit/licit classes (unknown not scored): (1) the label `labels.attribution()` shows from the local database — type × class and sanctioned/mixer/scam as a predictor of illicit; (2) common-input ownership, joined transitively (union-find) — cluster sizes, the largest cluster's share, clusters mixing illicit and licit, and "another member is illicit"; (3) one-hop exposure over payments — "a counterparty is illicit". (2) and (3) are scored seeded with Elliptic's illicit addresses (leave-one-out) and with ChainRecon's risky labels. `--max-inputs` leaves out wide (CoinJoin-like) transactions. Output and JSON hold counts, precision, recall and base rate only; no network.
9. **Untrusted text**: all imported names, categories and URLs are attacker-influenced (anyone can open a PR to these repos): escape in HTML, neutralise in CSV, show URLs as text.
10. **Stablecoin freezes**: an address blacklisted by Tether or Circle is shown as a fact ("blacklisted by Tether", with the date when known), not as a label type with risk. Issuers freeze on law-enforcement requests, but also victims' and exchanges' own addresses. Only a source naming the wrongdoing sets a risk type.
11. **Ransomware**: Ransomwhere's `family` is stored as the category (`ransomware: Locky`); in phase 1 it maps to type `scam`, and to its own type in the risk-engine change. `Unlabeled` family stays as such, not guessed. Implemented in task 2.7: dataset `ransomwhere`, `source_kind` community, strength 1, upstream "ransomwhe.re crowdsourced reports", `lastmod` from `updatedAt`, name `Ransomware: <family>`; an address reported under a family and as Unlabeled keeps the family. Transactions and amounts are not stored (ChainRecon reads them on-chain). Downloaded from `zenodo.org/api/records/13999026/files/ransomwhere.json/content` (a new host, during `update-labels` only); the `{"result": […]}` shape of `api.ransomwhe.re/export` is read too. Live: 11,178 addresses, 721 Unlabeled, parse 0.1 s.
12. **Sanctions are current, not historical**: type `sanctioned` comes only from the latest download of the official list (0xB10C OFAC; later OpenSanctions). A sanctions tag from any other dataset (GraphSense, wallet-attribution, HF) gives only the entity name; if the address is not on the current list, it is shown as "listed by OFAC per <dataset>, <date>; not on the current list". This is what keeps delisted Tornado Cash addresses `mixer` (risk 90), not `sanctioned`. Implemented in task 2.8 (2026-11-17):
   - A sanctions tag (GraphSense concept `sanction`, wallet-attribution category `sanctioned`, eth-labels slugs `ofac-*`) is stored as the row's **sanctions claim**, a JSON column `sanction` in `imported` (name, date, upstream, list = OFAC when the tag names OFAC or Treasury); older databases gain the column on open.
   - A sanctions tag never beats a typed tag for the same address: GraphSense keeps the `tornado_cash.yaml` `mixing_service` tag over the `aidecisions_ofac` tag, wallet-attribution keeps the `mixer` row over the `sanctioned` row, and the claim moves to the kept row. (Before, `aidecisions_ofac.yaml` sorted first and won the tie, so a pool known only to GraphSense showed as `unknown: TORNADO CASH`.)
   - `bulk.sanctions_notes(address)`: when no official list carries the address, one note per claim, "listed by OFAC per <dataset>, <lastmod or download date> (as <name>); not on the current list (downloaded <date>)"; without any official list downloaded it says so instead. `audit.evidence` returns them as `sanctions` (also when the label comes from `known.json`), `labels why` prints them, JSON reports carry them. The SDN entity name on an official-list label now comes from the claim.
13. **Mixer methods are heuristics**: CoinJoin detection, Tornado Cash deposit↔withdrawal linking and custodial-mixer clustering go into the clustering-engine change, output `kind = heuristic` with the method named, and never create labels (spec: "Attributions and heuristics stay apart"). Linking a withdrawal to a deposit is a probability about a person's privacy; reports say so. The heuristics ChainRecon already has were brought under this rule in task 3.2 (2026-11-17): `src/chainrecon/heuristics.py` names each method (`offramp-forwarding`, `bridge-timing`, `first-funder`, `gas-funding`, `common-input`) and `heuristics.mark()` adds `kind = "heuristic"` and `method` to every result (`offramp.detect`, `funder.funding_chain` hops, `gascluster.cluster`, `bridges.find_arrivals`); trace findings from a label carry `kind = "attribution"`. Nothing they find is written to the label database. An off-ramp finding no longer reads as a label ("OKX deposit (off-ramp)") but as "likely OKX deposit (heuristic: offramp-forwarding)" with the exchange in `company`; the case-file headline, the HTML "Act now" box and `investigate`'s guidance say the funds *probably* reach the exchange when only an off-ramp says so; the CLI (`funder`, `offramp`, `cluster`, `crosschain`, `watch`) and the web UI name the method.
14. **Wrong labels can be reported**: README gets a usage policy (what a label claims, that it is not evidence of wrongdoing) and a procedure to dispute a label: an issue template naming the address, the label and the counter-evidence; a disputed label in `known.json` is marked as disputed until reviewed; an imported label is disputed upstream, and ChainRecon can hide it locally. Labels name what the source says ("on OFAC SDN", "reported as phishing by ScamSniffer"), never "criminal".
15. **Etherscan-derived labels are opt-in** (decided by the project owner 2026-11-17, after task 0.5): Etherscan's terms forbid reproducing its name tags and scraping (§1 "Etherscan terms"). Options were keep as is, opt-in, or drop; chosen: opt-in. Implemented in task 2.9 (2026-11-17):
   - Without `update-labels --etherscan-derived`: eth-labels (`SOURCES` entry `etherscan_derived: True`) is not downloaded and its stored copy is removed (`bulk.drop_dataset`), reported as "not downloaded: Etherscan-derived; run update-labels --etherscan-derived to include it" (count `None` from `labels.update()`); GraphSense skips tags from `etherscan*` packs and tags whose source is an Etherscan-family label-cloud page (`/accounts/label`, `/labelcloud`, `/tokens/label` on etherscan.io, bscscan.com, polygonscan.com, arbiscan.io, basescan.org, ftmscan.com, snowtrace.io) — a tag citing an Etherscan transaction page as evidence is kept; wallet-attribution skips rows citing `etherscan-labels` (`WA_ETHERSCAN`). Both say how many they skipped. Live 2026-11-17: 9,440 GraphSense tags in the 6 `etherscan-*` packs; 7,008 wallet-attribution rows citing `etherscan-labels` and no directly imported source.
   - With the flag, `update-labels` first prints `labels.ETHERSCAN_TERMS` and "They stay on this machine; do not redistribute them", then imports as before.
   - Forta rows inside wallet-attribution are partly Etherscan-derived, but merged rows only say `forta`, so they are kept until Forta gets its own importer (task 4.1), which can tell them apart.
   - XBlock's phishing accounts (task 4.10) come from Etherscan tags and fall under this decision.

## Risks

- False positives become accusations: a weak "exchange" tag on a token contract, or a CoinJoin output typed `mixer`. Mitigated by strength markers and the heuristic kind.
- Stale data: Forta (2023) and much of the BTC tagging (2013–2020). `lastmod` is shown.
- Licence drift: upstreams can change licence; `update-labels` records the licence at import time and prints it for every list stored (task 2.5).
- Size: ~1.5M rows in SQLite is fine; first import may take tens of seconds.

## Open questions

- ~~Etherscan terms for scraped label data~~ — answered 2026-11-17 (§1 "Etherscan terms"); the policy that follows is decision 15.
- ~~Elliptic2 and Elliptic++ data terms; whether Elliptic++ address ids are real BTC addresses~~ — answered 2026-11-17 (§1 rows 8, 9; decision 8).
- OpenSanctions crypto wallet schema and whether the free bulk download is acceptable for this project's use.
