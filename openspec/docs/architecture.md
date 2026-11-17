# Architecture

How ChainRecon is put together. Read this before adding a module, a CLI command,
a web route, a chain, or a data file.

## Layers

```
cli.py (Typer)          webapp.py (Flask, /api/*) + web/index.html (vis-network)
          \                    /
           analysis modules: trace, funder, offramp, bridges, gascluster, drain,
           poisoning, assess, verify, freeze, watch, case, investigate
                     |
           chains.py — one normalised transfer row for every chain:
           {from, to, value, timestamp, hash, symbol, contract?, memo?, kind?, internal?}
              |                     |                       |
         store.py (SQLite)    fetchers/* (one per API)   labels/* (who an address is)
                                    |
                              fetchers/http.py — cache, per-host throttle, 429 backoff
                              (etherscan.py keeps its own cache and throttle)
```

- **Analysis modules talk to `chains.py`, not to fetchers.** A new chain is added
  in `chains.py` and a new fetcher; the analysis code then works on it unchanged.
  `bridges.py`, `funder.py` and `trace.py` still import `fetchers.etherscan`
  directly (EVM only); new code should not.
- **Native coins and tokens are never mixed.** A caller asks for one asset at a
  time (`asset=None` for the native coin, a registry entry from `assets.py`, or
  `{"contract": None, "symbol": "*"}` for every token).
- **Output modules render data and do not fetch:** `render.py` (terminal),
  `report.py` (HTML/Markdown/JSON case file), `evidence.py` (HTML/Markdown/JSON/PDF
  evidence pack), `export.py` (GEXF/GraphML/CSV graph), `analysis.export_csv`
  (victim list CSV).

## Chains and their sources

| Chain | Fetcher | Host | Key |
|---|---|---|---|
| eth, bsc, polygon, arbitrum, optimism, base | `etherscan.py` | api.etherscan.io (v2, `chainid`) | `ETHERSCAN_API_KEY`, required; bsc/optimism/base need a paid plan |
| btc, ltc | `bitcoin.py` (Esplora) | mempool.space, litecoinspace.org | none |
| doge | `bitcoin.py` (BlockCypher) | api.blockcypher.com | none, ~100 calls/hour |
| tron | `tron.py` | api.trongrid.io | `TRONGRID_API_KEY`, optional |
| sol | `solana.py` | api.mainnet-beta.solana.com or `CHAINRECON_SOLANA_RPC` | none |
| ton | `ton.py` | toncenter.com | `TONCENTER_API_KEY`, optional |

Other hosts: api.coingecko.com (prices), tonapi.io and apilist.tronscanapi.com
(explorer tags; Tronscan only with `TRONSCAN_API_KEY`), ethereum-rpc.publicnode.com
or `CHAINRECON_ETH_RPC` (stablecoin freeze checks), raw.githubusercontent.com
(ScamSniffer and OFAC lists, `update-labels` only), www.okx.com / static.okx.com
(`update-labels --okx` only), api.telegram.org (`watch run --telegram` only).

## Local data

Everything lives under `CHAINRECON_HOME`, default `~/.chainrecon/`:

| File | Written by | Holds |
|---|---|---|
| `cache.sqlite` | `fetchers/http.py`, `fetchers/etherscan.py` | raw API responses with a timestamp |
| `transfers.sqlite` | `store.py` | normalised transfers, deduplicated by content; schema versioned by `PRAGMA user_version` |
| `bulk_labels.sqlite` | `labels/bulk.py`, `labels.update()` | OKX proof-of-reserves addresses (`labels`, `sets`); imported lists such as ScamSniffer, OFAC, GraphSense TagPacks, eth-labels, wallet-attribution (upstreams not imported directly) and Ransomwhere, one row per (address, dataset) with provenance (`imported`, `datasets`) |
| `imported_labels.json.migrated` | `labels.migrate()` | the old imported-labels file, renamed after its one-time move into `bulk_labels.sqlite` |
| `tonapi_names.json`, `tronscan_tags.json` | `labels/tonapi.py`, `labels/tronscan.py` | explorer tags, cached for 7 days |
| `watchlist.json` | `watch.py` | watched addresses and their last seen transfer |
| `cases/*.json` | `case.py` | investigation cases (`chainrecon_case` format marker) |

Reports go to `~/chainrecon-reports/` unless `--out` says otherwise.

## Global modes

- `--offline` (`chains.OFFLINE`): answer only from `transfers.sqlite`; never fetch.
- `--fresh` (`chains.FORCE_FRESH`, `http.FRESH`): skip the store and HTTP caches,
  still store what is fetched. `watch` and `case refresh` always read fresh.

## Tests

`selftest.py` is the test suite: offline, no API keys, fetchers replaced by stubs,
`CHAINRECON_HOME` pointed at a temporary folder. Run it with `python selftest.py`.
