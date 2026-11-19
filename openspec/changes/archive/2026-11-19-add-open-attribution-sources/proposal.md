# Proposal

## Why

ChainRecon's labels today come from a small curated `labels/known.json`, two imported lists (ScamSniffer phishing, OFAC sanctioned ETH addresses from 0xB10C), OKX proof-of-reserves, and cached tonapi/Tronscan tags. That is far from the coverage that Chainalysis or Elliptic give investigators. Several open datasets already publish address attributions (exchanges, services, scams, exploits, sanctions) for many chains, with sources. Importing them would make ChainRecon useful as an open alternative for researchers, journalists and compliance analysts — but only if every imported label keeps its provenance and confirmed attributions are never mixed with heuristic clusters.

This change is the backlog and plan for that work. It is split into phases; each phase can be implemented and reviewed on its own.

## Candidate sources

Load first (phase 1): 1, 2, 3, 6, 8, and 16 (Ransomwhere), added after the second survey.

| # | Source | Use |
|---|---|---|
| 1 | [prettydeath/wallet-attribution](https://github.com/prettydeath/wallet-attribution) | Ready labels for many networks |
| 2 | [graphsense/graphsense-tagpacks](https://github.com/graphsense/graphsense-tagpacks) | Entity attribution, BTC clusters; TagPack format with source and confidence per tag |
| 3 | [dawsbot/eth-labels](https://github.com/dawsbot/eth-labels) | EVM address labels |
| 4 | [ImMike/crypto-wallet-address-labels](https://github.com/ImMike/crypto-wallet-address-labels) | Extra multi-chain labels |
| 5 | [forta-network/labelled-datasets](https://github.com/forta-network/labelled-datasets) | Scam, phishing, exploit addresses |
| 6 | [0xB10C/ofac-sanctioned-digital-currency-addresses](https://github.com/0xB10C/ofac-sanctioned-digital-currency-addresses) | Sanctioned addresses — already imported for ETH; extend to every chain in the list |
| 7 | [DefiLlama-Adapters `cex/`](https://github.com/DefiLlama/DefiLlama-Adapters/tree/master/cex) | Exchange wallets (proof-of-reserves adapters) |
| 8 | [git-disl/EllipticPlusPlus](https://github.com/git-disl/EllipticPlusPlus) | 822k BTC addresses and transaction graph — benchmark for algorithms, not a label source |
| 9 | [MITIBMxGraph/Elliptic2](https://github.com/MITIBMxGraph/Elliptic2) | Subgraph-level laundering benchmark (the git-disl link does not exist) |
| 10 | [Kaggle: Elliptic data set](https://www.kaggle.com/datasets/ellipticco/elliptic-data-set) | Original Elliptic benchmark (needs a Kaggle account) |
| 11 | [HF: ai-decisions/ofac-sdn-crypto-addresses](https://huggingface.co/datasets/ai-decisions/ofac-sdn-crypto-addresses) | Cross-check for the OFAC list |
| 12 | [Bitquery address labels](https://www.bitquery.io/datastore/datasets/address-labels) | **Dropped**: paid ($12,000), only a free sample |
| 13 | [OpenSanctions](https://www.opensanctions.org/) | Entities, sanctions, PEPs; links addresses to named entities |
| 14 | [stephenrodrick17-cloud/chaintracer](https://github.com/stephenrodrick17-cloud/chaintracer) | **Dropped**: a supply-chain project, not crypto tracing |
| 15 | [GraphSense](https://github.com/graphsense) | Reference architecture for open blockchain analytics |
| 16 | [Ransomwhere (Zenodo)](https://zenodo.org/records/13999026) | 11,186 BTC ransomware payment addresses with family (CC BY 4.0) — **phase 1** |
| 17 | [BitcoinHeist (UCI)](https://archive.ics.uci.edu/dataset/526/bitcoinheist+ransomware+address+dataset) | Ransomware addresses 2009–2018, benchmark (CC BY 4.0) |
| 18 | [IBM AML-Data](https://github.com/IBM/AML-Data) | Synthetic bank AML data for testing pattern detectors (CDLA-Sharing-1.0) |
| 19 | XBlock | Ethereum phishing and Ponzi datasets (terms to verify) |
| 20 | [vile/ofac-sdn-list](https://github.com/vile/ofac-sdn-list) | Duplicate of OFAC data; cross-check only |
| 21 | USDT/USDC blacklists | On-chain freeze events; via wallet-attribution, shown as a fact, not a risk label |
| 22 | [brianleect/etherscan-labels](https://github.com/brianleect/etherscan-labels) | Stale (2023); already in wallet-attribution |
| 23 | [verynifty/RolodETH](https://github.com/verynifty/RolodETH) | Stale (2023) Ethereum labels |
| 24 | PyG `EllipticBitcoinDataset` | Loader for the Elliptic benchmark |
| 25 | [mempool/mining-pools](https://github.com/mempool/mining-pools) | BTC mining-pool addresses (MIT) |
| 26–32 | Mixers: Dune `tornado_cash.*`, Tutela, UZH Tornado clustering (arXiv 2510.09433), BlockSec bitcoinmixing, "Unmixing the Mix", crocs-muni/coinjoin-analysis, CoinJoin detection papers | Methods for the clustering engine, not label sources — see design.md "Mixers" |
| — | Beyond labels: Dune `cex.flows`, Garantex/Grinex/Huione, DefiLlama hacks, OpenSanctions `us_fbi_lazarus_crypto`, Chainabuse, THORChain Midgard, FollowTheMoney, reference cases, usage policy | Checked against existing features — see design.md "Beyond labels" |

Also to study: [ChainQuery Sources](https://chainquery.com/sources) (catalogue of attribution sources, including GraphSense and WalletExplorer) and [Chain Screener](https://github.com/lopezpalacios/chain-screener) (open wallet screening and fund-flow tracing).

Principle: base attribution on GraphSense TagPacks + wallet-attribution; use Elliptic++ only to test algorithms. Do not just copy other people's labels — keep the source, link, date and confidence of every attribution.

## Target architecture (long term)

- **Attribution engine** — address → service → entity.
- **Clustering engine** — groups addresses, recording the method and its confidence.
- **Investigation graph** — transactions, addresses, entities, exchanges, mixers.
- **Risk engine** — sanctions, scam, darknet, ransomware, hacks.
- **Evidence & provenance** — source, link, date and confidence for every label.
- **Multi-chain** — BTC, ETH, TRON, BSC, SOL, Polygon, Arbitrum, TON, Optimism, LTC, Base, XRP.

Confirmed attributions and heuristic clusters are kept apart everywhere: in storage, in `labels why`, in reports. A cluster never turns into a label.

## What Changes

- `chainrecon update-labels` gains importers for the phase-1 label sources (GraphSense TagPacks, eth-labels, wallet-attribution for the upstreams not imported directly) and imports every supported chain from the 0xB10C OFAC list, not only ETH. Phase 0 findings and decisions: design.md.
- Every imported label records its dataset, the upstream source/reference it cites, the dataset's licence, the import date, and a confidence.
- `chainrecon labels why ADDRESS` shows all sources that know an address (not only the winning one) and marks heuristic results as heuristic.
- Elliptic++ is added as an offline benchmark for clustering and risk heuristics, not as a label source.
- Later phases (separate changes): Forta, DefiLlama CEX, OpenSanctions entities, entity model, clustering engine, new chains.

Affected CLI commands: `update-labels`, `label`, `labels why`, `labels audit`, and every command that shows labels (`investigate`, `profile`, `trace`, `report`, `check`, `assess`, `cluster`). Affected web routes: `/api/*` routes that return labels. Affected output files: case files (`*.html`, `*.json`, `*.md`), evidence packs.

New network hosts: `raw.githubusercontent.com` / `codeload.github.com` for the GitHub-hosted datasets and `zenodo.org` for Ransomwhere — only during `update-labels`, never during an analysis; nothing about the user's investigation is sent. No new API key in phase 1. New files under `~/.chainrecon`: none — imported labels move into the existing labels SQLite database, and `imported_labels.json` is migrated once. Dependencies: PyYAML as an optional extra `[labels]` for TagPacks, used only with `yaml.safe_load` (design.md, decision 6).

## Capabilities

### New Capabilities

None in phase 1 (entity, clustering and risk engines will be proposed as their own changes).

### Modified Capabilities

- `address-labels`: adds "Imported labels keep provenance" and "Attributions and heuristics stay apart".

## Impact

- Code: `src/chainrecon/labels/` (new importers, provenance fields, lookup over many sources), `labels/audit.py` (`labels why`), CLI and report rendering of label sources.
- Licences: each dataset's licence must be checked before it is imported or redistributed; datasets with non-commercial or no-derivatives terms are downloaded by the user, never shipped in the package.
- Tests: `selftest.py` checks with small local fixture files; no live downloads.
