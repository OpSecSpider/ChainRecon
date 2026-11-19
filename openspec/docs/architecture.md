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
                                    |                       |
                                    |
                              fetchers/http.py — cache, per-host throttle, 429 backoff
                              (etherscan.py keeps its own cache and throttle)

  heuristics.py — marks inferred links (never labels)
  coinjoin.py — recognises Bitcoin CoinJoin rounds (heuristic: coinjoin)
  deadend.py — recognises Lightning channels and Monero swap locks on Bitcoin
               (heuristics: lightning-channel, xmr-atomic-swap)
  untrusted.py  — per-format escaping of text ChainRecon did not write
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
  (victim list CSV). Every text they did not write themselves (label names,
  upstream URLs, memos, token symbols) goes through `untrusted.py`.

## Labels

`labels/` answers "who is this address". Sources, in the order `labels.attribution()`
picks an exact-match label (design.md decision 2):

1. `labels/known.json` — curated, shipped, each entry with `source` and `source_kind`.
   An entry marked `"disputed"` is shown as "… (disputed)" with type `unknown`, so
   it carries no risk until reviewed.
2. Imported official lists (`source_kind` `official-list`, e.g. OFAC via 0xB10C).
3. Self-published addresses: imported, then OKX proof-of-reserves.
4. Other imported attribution by strength (3 strong … 1 weak), ties by dataset name.

`labels.lookup()` then falls back to partial matches (`partial.json`) and explorer
tags (tonapi, Tronscan). Heuristic rows are stored for `labels why` but never chosen.

- **Importers.** `labels.SOURCES` lists each downloaded dataset with its URL,
  licence, upstream, confidence, strength and kind; `labels.FETCHERS` maps a format
  to its parser. `labels.update()` (`chainrecon update-labels`) downloads each one
  and replaces that dataset in one transaction (`bulk.replace_dataset`); a failed,
  empty or unreadable download keeps the previous copy. Nothing is shipped; datasets
  derived from Etherscan name tags are imported only with `--etherscan-derived`.
- **Provenance.** Every imported row keeps dataset, upstream, licence, imported and
  `lastmod` dates, confidence, strength and kind. `labels/audit.py`: `evidence()` lists
  every source for an address (`labels why`), `provenance()` adds the label actually
  shown; `report.py` and `evidence.py` print it ("Where each label comes from").
- **Sanctions.** `sanctioned` comes only from the current official list. Another
  dataset's sanctions tag is kept as a claim (`imported.sanction`) and shown as
  "listed by OFAC per …; not on the current list" (`bulk.sanctions_notes`).
- **Heuristics.** `heuristics.py` names the inference methods (off-ramp forwarding,
  bridge timing, first funder, gas funding, common input, coinjoin, lightning-channel,
  xmr-atomic-swap). Results of `offramp`,
  `funder`, `gascluster` and `bridges` carry `kind = "heuristic"` and `method`; they
  are worded "probably" / "likely" and never written to the label database.
- **Local hide list.** `labels hide` writes `hidden_labels.json`; hidden imported
  rows are skipped by lookups, risk and sanctions notes, and survive `update-labels`.
- **Stablecoin blacklists.** A freeze is a fact, never a label. `update-labels`
  keeps wallet-attribution's `tether-blacklist` / `circle-blacklist` parts (the
  issuers' current lists rebuilt from contract events: USDT on Ethereum and Tron,
  USDC on Ethereum) in the `freezes` table of `bulk_labels.sqlite`, one row per
  (address, chain, issuer, dataset), replaced together with that dataset
  (`bulk.freezes`). GraphSense `black_list` tags are historical and skipped.
  `freeze.py` reads the contracts live for the subject; `freeze.combine` puts the
  stored snapshot beside it (confirmed, history "not frozen now", or snapshot "not
  checked live: <reason>"). Shown by `labels why`, case files ("Stablecoin
  blacklists", JSON `freeze_facts` and `label_evidence[…].freezes`) and
  `investigate`. Neither the live freeze nor a stored fact adds risk (`assess`
  "frozen by issuer" has weight 0); a hidden dataset's facts are not shown.

- **CoinJoin on Bitcoin.** `coinjoin.detect(tx)` applies the published Dumplings
  rules (Whirlpool, Wasabi 1.x, Wasabi 2.x: confidence `high`; generic
  equal-output / JoinMarket-like: `medium`) to every Bitcoin transaction
  `bitcoin.transfers` reads (not Litecoin or Dogecoin). Transactions crocs-muni
  lists as misdetected (`coinjoin_false.json`, MIT, txid prefixes) are not called
  rounds of that protocol. Rows of a round get `kind = "coinjoin"`, `coinjoin`
  (protocol), `confidence`, `denomination`: like other rows with a `kind` they are
  no payment (`flows`, `analysis`, `assess`, `funder`, `drain`, `offramp`,
  `poisoning`, profile and case-file counterparties, `store.sources_of` /
  `path_exists` skip them) but stay in the store and in `verify`'s totals. `trace`
  ends there with one step per protocol ("CoinJoin (Whirlpool, 0.01 BTC, 2 tx) —
  trail obscured, not followed [heuristic: coinjoin]"), a terminal graph node
  `coinjoin:<protocol>:<address>` (type `coinjoin`, exported as that node kind) and
  a `heuristic` finding with method `coinjoin`, risk 0. `bitcoin.cluster` skips
  rounds and `cli cluster` says how many. No label, no risk, coordinators included.
  Fixtures: `tools/fixtures/coinjoin/` (real rounds and listed false positives,
  Esplora shape), refreshed by hand with `tools/refresh_coinjoin_fixtures.py`.

- **Where a Bitcoin trail leaves the chain.** `bitcoin.transfers` (btc only, not
  Litecoin or Dogecoin) asks `bitcoin.dead_end(address, txs)` once per address and
  puts `deadend` (method) and `deadend_confidence` on every row it returns; `kind`
  stays unset, so flows, balances and exports are unchanged. `deadend.detect` reads
  the witness script an input reveals when it spends the address as P2WSH:
  a sorted 2-of-2 `OP_CHECKMULTISIG` (BOLT 3 funding script) is `lightning-channel`,
  `high` when spent by a commitment transaction (locktime upper byte 0x20, sequence
  upper byte 0x80: force close), else `medium` (cooperative close, or a BIP67 2-of-2
  wallet); `<A> OP_CHECKSIGVERIFY <B> OP_CHECKSIG` (eigenwallet / COMIT
  `c:and_v(v:pk(A),pk_k(B))`) is `xmr-atomic-swap`, `medium` (a refunded swap and
  other two-key protocols look the same). A P2WSH address never spent is checked
  against mempool.space's Lightning index (`bitcoin.lightning_channels`,
  `/api/v1/lightning/channels/txids`, funding txids only, ≤150 per call, cached and
  paced like other mempool.space calls); a listed output is an open channel, `high`.
  Not asked with `--offline`; a failed lookup is a warning in `bitcoin.WARNINGS`,
  never an error. Private (unannounced) open channels and Taproot channels are not
  recognised. `trace` (both directions, offline too, never at the root) reads the
  mark with `deadend.of(address, chain)` from the same rows and ends there with one
  step ("Lightning channel (confidence high) — payments inside the channel are
  off-chain; trail ends here [heuristic: lightning-channel]"), a terminal graph node
  that keeps its address id (`deadend`, `confidence`, `kind: heuristic`, `txids`;
  coloured by method in the web UI and exports) and a `heuristic` finding with
  funding and closing txids, risk 0. Case files (MD/HTML/JSON) show them under
  "Where the trail leaves the chain", `investigate` in its headline. No label, no
  risk. Fixtures: `tools/fixtures/deadend/` (real force and cooperative closes,
  2-of-3 and unsorted 2-of-2 spends; the swap case is synthetic, no public swap txid
  could be confirmed), refreshed by hand with `tools/refresh_deadend_fixtures.py`.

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
or `CHAINRECON_ETH_RPC` (stablecoin freeze checks), api.telegram.org
(`watch run --telegram` only).

`update-labels` only downloads; it sends no address. It contacts
raw.githubusercontent.com (ScamSniffer, OFAC/0xB10C, eth-labels, wallet-attribution),
github.com and its redirect codeload.github.com (GraphSense TagPacks zip),
zenodo.org (Ransomwhere), and www.okx.com / static.okx.com (`--okx` only).

## Local data

Everything lives under `CHAINRECON_HOME`, default `~/.chainrecon/`:

| File | Written by | Holds |
|---|---|---|
| `cache.sqlite` | `fetchers/http.py`, `fetchers/etherscan.py` | raw API responses with a timestamp |
| `transfers.sqlite` | `store.py` | normalised transfers, deduplicated by content; schema versioned by `PRAGMA user_version` (8: CoinJoin columns; 9: `deadends` table, one Lightning / swap mark per Bitcoin address; at each of these steps Bitcoin rows stored before are dropped and read again once) |
| `bulk_labels.sqlite` | `labels/bulk.py`, `labels.update()` | OKX proof-of-reserves addresses (`labels`, `sets`); imported lists such as ScamSniffer, OFAC, GraphSense TagPacks, eth-labels, wallet-attribution (upstreams not imported directly) and Ransomwhere, one row per (address, dataset) with provenance (`imported`, `datasets`) |
| `hidden_labels.json` | `labels/bulk.py` (`labels hide`) | imported labels the user hid on this machine, by address and dataset (`*` = all) |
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
`CHAINRECON_HOME` pointed at a temporary folder. Run it with `python selftest.py`
(install `.[web,pdf,labels]` first: the PDF and TagPack sections need the extras).
A new label source with a live URL needs a stub in every section that runs
`labels.update()`, so the suite never downloads.
