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
  patterns.py — flow patterns over transfer rows: fan-out, fan-in, gather-scatter,
                scatter-gather, cycle, bipartite, stack (heuristic: the pattern's name)
  cluster.py — transitive common-input clusters on UTXO chains, stored in
               transfers.sqlite and grown across runs (heuristic: common-input)
  mixers.py — custodial mixers (Blender.io, Sinbad, ChipMixer, Bitcoin Fog): the
              curated records in labels/entities.json (`mixer` block), their seeds
              (official-list holders, cited known.json entries), `mixers grow` and
              the mixer-cluster lead of a member (heuristic: mixer-cluster)
  tornado.py — Tornado Cash ETH pools on Ethereum: the pool and router catalogue,
               `tornado sync` (pool events and depositors from Etherscan into
               transfers.sqlite) and `tornado link` (candidate pairings from the
               local table; heuristic: tornado-*)
  hacks.py — the curated hack-incident catalogue (labels/hacks.json): load and
             validate, cited addresses (the record's blocks, known.json `incident`)
             and name links from imported hack labels, read per call; incidents
             in `hacks list/show`, `labels why`, cases and reference cases
             (context only) and `le_rows()`: law-enforcement and court
             address blocks as built-in `hacks-le` rows (label and risk)
  deadend.py — recognises Lightning channels and Monero swap locks on Bitcoin
               (heuristics: lightning-channel, xmr-atomic-swap)
  untrusted.py  — per-format escaping of text ChainRecon did not write
  steptrace.py  — transfer keys, direction, counterparty groups and panel-only
                  noise for GET /api/transfers (step-by-step tracing in the page);
                  step-graph caps (LIMITS) and the Python check of a saved
                  investigation file (check_investigation, drawn); groups of
                  drawn addresses (group_graph) and a saved graph in the
                  exporters' shape (to_graph)
  graphfacts.py — label, entity, risk and stored cluster of drawn addresses from
                  local databases only (GET /api/graph-facts, exports, case export)
  casefile.py   — `case export`: a case's addresses, notes and step graphs as
                  JSON + HTML (+ PDF), or one step graph as GraphML/GEXF/CSV
```

- **Analysis modules talk to `chains.py`, not to fetchers.** A new chain is added
  in `chains.py` and a new fetcher; the analysis code then works on it unchanged.
  `bridges.py`, `funder.py` and `trace.py` still import `fetchers.etherscan`
  directly (EVM only); new code should not.
- **Native coins and tokens are never mixed.** A caller asks for one asset at a
  time (`asset=None` for the native coin, a registry entry from `assets.py`, or
  `{"contract": None, "symbol": "*"}` for every token).
- **Step-by-step tracing** (`add-step-trace-ui`). `GET /api/transfers` (parameters
  `address`, `chain`, `asset`, `pages` as `/api/trace`, plus `page`, `per_page` 1–200,
  `view` `chronology` | `counterparty`, `direction` `both` | `in` | `out`,
  `counterparty`, `noise` `hide` | `show`, `sort` — rows `newest` | `oldest` | `amount_desc` |
  `amount_asc` | `usd_desc` | `usd_asc`, groups `count` | `total` | `usd` | `last`, each with
  `_asc` (add-transfers-sorting: the whole listing is sorted before paging, amounts of different
  symbols are never compared, `usd` per row and group at today's price from `prices`, cached,
  offline from the cache only; `usd` `today` | `historical` — add-historical-usd: `historical`
  adds `usd_at` and `usd_at_approx` per row, the sum of known rows per group, and USD orders
  use it, unknown last; day prices from `prices.day_prices`, answer field `hist_note`);
  400 on a bad value before any read, same-origin
  checks as the other routes) reads `chains.transfers(limit=1000)` under
  `chains.pages_cap(pages)` and hands the rows to `steptrace.listing`: each row gets a
  key `<hash>:<from>:<to>:<contract or ''>:<n>` (CoinJoin `coinjoin:<hash>:<n>`), its
  direction and counterparty; rows classed `fake_token`, `lookalike` or `dust` are hidden
  and counted in `hidden` unless `noise=show`. The classification is read only by the
  panel, never by the graph, exports, `/api/trace` or case files. The graph itself lives
  in the page as a journal of steps (seed + chosen rows, an auto trace as step 0) and is
  redrawn from it, so *Undo* is exact; the server keeps no step state.
  *Save investigation* downloads `chainrecon-steps_<chain>_<seed[:12]>.json`
  (`{"chainrecon_steps": 2, chain, asset, seed, fanout, saved, steps, notes}`; a step is
  `{address, keys, edges}`, `{expand, addresses}` or the auto trace `{auto, address,
  graph}`; format-1 files without `fanout` and expand steps still open); *Open* reads it
  in the browser with no request, checks its shape and caps and refuses it whole
  otherwise, and draws its text through `esc`/`safeUrl` like chain data.
- **Axelar legs on the page** (`add-axelar-step-trace`). `steptrace.annotate` gives a
  row with an Axelar counterparty `axelar` = `axelar.row_info(chain, address, tx)`
  (`state` found/none/unread, leg and Axelarscan lines, `follow` entries
  `{chain, address, direction, source}`), from `axelar_links` / `axelarscan_messages`
  only. `GET /api/axelar?address&chain&tx` (xrp/xrplevm; 400 before any read unless
  the hash is in `store.load` of the address with an Axelar counterparty) runs
  `row_info(lookup=True)`: `leg_for` (one read) and `scan` (≤3 Axelarscan requests),
  stored as in the CLI. `axelar.edge_lines` is the CLI edge's groups as data;
  `trace._axelar_lines` prints it and `build_graph` puts `axelar: [{lines, follow}]`
  on edges inside `axelar.stored_only()` (no read, unread legs named), so `/api/trace`
  stays fast. `before_request` resets the `axelar` and `thorchain` caps per API
  request. Continue links are `/?address&chain&direction&mode=step` (filled in, not
  started); saved investigation files drop `axelar`.
- **Overview flows and direct exposure** (`add-panel-overview-flows`). `exposure.flows`
  puts `flows` in `/api/profile` (in/out count, total, USD; rows judged by
  `steptrace.classify`: fakes, lookalikes, self-transfers and CoinJoin left out, dust
  kept and counted; tokens from `store.load(contract="*")` only, priced by
  `prices.token_prices(asking=False)` — stablecoins and cached prices, no request).
  `GET /api/exposure?address&chain` (address checked first; the same `chains.transfers`
  rows) returns `exposure.group`: per direction, groups by `exposure.CATEGORIES`
  (sanctioned → scam → mixer → exchange → bridge → mining → service → unknown → none)
  with value, USD, transfers, counterparties and the top 10; on UTXO chains an
  unlabelled counterparty takes the category of its stored common-input cluster's
  mixer or closest labelled member (`via: "cluster"`, store only). The page draws the
  ring in SVG by hand (`ringSvg`), every text through `esc`. The side panel's width
  (300 px – 60% of the window) is kept in `localStorage` as `chainrecon.sideWidth`.
- **Indirect exposure** (`add-indirect-exposure`). `exposure.indirect` starts from the
  address's rows judged `unknown` (one start per counterparty and direction, earliest
  time for sent, latest for received) and walks a max-heap by share: each
  intermediary's history comes from `exposure.read_history` (`chains.transfers`, store
  first; offline and not stored → `Offline`, which spends no read), its window is its
  outgoing rows at/after (sent) or incoming rows at/before (received) the time, and the
  share is spread pro rata by native value (more in than seen → `not_seen`). Rows are
  judged by `_row_judge` (labels, stored clusters, coinbase → mining, IBC → bridge,
  CoinJoin → mixer); `unknown` is queued again with the path extended. Stops: `hops`,
  `small` (< `SMALL` of the base), `loop`, `reads` (`CHAINRECON_EXPOSURE_READS`, default
  25), `busy` (≥ `BUSY` rows or a cut read), `error`. Per reached counterparty, shares
  are summed per path and the path with the largest total is returned with `paths`.
  `exposure.answer` builds what `/api/exposure` (`indirect=1&hops=1–3`, hops checked
  before any read) and `chainrecon exposure --json` return; the page draws the inner
  ring with `ringInner` under the Unlabelled segment.
- **Summary nodes and case graphs** (`add-graph-summaries`, phase-4 item 4.7). The page
  decides summaries each time it draws the journal (`journalGraph`/`drawnSet`;
  `steptrace.drawn` is the same rule in Python): per step, direction and symbol, the
  `fanout` largest new counterparties are drawn and the rest are one summary node,
  expanded on click by an `{expand, addresses}` step. `/api/trace` puts `others`
  (`count`, `value`, `tx`, `usd`) on each followed node from the ranking `chains.flows`
  already made (`rest=True`); the page draws it as "+N more recipients" and *Load them*
  is one `/api/transfers` counterparty request. The terminal tree, exports and reference
  cases do not read `others`. `GET /api/limits` gives the caps `serve` was started with.
  `chainrecon case add-graph NAME FILE` checks a saved file with
  `steptrace.check_investigation` and keeps it in the case under `graphs`;
  `GET /api/cases` and `GET /api/case-graph?case=NAME&n=N` serve them read-only (plain
  case names only, the stored graph checked again before it is sent).
- **Entities, clusters and groups on the graph** (`add-graph-groups`, phase-4 item 4.7
  part 2). `GET /api/graph-facts?chain=C&addresses=…` gives each drawn address's label,
  entity, risk and stored common-input cluster from the label database and
  `transfers.sqlite` (`graphfacts.py`; never a fetch, the same under `--offline`). The
  page asks for addresses it draws and has no facts for, 100 a request, and keeps them in
  memory until reload; tooltips show entity and cluster. *Group by entity / cluster* draws
  two or more drawn addresses (not the seed, not summaries) sharing an entity from their
  shown label's source, or a stored cluster, as one node (`groupGraph`;
  `steptrace.group_graph` is the same rule): arrows are joined per other end and symbol,
  arrows inside a group are counted, not drawn; *Ungroup* splits one group. Facts, groups
  and the mode are never in the journal or a saved file (format stays 2), and caps are
  counted on the ungrouped graph. `chainrecon case export NAME` (`casefile.py`) writes the
  case's addresses, notes and step graphs (`steptrace.to_graph`, drawn as a static SVG)
  as JSON + HTML, plus a PDF with the `pdf` extra; `--format graphml|gexf|csv --graph N`
  writes one step graph through `export.py`. Every export gains `entity_id`,
  `entity_name`, `cluster_id`, `cluster_confidence`, `risk`, `risk_categories` and the
  left-out counterparties as `summary` nodes; CSV appends its new columns.
- **Output modules render data and do not fetch:** `render.py` (terminal),
  `report.py` (HTML/Markdown/JSON case file), `evidence.py` (HTML/Markdown/JSON/PDF
  evidence pack), `casefile.py` (JSON/HTML/PDF case export, reads local data only),
  `export.py` (GEXF/GraphML/CSV graph), `analysis.export_csv`
  (victim list CSV). Every text they did not write themselves (label names,
  upstream URLs, memos, token symbols) goes through `untrusted.py`.

## Labels

`labels/` answers "who is this address". Sources, in the order `labels.attribution()`
picks an exact-match label (design.md decision 2):

1. `labels/known.json` — curated, shipped, each entry with `source` and `source_kind`.
   An entry marked `"disputed"` is shown as "… (disputed)" with type `unknown`, so
   it carries no risk until reviewed.
2. Imported official lists (`source_kind` `official-list`, e.g. OFAC via 0xB10C),
   and the built-in `hacks-le` rows (law-enforcement address blocks of
   `hacks.json`, after the FBI Lazarus list in `LIST_ORDER`).
3. Self-published addresses: imported, then OKX proof-of-reserves (`bulk.OKX_NETWORKS`
   maps each OKX network name one by one, e.g. `ETH_LINEA`, `DOGE`, `LTC`; rows on other
   networks are counted in the import summary, never named).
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
  xmr-atomic-swap, and the seven flow patterns). Results of `offramp`,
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
- **Entities** (`add-entity-model`, phase-4 item 4.5). Address → service → entity:
  the service is the shown label's type and category, the entity is a record
  (FollowTheMoney `Organization`). Records come from the GraphSense ActorPack inside
  the TagPacks archive `update-labels` already downloads (`entities` and
  `entity_aliases` in `bulk_labels.sqlite`, replaced with the `graphsense-tagpacks`
  dataset, kept when the pack cannot be read) and from the shipped
  `labels/entities.json` (ids `cr:…`, `same_as` older GraphSense ids: `cr:htx` =
  `huobi`, `cr:mexc` = `mxc`). `labels.attribution()` adds `entity: {id, name, how}`
  from the shown label's own source: a `known.json` entry's `entity` (`curated`), an
  exchange set's `sets.entity` (`set`), an imported row's `actor` (`actor tag`), or a
  wallet-attribution `entity_name` matched exactly to one record (`name match`,
  `labels.match_entity_name`, redone after every import of either dataset). Disputed,
  heuristic and hidden rows give none; an entity never adds a label or risk.
  `labels.company(label, address)` names the entity in contact lines;
  `labels/entities.py` serves `labels entity QUERY` and `GET /api/entity` (local data
  only; addresses counted in SQL, at most `--limit` 1–1000 listed). No host, key or
  dependency is added.
- **Sanctions lists from OpenSanctions** (`add-opensanctions`, phase-4 item 4.3).
  `labels/opensanctions.py`, run by `update-labels --opensanctions` only. Six source
  datasets (`us_ofac_sdn`, `gb_fcdo_sanctions`, `fr_tresor_gels_avoir`,
  `jp_mof_sanctions`, `il_mod_crypto`, `us_fbi_lazarus_crypto`) become datasets
  `os-<source>`; each source's `version` (`datasets.version`) is checked first and its
  `entities.ftm.json` downloaded only when it changed, streamed to
  `~/.chainrecon/opensanctions-<source>.tmp` (200 MB cap, deleted after) and read in
  two passes (wallets, then their holders and `Sanction` entities). Wallets without
  an address, on untraced chains, with only expired orders, or invalid are counted
  and skipped. The five government lists give `sanctioned`, the FBI list
  `scam`/`hack`; all are `official-list`, strength 3. Each list's view of a holder is
  kept in `sanction_holders`; the `entities` rows `os:<OpenSanctions id>` (dataset
  `opensanctions`, with FtM `schema`, `topics`, `sanctions`) are rebuilt from it, so
  Garantex on three lists is one record. Only name, aliases, countries, website,
  topics and sanctions are kept. `bulk.sanctioned_by()` names every current list for
  the label object (`sanctioned_by`, `sanctioned_as`); `bulk.LIST_ORDER` orders the
  lists and breaks ties for the shown row. Licence CC BY-NC 4.0, cited per publisher
  in the provenance note.

- **ICIJ Offshore Leaks name matches** (`add-icij-offshore-leaks`, phase-4 item
  4.23). `labels/icij.py`. `update-labels --icij` downloads ICIJ's CSV archive
  (offshoreleaks-data.icij.org, ~73 MB, conditional GET with the stored
  `Last-Modified`; 200 MB cap; checked for the four node files and their columns,
  1 GB per member) into `~/.chainrecon/icij/full-oldb.zip`. The names of every
  entity (GraphSense, curated, OpenSanctions; name and aliases, not hosts) are
  compared with the names of ICIJ entities, others, intermediaries and officers,
  streamed row by row: exact equality after normalising case, accents, punctuation
  and trailing legal forms; generic words and forms under 4 characters never match;
  `Person` records only against officers and intermediaries, two words at least,
  "LAST, FIRST" also read as "FIRST LAST". Postal addresses and relationships are
  never read. Only matches are stored (`offshore_leaks`, at most 100 per entity in
  archive order; full counts in `offshore_leaks_counts`; dataset row
  `icij-offshore-leaks` with the build date as version). Every `update-labels`
  re-matches from the stored archive without network (about 8 s), so matches follow
  the current entities. `--icij --drop` deletes archive and matches. Shown only in
  `labels entity` / `GET /api/entity` (`offshoreLeaks`, 20 matches, node page built
  from the numeric id) and as a count in `labels why`; a match never gives a label,
  type or risk. Licence ODbL (database) and CC BY-SA (contents), ICIJ cited.

- **BitcoinHeist ransomware addresses** (`add-bitcoinheist-and-mining-pools`,
  phase-4 item 4.10). `labels/bitcoinheist.py`. `update-labels --bitcoinheist`
  downloads UCI dataset 526 (archive.ics.uci.edu, 116 MB zip; 300 MB cap, same-host
  redirects; checked for `BitcoinHeistData.csv`, its header and 1 GB uncompressed)
  to `~/.chainrecon/bitcoinheist.zip.part`, streams it keeping only rows whose
  `label` is a ransomware family, and deletes the file. One weak label per address
  in dataset `bitcoinheist` (`Ransomware: <Family>`, the Montreal, Princeton or
  Padua study as upstream, last date seen as `lastmod`; at most 100,000 addresses,
  20,849 on 2026-11-29). The data is frozen and UCI sends no `Last-Modified` or
  `ETag`, so it is not in `SOURCES`: a plain `update-labels` neither downloads nor
  replaces it; `--bitcoinheist --drop` removes it. Risk comes from the `ransomware`
  category rule. Licence CC BY 4.0.

- **Mining pools and block rewards** (`add-bitcoinheist-and-mining-pools`, 4.10).
  mempool's `pools-v2.json` (raw.githubusercontent.com, 36 KB, MIT) is a `SOURCES`
  entry: pool payout addresses become weak `miner` labels (dataset
  `mempool-mining-pools`; an address under two pools gets none) and the pools'
  names, links, coinbase tags and addresses go to `mining_pools`, replaced with the
  dataset. `fetchers/bitcoin.transfers` turns a coinbase transaction paying the
  address into one row `from` `coinbase`, `kind` `coinbase`, with `pool`: the pool
  whose tag occurs in the coinbase script (literal, case-insensitive; tags are never
  compiled as patterns), else the pool whose payout address it pays, else empty.
  `transfers.pool` stores it (store v19 re-reads Bitcoin histories).
  `add-utxo-block-rewards`: the same row on ltc, doge and bch; `_bc_in` marks
  BlockCypher's coinbase input (`output_index` -1) as `is_coinbase`, and
  `coinbase_pool(tx, pools, chain)` matches payout addresses on Bitcoin only (the
  list's addresses are Bitcoin's). Store v22 re-reads ltc, bch and doge histories.
  `heuristics.is_payment` (not `coinjoin`, not `coinbase`) keeps block rewards out
  of every counterparty view; `funder.funding_chain` ends at a block reward
  ("newly mined coins"); `verify` counts them as received.
- Inputs and outputs without an address (spec script-outputs): `_in_pairs` /
  `_out_pairs` yield `script:<type>` (`p2pk`, `multisig`, `op_return`, `nonstandard`)
  for a valued entry with no address. The type comes from Esplora's `scriptpubkey_type`,
  from Haskoin's `pkscript` (`_script_type`) or from BlockCypher's `script_type`
  (BlockCypher names a P2PK key by its derived address, which is kept). `transfers()`
  takes shares and the fee over every input and output, and its rows to or from a
  sentinel carry `kind` `script` and `script_type` (`heuristics.NOT_PAYMENTS`).
  Clusters and pool matching pass `scripts=False`. The store keeps no extra column:
  the type is read back from the party. Store v21 re-reads btc, ltc, bch and doge
  histories.

- **Free-tier EVM chains** (`add-free-evm-chains`, phase-4 item 4.9). Linea
  59144, Mantle 5000, Sonic 146, Unichain 130, Celo 42220 in `config.CHAINS`;
  `addresses.validate` and `hacks.ADDRESS_CHAINS` take EVM names from there, and
  a selftest fails when an EVM chain lacks a symbol, explorer, dust level or
  price id. Etherscan's "Community Free API Limit reached. Resets …" is an
  `EtherscanError` naming the chain and the reset (or, when that time has
  passed, "spent again since its reset"), never retried or cached
  (`config.SHARED_QUOTA_CHAINS` only labels `chains`). On Celo
  (`chains.NATIVE_TOKEN`) native history is txlist + txlistinternal + tokentx of
  the CELO contract, a token row kept only when no native row has the same hash,
  sender, receiver and amount; the all-token history leaves the contract out.
  Polygon joins `NATIVE_TOKEN` with the POL system contract 0x…1010
  (`fix-native-token-double-row`): its token rows are `transfer()` calls on the
  contract, which txlist and txlistinternal show as two halves through it;
  `_add_native_token` drops a normal or internal row of the same hash and amount
  that goes sender → contract or contract → receiver and keeps the token row.
  `chains.COIN_CONTRACT` (every `NATIVE_TOKEN` entry plus Abstract's L2BaseToken
  0x…800a) is what the all-token history leaves out, read or stored
  (`_without_coin`); Abstract is not read as native through the token list (its
  events only repeat native moves plus bootloader fee refunds, and the list times
  out on busy addresses).
  Unbounded Etherscan lists ask up to block 9,999,999,999 (`etherscan.OPEN_END`):
  the old 99,999,999 hid every Mantle row past block 100M.

- **Avalanche C-Chain** (`add-avalanche-chain`, 4.9). Etherscan V2 serves 43114
  on paid plans only, so `config.KEYLESS_EVM_APIS` (was `ROUTESCAN_CHAINS`) sends
  `avalanche` to Routescan's keyless Etherscan-compatible API: `etherscan._call` hands
  it to `_keyless` (same params, no `chainid`, no key, a 0.5 s clock per host URL,
  same `{chain}:` cache key). Everything above `_call` (paging, 10,000-row window, stores, logs) is
  shared. 429 is retried honouring `Retry-After`; an answer naming a daily limit
  is raised at once and never cached. Dust 0.5 AVAX; `spam._NATIVE` calls a
  token named AVAX a counterfeit. Binance PoR code AVAXC maps here (35 of 35
  listed addresses have C-Chain history, 2026-12-01); eth-labels 43114, OKX
  AVAXC, wallet-attribution `avalanche`. Gnosis (100) has no keyless source
  (gnosis.blockscout.com now redirects to gnosisscan.io); it is read from
  api.blockscout.com with `BLOCKSCOUT_API_KEY` (`add-blockscout-fallback`).

- **XRPL EVM** (`add-xrpl-evm-axelar`). Chainid 1440000 is on neither Etherscan V2
  nor Routescan; `config.KEYLESS_EVM_APIS["xrplevm"]` sends it to the chain's own
  Blockscout explorer (`explorer.xrplevm.org/api`, Etherscan params, no key, 0.25 s
  apart, ~300 calls/min per IP). 429 waits `Retry-After` or Blockscout's
  `x-ratelimit-reset` (ms, ≤ 60 s); Blockscout status `"2"` (internal transactions
  not indexed yet) is an error, never cached; a daily-limit text counts only for a
  host with a `daily` allowance. Blockscout has no `proxy` module, so
  `etherscan.get_tx` uses `transaction gettxinfo` there (`blockscout: True`) and
  `proxy eth_getTransactionByHash` elsewhere, cached 30 days. The explorer's balance
  misses moves on the chain's Cosmos side (IBC, bank sends), so `get_balance` asks
  `balance_rpc` (rpc.xrplevm.org `eth_getBalance`, not cached).

- **XRPL EVM's Cosmos side** (`add-xrpl-evm-cosmos-side`). `fetchers/cosmos.py` asks
  `KEYLESS_EVM_APIS["xrplevm"]["cosmos"]["rest"]` (cosmos-api.xrplevm.org, chain-registry
  REST, keyless, 0.5 s apart through `http.request_json`) for
  `/cosmos/tx/v1beta1/txs?query=message.sender='ethm1…'` and `transfer.recipient=…`
  (`limit=100`, `page`, `ORDER_BY_DESC`, to `total`, stop at a stored hash, 10 pages a
  query), channel client states, transfer channels and denom traces (HTTP cache 30
  days); errors name the host and are not cached. `ibc.parse` turns one transaction
  into rows for one account by its events (grouped by `msg_index`): the ante
  `transfer` to the fee collector (SHA-256("fee_collector")[:20]) is a `kind fee`
  row; `ibc_transfer` + `send_packet` an IBC out row to the event's receiver;
  `fungible_token_packet` on `recv_packet` an IBC in row (denom coming home is
  unescrowed, else `ibc/` + SHA-256 of its path); `timeout_packet` /
  `acknowledge_packet` with a `transfer` from the escrow (SHA-256("ics20-1\0transfer/
  channel-N")[:20]) a refund; any other `transfer` touching the account a plain row
  (bank sends). Transactions made only of messages whose type ends in
  `.MsgEthereumTx` (also the older `/ethermint.evm.v1.`) are skipped; in staking,
  distribution and gov messages each `transfer` with the account in a money denom
  (native or `ibc/`, never `poa`) is a row of kind `reward` / `stake` /
  `gov-deposit` by the module account on the other end (`ibc.MODULE_KINDS`, labelled
  as services; kinds in `heuristics.NOT_PAYMENTS`); native undelegations (`unbond`)
  and gov deposits are `pending` (payout without a transaction)
  (`add-xrpl-evm-staking-rows`). Rows carry the Cosmos hash (64 hex, no 0x);
  the IBC details (`ibc`: dir, channel, dst_channel, sequence, chain_id) live in the
  stored transaction. `chains._evm_native` adds the native rows, `_evm_token("*")`
  the IBC denom rows (unpriced: `prices.token_prices` never asks for `ibc/…`).
  `ibc.status` / `status_note` say how the last read went (read, cut, failed,
  offline) and the pending count and amount; `verify` keeps the `ethm1…` note only
  when the read was not complete, the block read was cut or failed, or pending moves
  are left unread (`open_pending`). `trace._ibc_lines` groups legs per
  (direction, chain id, channel, token) with fees and stops there (link findings,
  protocol `ibc`, method `ibc-event`, no follow command); `steptrace.annotate` gives
  IBC and fee rows no counterparty. Escrow labels come from the shipped
  `ibc.CHANNELS` (13 channels, chain ids read 2026-12-03); `addresses.label_key`
  turns an `ethm1…` spelling into 0x.
  Native XRP is also the token 0xEeee…EEeE (`chains.NATIVE_TOKEN`), whose rows appear
  only for bank mints and burns; `axelar.mark_coin_rows` shows a mint inside ITS
  `execute` from ITS and a burn of bridged XRP to ITS (by a send to ITS in the same
  transaction, else one read), others stay from 0x0 with note "minted by the chain".
  Dust 3 XRP; CoinGecko `ripple`, DefiLlama `xrplevm`.

- **More free-tier EVM chains** (`add-more-free-evm-chains`, 4.9). Abstract 2741,
  Berachain 80094, World Chain 480 (`worldchain`), Sei 1329, HyperEVM 999,
  Monad 143, Plasma 9745, Stable 988 (`stable`, gas coin USDT0). Only the EVM
  side is read. Stable joins `chains.NATIVE_TOKEN`; `NATIVE_TOKEN_DECIMALS`
  compares a native move with its token event at the token's precision, cut
  down (Stable 6, Celo 18), since Stable's native values carry 18 decimals and
  the events 6. Binance PoR codes SEIEVM, BERA, WLD, PLASMA, STABLE, HYPE map to
  these chains (every listed address has EVM history there, checked
  2026-11-30).

- **Bitcoin Cash** (`add-bch-chain`, 4.9). `bitcoin.NETWORKS["bch"]` is a third
  `api` kind, `haskoin`: `stats` reads `/address/{a}/balance` (sent = received −
  confirmed − unconfirmed), `raw_txs` reads `/address/{a}/transactions/full` with
  `limit` 100 and growing `offset`, stopping at a short page, the depth asked, or
  Haskoin's offset limit 50,000 (a warning says the history was cut).
  `_from_haskoin` turns a transaction into Esplora's shape (coinbase input marked,
  OP_RETURN data kept as `scriptpubkey_asm` for THORChain memos, unconfirmed time 0),
  so `transfers`, `change`, `co_inputs`, dead ends and the trace are shared code.
  A 5xx answer says Haskoin's public server (its test bench) may be restarting and
  the address is not empty. Addresses: `addresses.bch_cashaddr` (CashAddr codec,
  legacy base58 → CashAddr) gives one lowercase prefixed spelling; `chains.norm_addr`,
  `bitcoin.norm`, the CLI (a wrapper on every command taking `address` and `chain`)
  and the web (`webapp.canon` before each `validate`) apply it, as do `canonical` and
  `label_key` for labels. `render.shorten` drops the prefix in shortened forms.
  Clusters: 25 reads, confidence by the Bitcoin rule; CoinJoins: `cashfusion` and
  `equal-output` (see CoinJoin below). THORChain: `BCH` in its chain map and `UTXO_MEMO_CHAINS`;
  Midgard's unprefixed BCH addresses become CashAddr in `_leg`. Labels: OFAC ticker
  BCH, TagPack/OpenSanctions currency BCH, OKX network BCH, wallet-attribution
  `bitcoin-cash`, Binance PoR BCH (42 of 42 with history, 2026-12-01); `bch` is last
  in the any-chain fallbacks, so a legacy 1… without a currency stays Bitcoin.
  Dust 0.01 BCH; CoinGecko `bitcoin-cash`. CashTokens are not read.

- **XRP Ledger** (`add-xrp-chain`, phase-4 item 4.9). `fetchers/xrpl.py` reads
  `account_info`, `account_lines`, `account_tx` (marker paging), `server_info`
  (reserve) over JSON-RPC from xrplcluster.com, or `CHAINRECON_XRPL_URL` (an
  endpoint variable, redacted in errors). xrplcluster.com meters "units" (2,000 per
  10 s, 10,000 per minute, 500,000 per hour; `account_tx` about 7 per transaction,
  measured 2026-11-29), so there a page is 200 transactions and pages start 9 s
  apart; a spent quota (`tooBusy`, "retry in ~N ms") is waited out up to 90 s,
  twice, and error answers are never cached (cache keys `xrpl-result:…`). Rows are
  built per account from the metadata: what arrived is `delivered_amount`; what a
  sender lost is its own balance change minus the fee; `Payment`, `AccountDelete`,
  `CheckCash`, `EscrowFinish`, `PaymentChannelClaim` make transfers, DEX/AMM
  balance changes make `kind` `dex` rows against `xrpl-dex` (not payments:
  `heuristics.NOT_PAYMENTS`). Issued tokens are `<issuer>.<currency>` (the issuer
  is the side of the trust line that owes). Rows carry `dest_tag`, `source_tag`,
  `partial`, `delivered`, `memo` (store v20) and, for a THORChain memo, `thorchain`
  (`thorchain.MEMO_CHAINS`). `chains.shared_deposit` reads `requireDestinationTag`
  (cached; offline from the cache): such an account stops the trace and the graph,
  and tagged payments into it are listed like TON memos (`exchange_deposits`,
  `memo` "tag N", `dest_tag`, findings' `dest_tags`). `funder` asks the oldest
  transaction (`forward`, one row) and names the account that created the
  AccountRoot; `verify` sums the metadata's XRP changes against the validated
  balance (`consistent` at best) and reports the reserve. Labels keep one spelling
  per account (`addresses.canonical`, `label_key`: an X-address is its classic
  address).

- **Phishing domains** (`add-phishing-domains`, phase-4 item 4.21). Websites, not
  addresses. `labels/domains.py`; `update-labels` downloads MetaMask's
  `eth-phishing-detect` `src/config.json` (raw.githubusercontent.com, about 3.6 MB,
  licence DBAD 1.2, never shipped) and, since `add-scamsniffer-domains`, ScamSniffer's
  `blacklist/domains.json` (same host, about 9 MB, licence GPL-3.0, 7-day delay,
  blocked hosts only) into `phishing_domains` (source, list `block` | `path` |
  `allow` | `fuzzy`, domain) and `phishing_sources` (one row per source: date, count,
  version, tolerance) of `bulk_labels.sqlite`; `domains.SOURCES` / `ORDER` describe
  them. Each source is replaced in its own transaction; one failing never touches
  the other. A ScamSniffer download that is not a JSON array, has fewer than 100,000
  entries or fewer than 90 % hosts keeps its previous copy. It is not a `datasets` row: everything reading
  `datasets` means address lists. A download that fails, is over 50 MB, is not version
  2, has a tolerance outside 0–3 or fewer than 10,000 blocked entries keeps the
  previous copy. `domains.check()` answers offline by MetaMask's rules
  (`@metamask/phishing-controller` `PhishingDetector`): allowlist (host or a parent),
  blocklist (host or a parent), then ChainRecon's own path entries (`sites.google.com/view/…`,
  matched on `host/path` prefixes), then look-alike (the host without its TLD and a
  leading `www.` within the list's tolerance of a fuzzy target without its TLD,
  distance 0 included). A host spelt with look-alike letters (`spam.plain`) is also
  checked in Latin letters; an allowlisted site so spelt is a look-alike. Across
  sources: every list that blocks the host is named (`listed_by`); MetaMask's
  allowlist overrules only MetaMask's blocklist, so a host it allowlists that
  ScamSniffer lists is `disputed` (never token junk, ranked after look-alikes in a
  case). Used by
  `domain check` (≤ 1,000 inputs), `spam.verdict` (a token name's link gets the
  verdict; a blocked domain whose TLD `spam._URL` misses makes the token junk) and
  case files (`domains.case_domains`: notes and address notes, ≤ 200 domains,
  "Domains in notes" in `case show`, HTML, PDF and JSON `domains`). Blocklists stay
  in SQLite and are looked up by primary key (`source, list, domain`) on one
  connection held per process, about 13 µs per lookup; allow, fuzzy and path entries
  (about 2,000) are loaded into sets once. Both lists add about 23 MB to the
  database (owner's, 2026-11-27: 120,762 + 363,131 blocked entries). A verdict never touches a label, a risk score
  or `labels why`; no domain is sent anywhere.

- **Hack incidents** (`add-hacks-catalogue`, phase-4 item 4.15). `labels/hacks.json`
  ships one record per incident, written for ChainRecon from primary sources
  (law-enforcement, court, victim or vendor; `research` may support but never stand
  alone): id `<victim>-<year>`, date (`YYYY`, `YYYY-MM` or `YYYY-MM-DD`), victim,
  chains, how, loss as stated with its URL, attribution with who makes it, sources,
  `checked`, optional aliases (`names`, lower case, two words or more) and `addresses`
  blocks (source URL, role, addresses per chain). `hacks.py` validates every rule at
  load and stops naming the record and field; bech32/base58 checksums are checked
  at load, EIP-55 by selftest (`addresses.keccak256`, pure Python). An address is
  **cited** when a record's block lists it or a `known.json` entry carries
  `"incident"` (an EVM entry without a chain takes the incident's chain when it
  names one); it is **linked by name** when an `imported` row typed `hack`
  (`risk.label_category`) on one of the incident's chains has a normalised name
  starting with an alias of exactly one incident (fits two → ambiguous, linked to
  none; `os-us_fbi_lazarus_crypto` and hidden rows never). Name links are read from
  `bulk_labels.sqlite` per call and never stored. Shown by `hacks list/show`, the
  `incident` line of `labels why` (`audit.evidence` `incidents`), "Incidents touched"
  in `case show` / `case export` (`hacks.touched` over the case's addresses and its
  step graphs' drawn and summarised addresses) and the reference cases' `incident`.
  Name links, `known.json` citations and victim/vendor blocks never add a label,
  change a type or a risk score. **Law-enforcement citations** (`add-incident-address-labels`):
  a block whose `source` is one of the record's `law-enforcement`/`court` sources
  (and not `"labels": false`) gives each address a built-in row of dataset
  `hacks-le` (`hacks.le_rows`, built once, never written to `bulk_labels.sqlite`),
  appended by `bulk.imported_rows` (hide list applies, works without a labels
  database): type `scam`, category `hack`, official tier, name "<incident> hack
  (<date>) — <role up to ;>", the page as source. `risk.official_entries` gives a
  non-hidden row `hack` and, when a law-enforcement source attributes the incident
  to DPRK, `dprk`, whatever label is shown. No hacks list is
  downloaded: DefiLlama's terms (24 June 2025) allow personal non-commercial use
  only and forbid automated access and republishing, its rows cite no sources and
  no addresses; SlowMist Hacked has no API and states no terms.

- **Flow patterns.** `patterns.detect(rows, centres, graph, is_service)` is pure: payment
  rows (no `kind`, no `noise`, a timestamp, a positive value), grouped by symbol.
  Fans: a sliding 24 h window per address with at least 5 distinct counterparties, the
  densest reported; a fan-in followed within 24 h by a fan-out of at least half its
  value is one `gather-scatter`. With `graph=True`: `scatter-gather` (3 recipients of v
  pay one u within 24 h) and time-respecting `cycle` (2–6 addresses, 7 days, a DFS
  bounded at 200,000 steps, then `cut`), `bipartite` (per symbol, each 24 h window's
  (2,2)-core with sender and recipient as separate vertices, components of at least
  3 × 3, addresses on both sides dropped; services removed before pruning) and
  `stack` (two blocks sharing at least 3 middle addresses, the second within 24 h and
  moving at least half the value; replaces the two blocks and the scatter-gathers
  inside it); the block search shares the step budget. `is_service` (label type exchange, mixer,
  bridge, dex, service; THORChain router; Chainflip vault; mixer cluster) keeps
  services out of every pattern, counted. Callers: `profile`/`investigate`/`/api/profile`
  (`of_address` over the history read, noise marked by `steptrace.classify`); `trace`
  and `build_graph` run inside `chains.recording()`, a context variable through which
  `chains.flows` hands back the rows it read, so `of_graph` uses no extra read —
  fans for expanded addresses, graph shapes for rows between drawn nodes; tree block,
  findings (`type` `pattern`, risk 0), graph `patterns` and node `patterns`;
  `casefile.graph_patterns` for stored step graphs (`case patterns`, `case export`).
  Exports add `patterns` (GraphML/GEXF) and `from_patterns`/`to_patterns` (CSV, last).
  The web page keeps them out of saved investigation files.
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
- **CoinJoin on Bitcoin Cash** (add-cashfusion-detection). `detect(tx, chain)`:
  on `bch` first `cashfusion` — at least two inputs and an output of value 0 whose
  script is exactly 39 bytes `6a 04 46555a00 20 <32 bytes>` (Electron Cash's
  `FUSE_ID` and session hash; MIT, format only, `licenses-third-party/electron-cash/`),
  confidence `high`, no denomination — then `equal-output`. Wasabi and Whirlpool are
  `btc` only; `ltc`/`doge` return None. `_from_haskoin` keeps an OP_RETURN's
  `pkscript` as `scriptpubkey`, since the data alone loses the push lengths.
  `transfers`, `co_inputs`, `cluster` and `trace.coinjoin_steps` run on bch as on
  btc; `cluster._confidence` and the cluster note treat bch like btc. Store v24
  re-reads bch rows and drops bch common-input clusters (not seeded ones). Fixture:
  `tools/fixtures/cashfusion/` (raw Haskoin). Store v25 adds `axelar_links (chain,
  tx_hash, address, kind, payload, fetched_at)` `WITHOUT ROWID` — one decoded Axelar
  leg per transaction and traced address as JSON (≤ 4 KB), kind `none` for a
  transaction that is no Axelar transfer; nothing is read again (`add-xrpl-evm-axelar`).
  Store v26 adds `cosmos_txs (chain, address, tx_hash, height, payload, fetched_at)`
  `WITHOUT ROWID` — the parsed rows of one Cosmos transaction for one account (JSON,
  ≤ 20 KB) — and `cosmos_reads (chain, address, state, detail, fetched_at)`; it drops
  the `fetched` records of `xrplevm` so the next read takes the Cosmos side in
  (`add-xrpl-evm-cosmos-side`). Store v27 deletes the `xrplevm` rows of
  `cosmos_txs`, `cosmos_reads`, the Cosmos-side `transfers` (hash without `0x`) and
  `fetched`, so the Cosmos side is read again with reward rows
  (`add-xrpl-evm-staking-rows`). Store v28 adds `cosmos_blocks (chain, address,
  height, payload, fetched_at)` and `cosmos_block_reads (chain, address, state, detail,
  fetched_at)` and drops the `fetched` records of `xrplevm`, so stored addresses get
  their block read (`add-xrpl-evm-block-payouts`).
  Store v29 adds `axelarscan_messages (chain, tx_hash, state, payload, fetched_at)`
  `WITHOUT ROWID` — Axelarscan's record of one Axelar leg's transaction; nothing is
  dropped (`add-axelarscan-legs`).

- **XRPL EVM payouts without a transaction** (`add-xrpl-evm-block-payouts`).
  `fetchers/cosmos.py` asks `KEYLESS_EVM_APIS["xrplevm"]["cosmos"]["rpc"]`
  (cosmos-rpc.xrplevm.org, chain-registry RPC, keyless, 0.5 s apart) for
  `block_search?query="transfer.recipient='ethm1…'"` and `transfer.sender=…`
  (finalize events only, `order_by="desc"`, 100 a page, 5 pages) and
  `block_results?height=H` (`finalize_block_events`; "height N is not available" is
  `BlockUnavailable`, asked 3 times, then left unread). `ibc._read_blocks` searches in
  full on every read and reads only heights not in `cosmos_blocks` (at most 100 per
  address and command); `ibc.parse_block` turns each `transfer` touching the account
  in a money denom into a row, kind by `MODULE_KINDS`, hash `block:<h>` (`#n` for a
  repeat in the block). `ibc.status` carries `blocks` (read, cut, failed, offline);
  `open_pending` hides the pending count once the blocks were read or partly read;
  `chains.tx_url` and the page's `txUrl` link `block:` hashes to
  explorer.xrplevm.org/block/H. Both hosts balance over nodes of different depth, so
  every search (REST and RPC, `cosmos._paged`) probes its total with a one-entry page
  up to 4 times until two totals differ, keeps the largest, and asks a page again
  while it ends short; `account_txs` stops at a stored hash only when the stored
  per-query total (`cosmos_reads.detail.totals`) plus the new entries reach today's
  total, else it reads the query in full.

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

## Risk

`risk.py` (add-risk-engine) answers "why is this address risky": a list of risk
categories beside the label's type, which is left alone (trace decisions, colours
and filters still read the type).

- **Vocabulary.** `risk.WEIGHTS`: sanctions, dprk, terrorism 100; mixer 90;
  ransomware, hack, darknet, scam 85; high-risk-exchange 70. `labels.risk_score()` =
  max(`labels.RISK[type]`, category weights).
- **Where categories come from** (`risk.categories(address, hit, entity_rec)`, called
  by `labels.with_sanctions`, so every label object carries `risk_categories`):
  official rows from `bulk.imported_rows()` whatever label is shown, hidden ones
  included and marked (`program_categories`: `DPRK*` → dprk; SDGT, FTO, UK
  Counter-Terrorism, `os-il_mod_crypto` → terrorism; FBI list → dprk + hack; an
  `os-*` holder the FBI list names → dprk via the `imported_actor` index); the shown
  label's dataset/category/type (`label_category`); the shown label's curated entity
  record when it carries `risk` and `risk_source` in `entities.json`. Nothing else.
- **Screening.** `risk.screening()` reads `datasets`: `ofac-0xb10c` and `os-*` except
  the FBI list; stale after 30 days. In `/api/label`, `/api/profile`, the case-file
  summary and evidence packs.
- **Exposure.** `assess.exposure_signals()` builds counterparty totals from the rows
  `assess` already read (≤1,000, no dust floor, no CoinJoin rows) and looks up every
  counterparty for sanctions/dprk/terrorism; other categories, exchanges and bridges
  from the top `branching` per direction. SQLite reads only, no new cache.

## Chains and their sources

| Chain | Fetcher | Host | Key |
|---|---|---|---|
| avalanche | `etherscan.py` (`config.KEYLESS_EVM_APIS`) | api.routescan.io (`/v2/network/mainnet/evm/43114/etherscan/api`, Etherscan params without `chainid`) | none; 0.5 s apart, 10,000 calls/day per IP; no key is sent |
| xrplevm | `etherscan.py` (`config.KEYLESS_EVM_APIS`) | explorer.xrplevm.org (`/api`, Blockscout, Etherscan params without `chainid`); balance from rpc.xrplevm.org (`eth_getBalance`); Cosmos side from cosmos-api.xrplevm.org (`cosmos.py`: tx search, IBC channels, denom traces); end-block payouts from cosmos-rpc.xrplevm.org (`cosmos.py`: `block_search`, `block_results`) | none; explorer 0.25 s apart, ~300 calls/min per IP; Cosmos REST and RPC 0.5 s apart each; no key is sent |
| eth, bsc, polygon, arbitrum, optimism, base, linea, mantle, sonic, unichain, celo, abstract, berachain, worldchain, sei, hyperevm, monad, plasma, stable | `etherscan.py` | api.etherscan.io (v2, `chainid`) | `ETHERSCAN_API_KEY`, required; bsc/optimism/base need a paid plan; linea/celo share a daily free quota |
| optimism without Etherscan's paid plan | `etherscan.py` (`_blockscout`) | api.blockscout.com (`chain_id=10`) with `BLOCKSCOUT_API_KEY`; else explorer.optimism.io | `BLOCKSCOUT_API_KEY`, optional; keyless ≈10 requests per 30 min |
| gnosis without Etherscan's paid plan | `etherscan.py` (`_blockscout`) | api.blockscout.com (`chain_id=100`) only | `BLOCKSCOUT_API_KEY`, required (no keyless instance); without it and a paid plan the command stops before any request |
| btc, ltc | `bitcoin.py` (Esplora) | mempool.space, litecoinspace.org | none |
| doge | `bitcoin.py` (BlockCypher) | api.blockcypher.com | none, ~100 calls/hour |
| bch | `bitcoin.py` (Haskoin) | api.haskoin.com (`/bch`) or `CHAINRECON_HASKOIN_URL` | none; 0.25 s apart, no published rate (429 retried); 100 full transactions a call, offset ≤ 50,000 |
| tron | `tron.py` | api.trongrid.io | `TRONGRID_API_KEY`, optional |
| sol | `solana.py` | api.mainnet-beta.solana.com or `CHAINRECON_SOLANA_RPC` | none |
| ton | `ton.py` | toncenter.com | `TONCENTER_API_KEY`, optional |
| xrp | `xrpl.py` | xrplcluster.com or `CHAINRECON_XRPL_URL` (JSON-RPC, `api_version` 2) | none; 200 transactions a page 9 s apart on xrplcluster.com (its unit quota), 1,000 on an own server |

Optimism goes to Blockscout when there is no `ETHERSCAN_API_KEY` or Etherscan answers
that the chain needs a paid plan (then for the rest of the run, one stderr line);
any other Etherscan error does not switch. Blockscout answers are cached in
`cache.sqlite` under `blockscout:optimism:…`; an answer saying internal transactions
are not yet indexed (status 2) is not cached and its read is not stored
(add-blockscout-fallback). Gnosis follows the same rules, but only with
`BLOCKSCOUT_API_KEY` (no keyless instance); without the key a free Etherscan key's
paid-plan answer, or no key at all, stops with a message naming both ways.
Base's Blockscout is paid-only and BNB Chain has none.

Other hosts: api.coingecko.com (native coin prices, keyless, 2.5 s apart; only the
coin id is sent) and coins.llama.fi (DefiLlama token prices, keyless, 1.0 s apart,
`{chain}:{contract}` up to 100 per request, at most 2,000 tokens per command; never the
address), both through `fetchers/http.py` with one `cache.sqlite` entry per coin for an
hour and no further request to a service after it failed in the same command;
coins.llama.fi `/batchHistorical` too (add-historical-usd, only for `usd=historical`):
coin keys and UTC midnights, at most 100 coin-day pairs a request and 10 requests a
listing (`CHAINRECON_HIST_PRICE_REQUESTS`, 1–50), newest days first, `searchWidth` 600 s
then once more 6 h wide for the days missed (marked approximate), none after a 429; tonapi.io and apilist.tronscanapi.com
(explorer tags; Tronscan only with `TRONSCAN_API_KEY`), api.chainabuse.com (`labels/chainabuse.py`, add-chainabuse-reports: `GET /v0/reports?address=|domain=` with `CHAINABUSE_KEY` as Basic user, 50 reports a call, only from `chainrecon chainabuse` and `POST /api/chainabuse`; answers and a per-month call count in `~/.chainrecon/chainabuse.sqlite`, the budget checked before every request, no retry; every other reader uses `stored()`; a trusted report gives a strength-1 `community` scam label in `labels.lookup` only when nothing else labels the address, suppressed in `export.prepare`), ethereum-rpc.publicnode.com
or `CHAINRECON_ETH_RPC` (stablecoin freeze checks), api.telegram.org
(`watch run --telegram` only).

THORChain's Midgard (`fetchers/midgard.py`, spec thorchain-swaps): `gateway.liquify.com`
under `/chain/thorchain_midgard/v2` by default, or `CHAINRECON_MIDGARD_URL` (an
endpoint variable, redacted in errors); keyless, 0.5 s apart. During `trace`, `report`,
`investigate` and `crosschain` it receives only the hashes of transactions the chain data
shows as THORChain deposits or payouts (`actions?txid=`), at most 25 per command
(`--max-swaps`, up to 200), and no further request after a failure in the same command.
`chainrecon thorchain ADDRESS` sends that address (`actions?address=`, 50 per page, 4
pages by default, `--pages` up to 20, an hour in `cache.sqlite`). Recognition needs no
request: EVM rows to or from a router in `labels/thorchain_routers.json` (refreshed by the
maintainer tool `tools/refresh_thorchain_routers.py`), and a THORChain memo marked when
the history is read: OP_RETURN on btc, ltc, doge and bch, `Memos` on xrp, the note
(`raw_data.data`) on tron and an `spl-memo` instruction on sol (add-thorchain-tron-solana).
A Tron USDT call makes no TRX row, so its mark is noted by hash (`thorchain.note_mark`, the
`thorchain_marks` table) and the TRC-20 row of that hash finds it. A USDT payout reaches the
receiver only as a TRC-20 row: a row to or from a vault in `labels/thorchain_vaults.json`
(maintainer tool `tools/refresh_thorchain_vaults.py`: THORNode asgard vaults plus signers of
sampled payouts) is read once with TronGrid's `wallet/gettransactionbyid` (the hash only,
within `--max-swaps`, not offline) and its mark — or `none` — stored. `midgard_txid` keeps a
Solana signature as written (Midgard matches base58 case-sensitively); hex is upper-cased.
Store v23 re-reads native tron and all sol rows (they had no memo).

MAYAChain's Midgard (same module, spec mayachain-swaps): `midgard.mayachain.info/v2` by
default (Cloudflare in front, no challenge; Liquify's gateway does not serve it), or
`CHAINRECON_MAYA_MIDGARD_URL` (an endpoint variable); keyless, 0.5 s apart. It receives
the hashes of rows to or from a MAYAChain router (eth, arbitrum, same router file), and a
Bitcoin-like memo hash only after THORChain's Midgard answered that it has no record of
it. A failure stops further requests to that host only. `chainrecon mayachain ADDRESS`
sends that address, like `thorchain ADDRESS`. The maintainer tool reads
`mayanode.mayachain.info` (`--protocol mayachain`); ChainRecon itself never does.

Chainflip's status API (`fetchers/chainflip.py`, `chainflip.py`, spec chainflip-swaps):
`chainflip-swap.chainflip.io` (`/v2/swaps/{id}`, the backend of Chainflip's SDK) by
default, or `CHAINRECON_CHAINFLIP_URL` (an endpoint variable); keyless, behind Cloudflare
with a strict unpublished limit, so requests are spaced `CHAINRECON_CHAINFLIP_PACE`
seconds apart (default 4, at least 1), never retried, and none follows a failure or a
429 in the same command. It receives only hashes of deposits recognised from chain data:
rows to a Chainflip Vault (eth, arbitrum, bsc, tron) or to an address whose already-read
history passes the funds on to a Vault, and Bitcoin vault swaps (OP_RETURN in output 1
starting with version byte `0x01`, marked when the history is read). Never an address:
`chainrecon chainflip` takes a deposit hash, swap id or channel id and refuses an address.
Payouts (rows from a Vault) are never looked up — the API does not know payout hashes.
Vaults are shipped in `labels/chainflip_vaults.json`, refreshed by the maintainer tool
`tools/refresh_chainflip_vaults.py` (status API for one recent BTC payout, then
mempool.space to walk the rotating Bitcoin vault back through each vault's first transaction; the shipped list reaches 2026-09-25, 19 epochs). Each epoch's
vault-swap addresses (`btc-vault-swap`, 56 in the list) are found while a vault's history
is paged: `bc1p` addresses spent in the same transaction as the vault at least twice (a swept
deposit channel is spent with it once), with at least 20
transactions, most of whose incoming transactions are vault swaps (`OP_RETURN` 0x01); `--recheck`
does this for the listed vaults (`add-chainflip-vault-swap-addresses`). The tool asks mempool.space
(or another Esplora host, `--esplora`) at most once per `--mempool-pace` seconds (default 1.5),
waits 30, 60, 90… s after a 429, and keeps each paged address in
`tools/.chainflip_vaults.partial*.json` (git-ignored) so `--resume` goes on after a failure.
ChainRecon never contacts mempool.space for that at runtime beyond ordinary Bitcoin history reads.

Axelarscan (`fetchers/axelarscan.py`, `add-axelarscan-legs`): one POST to
api.axelarscan.io/gmp/searchGMP with `{"txHash": …}` or `{"messageId": …}` only
(never an address), keyless, 0.5 s apart, not cached by `http`. `axelar.record_from`
follows the hub hop (source → `executed` on `axelar` → the hub tx's message whose
`parentMessageID` is the first; arrival → `parentMessageID` → `messageId`), at most 3
requests a leg; `axelar.scan` stores the record in `axelarscan_messages` (arrived,
failed for good; pending, notfound asked again after an hour), caps lookups at 50 per
command apart from the chain-read cap, and keeps a failure unstored. `trace` adds the
record as a line under each leg group and on the link finding (`lines`, `follow`,
`axelarscan`); chain data stays the trace command when the two differ.

Axelar (`axelar.py`, spec axelar-bridge) adds no other host. A transaction is read again
only when the history shows it to or from an address in `labels/axelar.json`
(Gateway, ITS, Gas Service per chain and the XRP Ledger multisig account
rfmS3zqr…Yhw, built by the maintainer tool `tools/refresh_axelar.py` from Axelar's
`axelar-contract-deployments` `mainnet.json`, MIT, pinned commit), or as an XRPL EVM
XRP mint from 0x0: once, from the chain's own history host (`etherscan.get_tx`, or
xrplcluster `tx` for an XRP Ledger history stored before this change — a history read
hands Axelar entries to `axelar.note_xrpl`, which decodes and stores the memos at once),
at most 50 per command (`axelar.reset` per command; the cap counts the mint reads too).
`xrpl_leg` decodes memos (`interchain_transfer` → `out`, other types → `message`, a
payment from Axelar's account → `payout` with `message_id`); `evm_leg` decodes ITS
`interchainTransfer` (0xda081c73) as `out` and ITS `execute` (0x49160658) whose
message is type 4 (from the hub) wrapping type 0 (transfer) to the traced address as
`in`; any other ITS call is `call`. Amounts are coins for XRP's ITS token id, raw units
otherwise. Axelar chain names (`axelarId`) map to ChainRecon chains by chainId; a
receiver is followed only on a read chain and when valid there (32 bytes → base58 on
Solana). `trace._axelar_lines` groups legs per receiver, adds `kind: link` findings
(`axelar-memo`, `axelar-calldata`, `axelar-payload`; protocol `axelar`), and does not
expand the Axelar address.

`tornado sync` uses Etherscan with the same key: `getLogs` for the four Tornado Cash
ETH pools and the three routers' `EncryptedNote` events, `txlist` of the pools, and
`eth_blockNumber`. It sends only those contract addresses, never an address under
investigation, and is the only command that reads pool events from the network.

`update-labels` only downloads; it sends no address. It contacts
raw.githubusercontent.com (ScamSniffer, OFAC/0xB10C, eth-labels, wallet-attribution,
MetaMask eth-phishing-detect's and ScamSniffer's domain lists),
github.com and its redirect codeload.github.com (GraphSense TagPacks zip),
zenodo.org (Ransomwhere), archive.ics.uci.edu (`--bitcoinheist` only: one GET for
the BitcoinHeist zip), www.okx.com / static.okx.com (`--okx` only) and
data.opensanctions.org (`--opensanctions` only: the catalog, six `index.json` files
and, when a source's version changed, its `entities.ftm.json`; plain GETs, an artifact
URL on another host is refused) and offshoreleaks-data.icij.org (`--icij` only: one
GET for the Offshore Leaks archive, conditional once a copy is stored).

## Local data

Everything lives under `CHAINRECON_HOME`, default `~/.chainrecon/`:

| File | Written by | Holds |
|---|---|---|
| `cache.sqlite` | `fetchers/http.py`, `fetchers/etherscan.py`, `prices.py` | raw API responses with a timestamp; `day_prices (coin, day, price, confidence, approx, asked_at)` `WITHOUT ROWID`, one row per coin and UTC day asked (a busy year of one coin is 365 rows) — kept prices are history, so `--fresh` keeps them; a day without a price is asked again after 24 h (add-historical-usd) |
| `transfers.sqlite` | `store.py` | normalised transfers, deduplicated by content; schema versioned by `PRAGMA user_version` (8: CoinJoin columns; 9: `deadends` table, one Lightning / swap mark per Bitcoin address; at each of these steps Bitcoin rows stored before are dropped and read again once; 10: table `fetched` gains `newest_block`, `oldest_block`, `pages`, `cut`, `dust`, `oldest_ts` for EVM native reads, added in place with nothing dropped — records from before have no block info and are read again from scratch when stale; 11: `fetched.calls`; 12: `fetched.newest_ts`, where a stale Tron record is extended from; 14: the Tornado tables are rebuilt from their own rows in a compact layout, then the file is compacted once with `VACUUM` — one stderr line, nothing read again, cursors kept, and ChainRecon versions before it cannot open the store; 15: table `token_meta (chain, contract, name, flagged, seen_at)` `WITHOUT ROWID`, one row per token contract, written by `store.save` (a non-empty name replaces, an empty one never erases; only a flagging source such as TON sets the flag; names cut at 1,000 characters) and left-joined by `store.load`, so stored token rows carry `name` and `flagged` like network rows; on upgrade every token fetch record is made stale with `newest_block`/`newest_ts` cleared, so its next online read starts from the top and fills names — nothing is deleted, `keep-token-names`; 16: tables `thorchain_marks (chain, tx_hash, kind)` — a THORChain deposit, payout or other memo seen in a Bitcoin-like transaction's OP_RETURN when its history was read — and `thorchain_swaps (txid, status, fetched_at, payload)` — Midgard's actions for one inbound or outbound hash (upper-case, no `0x`), at most 64 KB, `success`/`refund`/`failed` kept, `pending` asked again after 10 minutes — both `WITHOUT ROWID` and emptied by `store clear`; 17: `thorchain_swaps.protocol` (`thorchain` or `mayachain`, default `thorchain` for rows stored before); on upgrade native btc/ltc/doge fetch records get `fetched_at` 0, so the next online read marks their memos, and `--offline` says such a history has no marks — `add-thorchain-swaps`; 18: table `chainflip_swaps (deposit_hash, swap_id, state, answer, fetched_at)` `WITHOUT ROWID` — Chainflip's status answer trimmed to the fields shown, under the deposit hash (`0x` on EVM, bare hex elsewhere) or the id asked, at most 64 KB, only `completed`/`refund`/`failed` kept, emptied by `store clear`; Bitcoin vault swaps share `thorchain_marks` under kind `chainflip`; on upgrade native btc fetch records get `fetched_at` 0 so the next online read marks them — `add-chainflip-swaps`; 20: `transfers.dest_tag`, `source_tag`, `partial`, `delivered` for XRP Ledger rows, added in place with nothing dropped — `add-xrp-chain`; 21: btc, ltc, bch and doge rows dropped and read again for rows without an address — `fix-addressless-scripts`; 22: ltc, bch and doge rows dropped and read again for block rewards — `add-utxo-block-rewards`); tables `tornado_events` (key `(chain, tx, log_index)`, no commitment or nullifier hash), `tornado_senders` (`WITHOUT ROWID`), `tornado_sync` for Tornado Cash pool events, created on open and left alone by `store clear` |
| `bulk_labels.sqlite` | `labels/bulk.py`, `labels.update()` | OKX proof-of-reserves addresses (`labels`, `sets`); imported lists such as ScamSniffer, OFAC, GraphSense TagPacks, eth-labels, wallet-attribution (upstreams not imported directly) and Ransomwhere, one row per (address, dataset) with provenance (`imported`, `datasets`); entity records from the GraphSense ActorPack (`entities`, `entity_aliases`); OpenSanctions sanctions lists (`os-*` datasets, `datasets.version`, holders in `sanction_holders` and as `os:` entities, `--opensanctions` only); MetaMask's phishing domain list (`phishing_domains`, `phishing_sources`, written by `labels/domains.py`, about 8 MB); ICIJ Offshore Leaks name matches (`offshore_leaks`, `offshore_leaks_counts`, written by `labels/icij.py`, `--icij` only); BitcoinHeist (`bitcoinheist` dataset, `--bitcoinheist` only); mempool's mining pools (`mining_pools`, with the `mempool-mining-pools` dataset) |
| `icij/full-oldb.zip`, `icij/full-oldb.zip.last-modified` | `labels/icij.py` (`update-labels --icij`) | ICIJ's Offshore Leaks CSV archive as downloaded (~73 MB) and its `Last-Modified`, kept so that matching is redone offline when entities change; removed by `update-labels --icij --drop` |
| `bitcoinheist.zip.part` | `labels/bitcoinheist.py` (`update-labels --bitcoinheist`) | the BitcoinHeist zip while it is read; deleted after every import, whether it succeeded or not |
| `hidden_labels.json` | `labels/bulk.py` (`labels hide`) | imported labels the user hid on this machine, by address and dataset (`*` = all) |
| `imported_labels.json.migrated` | `labels.migrate()` | the old imported-labels file, renamed after its one-time move into `bulk_labels.sqlite` |
| `tonapi_names.json`, `tronscan_tags.json` | `labels/tonapi.py`, `labels/tronscan.py` | explorer tags, cached for 7 days |
| `chainabuse.sqlite` | `labels/chainabuse.py` (`chainabuse`, `POST /api/chainabuse`) | Chainabuse answers as returned (`answers`: query, kind, asked_at, count, reports JSON) and every call made (`calls`: time, HTTP status) for the monthly budget; never the key; kept until `--refresh` or `--forget` |
| `watchlist.json` | `watch.py` | watched addresses and their last seen transfer |
| `cases/*.json` | `case.py` | investigation cases (`chainrecon_case` format marker; optional `graphs`: step graphs added by `case add-graph`, at most 20, each at most 10 MB) |

Reports go to `~/chainrecon-reports/` unless `--out` says otherwise.

## Resource limits

ChainRecon runs on the investigator's laptop and reads chains through rate-limited
public APIs; it is not a full-chain indexer and keeps no node. Every command must
finish in bounded time and memory whatever address it is given: an exchange hot
wallet or a CoinJoin coordinator can touch millions of addresses. Existing commands
already work this way: `trace` has `--depth` and `--branching`, history reads take
`--limit` (1000 by default), `gascluster.cluster` has `max_checks`, `cluster.grow`
has `max_addresses` and `max_reads` (below), and fetched
transfers are kept in `transfers.sqlite` (current for 24 h, `store.DEFAULT_MAX_AGE`).

**THORChain swap lookups** (`add-thorchain-swaps`). One Midgard request per recognised
THORChain transaction, at most 25 per command (`--max-swaps`, 0–200; past it the line
says "not looked up (cap 25 reached; --max-swaps)" and the command ends with the count);
`thorchain ADDRESS` reads 4 pages of 50 by default (`--pages`, up to 20) and says when
more exist. Largest structure in memory: at most 1,000 Midgard actions. Results go to
`thorchain_swaps`; `--offline` reads only that table, `--fresh` asks again. On EVM chains
only an edge into or out of a router reads the transfer rows again (from the store), so no
other edge costs anything; a THORChain vault is never expanded. MAYAChain lookups
(`add-mayachain-swaps`) count toward the same cap, one per transaction even when a memo
hash is asked of both Midgards (at most two requests), and share the table. Chainflip
lookups (`add-chainflip-swaps`) count toward the same cap, at most one request each, 4 s
apart; a trace reads a history again only on an edge into or out of a Vault, or into an
address whose own top flows (read once per trace and reused when it is expanded) include
a Vault, and only while that address is within `--depth`. A Vault or a deposit channel is
never expanded. Results go to `chainflip_swaps`.

**EVM native history pages** (`add-evm-history-paging`). Etherscan returns an
address's newest transactions first, so a burst of dust sent to an address after
the event (address poisoning, airdrop spam) can fill the first page and hide the
transfers that matter. `chains._evm_native` therefore pages `txlist` and
`txlistinternal` back by block cursor (`endblock` = lowest block of the previous
page, boundary rows de-duplicated) while a page came back full and the rows that
count are fewer than `--limit`. A page is at most 1,000 rows (`etherscan.MAX_OFFSET`):
Etherscan returns no more for any `offset` (checked 2026-11-27, `fix-etherscan-page-size`),
so `--limit 2500` reads up to three pages per list. Etherscan can also return a few rows fewer than asked on a page with more below it (998 of 1,000, Binance 14), so a page with at least 90 % of the rows asked counts as full (`etherscan.maybe_full`); only a clearly short page ends a list, at the cost of one more request for a list ending with 900–999 rows. Oldest-first reads (`funder`,
`gascluster`) page forward the same way (`chains._evm_forward`: `sort=asc`,
`startblock` = the highest block of the last page, that block read again whole) until
`--limit` entries, a short page or the cap. A row counts when the address sent it or its value
is at least `spam.dust_threshold(chain)`; every row read, dust included, is still
returned and stored. The page cap is the global `--history-pages` (default 5,
accepted 1–20; web parameter `pages` on `/api/trace` and `/api/report`, 400 outside
1–20), held in `chains.HISTORY_PAGES` (`chains.pages_cap` per web request). Worst
case per address: 2 × pages requests and 2 × pages × min(limit, 1,000) rows in memory. A list
that stops at the cap with a full last page is **cut**: `chains.history_cut()`
returns its record (pages, rows, dust, oldest block and date), and the tree prints
"history cut: read 5 pages (5000 transactions, 4982 of them dust) back to
2025-02-22 — older transfers not read; raise --history-pages", the graph sets
`history_cut` on the node and at the top level (web banner), GEXF/GraphML/CSV carry
a `history_cut` attribute, and case files (MD/HTML/JSON) list it under "History
cut". The record is stored in `fetched` (store version 10): a stale record is
extended incrementally from `newest_block`, `--fresh` re-reads it whole, and
`--offline` gives the stored rows and the same cut note without fetching. Rows
and fetch records are filed under the lowercase address: `chains.transfers` and
`history_cut` lowercase an EVM address first (as `norm_addr` does for TON), so a
checksummed seed is served from the store, read under `--offline` and extended
from its newest block like a lowercase one (`widen-bybit-case-window`; a record
stored under a checksummed key before that is not found and is read once again).

**ERC-20 token history pages** (`add-erc20-history-paging`). Poisoning on token
contracts looks the same: zero-value `transferFrom(victim, lookalike, 0)` calls on
USDT and fake "USDT" tokens fill the newest `tokentx` page. One-token reads
(`trace --asset usdt`) send `contractaddress`, so fake tokens never come back, and
`chains._evm_token` pages `tokentx` back by the same block cursor, through the same
`_evm_list` reader (token row key `(hash, contract, from, to, value)`). A token row
counts when its value is positive, `spam.verdict` does not mark it junk, and either
the address sent it or it is at least `spam.dust_threshold` for that asset (0 for an
unknown token; 1 unit for stablecoins); zero-value and fake-token rows never count,
even with `from` = address. A fake token is one whose folded ticker matches a known
token's symbol but not its contract, or matches the chain's own coin in
`spam._NATIVE` (every `config.CHAINS` chain plus tron, ton, xrp; Polygon POL and
MATIC) from a contract not in `spam._NATIVE_CONTRACTS` (the coin's own contracts:
`chains.NATIVE_TOKEN` for Celo and Stable, Polygon 0x…1010, Optimism and Mantle
0xdead…0000, Abstract 0x…800a; fix-okx-linea-native-spam). All rows are still returned and stored, so poisoning
checks see them. The cap is the same `--history-pages`: per address and asset at
most pages requests and pages × limit rows. A cut token history is reported where a
native one is, in token words and numbers only — "history cut: read 5 pages (5000
token transfers, 4990 of them dust or fake tokens) back to <date> — older transfers
not read; raise --history-pages" — never with a token name or symbol from the chain.
The record is stored under the asset key (contract, or `*` for all tokens) in the
same version-10 columns, with the same incremental, `--fresh` and `--offline`
rules; `chains.history_cut(address, chain, asset_key)` answers it. `token_holdings`
reads through `transfers(asset=*)` (store reuse), and `tokens` prints the cut line
when that read was cut. `token_holdings` is a wrapper over `token_summary`, which
also returns the transfers and distinct tokens read, so an empty `tokens` can tell
"nothing read" from "read, but no positive net in the part read"; on UTXO chains
`tokens` answers without a read (`fix-tokens-empty-message`). `chains.history_record`
gives the record of every read (this process's `_READS`, then the store), cut or not;
`history_cut` and `history_stopped` sit on top of it. A token read that stopped because
`--limit` rows counted is neither cut nor complete: `tokens` then prints "read the latest
N token transfers, back to <date> — older ones not read (the read stops at --limit)"
(`chains.limit_note`) where the cut line would be, and takes `--limit`
(`fix-tokens-cut-note`).

**TRC-20 token history pages** (`add-trc20-history-paging`). The same poisoning
fills Tron histories. One-token reads send `contract_address` (the base58 contract
as written in `assets.py`; base58 is case-sensitive) to TronGrid's
`/v1/accounts/{address}/transactions/trc20`; all-token reads send today's first
request. `chains._tron_token` follows TronGrid's fingerprint cursor with the ERC-20
counting rule (`_token_counter`, which compares the sender case-sensitively on Tron;
row key `(transaction_id, contract, from, to, value)`). TronGrid gives at most 200
items a request, so one history page is ceil(limit / 200) requests and the cap is
`--history-pages` × that many requests (default 5 × 5 = 25) and pages × limit rows
per address and asset. A cut is reported, stored (version-10 columns, blocks NULL:
TRC-20 items carry no block number) and read offline exactly as an ERC-20 cut; a
stale Tron record is extended by time (below).

**Native TRX history pages** (`add-trx-history-paging`). TronGrid's
`/v1/accounts/{address}/transactions` lists every transaction type (USDT calls,
votes, freezes) and has no type filter, so `chains._tron_native` pages it through
`_tron_read`, the loop it shares with `_tron_token`: a TRX row counts when the
address sent it or it moves at least 5 TRX (`_counts`); smaller TRX rows are kept
but do not count; transactions that moved no TRX give no row. Same cap (`--history-pages`
× ceil(limit / 200) requests, default 25), same cut outputs; the numbers are TronGrid
transactions read, the not-counting part is called "dust or contract calls" when some
moved no TRX (`History.calls`, store version 11 column `fetched.calls`), and the date
is that of the oldest transaction read. Oldest-first reads (`funder`) are unchanged.

**Tron increments** (`add-tron-incremental-reads`). Every paged Tron read (native and
TRC-20) records the time of the newest TronGrid item it read, row or not
(`History.newest_ts`, store version 12 column `fetched.newest_ts`). A stale record
with that time is extended: `_tron_read(since=)` sends `min_timestamp` = the next
second in ms (all items of a block share its second, blocks are 3 s apart, so nothing
is read twice), follows the cursor until a request is short whatever counts, and is
cut only at the cap. `_extend` joins the increment with the stored rows: when it
reached the stored part the stored pages, oldest date and cut hold (native Tron adds
up transactions, dust and calls; TRC-20 recomputes dust from the rows, as ERC-20);
a cut increment leaves a gap and the record becomes the increment's, cut. Records
without `newest_ts` are read once from the top; `--fresh` reads from the top.

**Step graphs** (`add-step-trace-ui`, `add-graph-summaries`). A step-by-step graph
draws at most `--graph-nodes` addresses (default 300, 50–1000; a summary node counts as
one) and holds at most `--graph-transfers` transfers (default 3000, 100–10000, summarised
ones included); per step, direction and symbol at most `--graph-fanout` new
counterparties (default 20, 5–100) are drawn one by one, the rest collapse into one
summary node that the user expands on demand (no request). `chainrecon serve` refuses a
value outside its range before starting; the page reads the caps from `/api/limits`
(300 / 3000 / 20 if it cannot, said in the status line). An addition or expansion
(ticked rows or groups, *Add all outgoing / incoming*, *Expand chosen / all*) that would
pass a cap is refused whole before any change ("the graph holds at most 300 addresses
(N now); nothing added"). A saved file over the maximum caps (1000 / 10000), or with a
note over 2000 characters, is refused whole on *Open*; one within the maxima but over the
server's caps is refused with the option to raise ("start the server with
--graph-nodes 450 or more"). An auto trace's left-out counterparties are three numbers
per node from the read the trace already made; *Load them* is one request of at most
200 groups. Largest structure in the page: the journal, at most 10 000 rows. Per click the server holds one
address's rows for one asset (at most `--history-pages` × 1000 on EVM, as `trace`);
`/api/transfers` returns at most 200 rows or groups a page, and the page reads a group's
or a direction's rows 200 a request. Exchange, mixer and bridge nodes and nodes with
`history_cut` load transfers only on *Load transfers*; the page caches each listing by
its URL. Under `--offline` the route lists stored rows only (an address never stored
gives an empty listing with "offline: nothing stored for this address"); `--fresh` reads
around the store.

**Graph facts, groups and case export** (`add-graph-groups`). `/api/graph-facts` takes at
most 100 addresses (400 "at most 100 addresses a request" before any read) and reads one
label lookup and, on UTXO chains, one cluster row and count per address
(`store.cluster_brief`, never the member list); nothing is cached on disk, the page keeps
facts in memory until reload. Grouping only ever reduces drawn nodes; caps are counted on
the ungrouped graph. `case export` processes one stored graph (≤ 10 MB) at a time, lists at
most 1000 transfers per graph in HTML and PDF ("N more transfers in <NAME>-case.json"; the
JSON holds all) and draws a graph in the PDF only up to 150 drawn nodes (a larger one is
listed, "graph too large to draw in the PDF (N nodes); see the HTML"). It makes no request,
so `--offline` and `--fresh` change nothing.

A change that walks the transaction graph, grows a cluster, draws a graph or pulls
a whole contract's history states in its proposal and design:

- **Caps.** The default and maximum of each bound (hops, addresses, transfers,
  nodes, pages), and the CLI option or web parameter that changes it.
- **Stopping at a cap.** Reaching a cap is reported in the output ("stopped at
  N addresses"), the same way in the terminal, the web UI and case files; a
  partial result is never shown as a complete one.
- **Caching.** What is stored under `~/.chainrecon/`, in which file, keyed by what,
  how long it stays current, and how `--offline` and `--fresh` treat it. Data
  that does not change once final (confirmed transfers, contract events) is
  fetched once and then extended incrementally from the last stored block, not
  re-read.
- **Memory.** Large sets are streamed from SQLite or iterated page by page, not
  loaded whole; the design names the largest structure held in memory.
- **Checks.** `selftest.py` covers reaching each cap with stubbed fetchers (a stub
  that returns an endless supply of addresses or events).

Phase-4 items this applies to most:

**Address clusters** (`add-clustering-engine`, phase-4 item 4.6). `cluster.grow`
reads member histories breadth-first (closest first, then most links) through
`bitcoin.co_inputs`, which keeps the explorer depth (`bitcoin.CLUSTER_DEPTH`: 500
transactions, Dogecoin 200). Caps: `--max-addresses` 500 (max 10,000), `--max-reads`
25 a run (Dogecoin 5; max 500); `/api/cluster?grow=1` reads at most 5 and cannot
raise them (`webapp.WEB_CLUSTER_READS`; a busy member's history took ~77 s from
mempool.space on 2026-11-21). A member labelled exchange, service, mixer, DEX or
bridge is kept but not read, and past `cluster.PROBABLE_SERVICE` (2,000) members
growth stops. Every stop is a reason in `clusters.stop_reason` and the output; the
cluster is `complete` only with nothing unread, cut or not expanded. Tables in
`transfers.sqlite`: `clusters` (method, seed, params, times, confidence, stop
reason, CoinJoins skipped, wide links) and `cluster_members` (one row per address
per chain and method: cluster, distance, linking tx, links, read time, cut, not
expanded). Each read is written at once, so an interrupted run keeps it; the next
run continues from `read_at IS NULL`; clusters that meet are merged
(`store.cluster_absorb`, distances along the path through the join). `--offline`
loads only; `--fresh` re-reads closest first. Largest structure in memory: the member
map (≤ 10,000) plus one history (≤ 500 transactions). Nothing from a cluster reaches
the label database, `risk_score` or `assess`.

**Custodial mixer clusters** (`add-custodial-mixers`, phase-4 item 4.14).
`mixers grow NAME` calls `cluster.grow(seeds=…, seed_entity=…)`: every seed
(an official-list row whose holder is `same_as` the mixer's record, or a
`known.json` entry citing a court or government document) starts at distance 0
and is read first. Caps: `--max-reads` 25 a run (max 500), `--max-addresses`
2,000 (max 10,000), history depth 500 as above; the probable-service stop is off
(the mixer is a service; the address cap is the bound), other services are not
expanded. One seeded cluster per mixer, chain and method: `clusters.seed_entity`,
`seeds` (JSON: address, source, basis, `gone`) and `meets` (JSON: where growth met
a mixer's cluster it may not take in), store version 13. An ordinary cluster never
takes in a mixer's seed or a member of its cluster (it records the meeting and is
incomplete); a mixer's cluster takes in an ordinary one it reaches; two mixers'
clusters are never merged. Seeds are read from `bulk_labels.sqlite` at run time and
need the source's spelling (`imported.spelled`, kept on import for base58 keys); a
row imported before that is listed but not read. Members other than seeds are
`mixer-cluster` leads in `label`, `profile`, `/api/label`, `/api/profile`, trace
findings, `/api/cluster` and `/api/graph-facts` (`seeded_from`), read from the store
only; they never get a label, type or risk category. The web never grows a mixer's
cluster. Largest structure in memory: the member map (≤ 10,000) plus one history.

**Tornado Cash pairings** (`add-tornado-linking`, phase-4 item 4.13). `tornado sync`
reads, per pool, its `Deposit`/`Withdrawal` logs; per router (old proxy, proxy,
router), its `EncryptedNote` logs (the depositor in topic 1); per pool, its own
`txlist` (direct calls before the proxies). Each stream has a cursor in
`tornado_sync`; pages are read oldest first over whole blocks (a full page's last
block is read again from the next page; a block with 1,000+ logs alone, page by
page) and each page is written with its cursor in one transaction, up to the head
minus 12 blocks. A depositor is stored only for a stored deposit. Caps:
`--max-requests` 500 a run (max 5,000), checked before each request; a stop says
where; Ctrl-C or an error keeps every whole page. Pages bypass the HTTP cache (a
1,000-log page is about 0.6 MB); `txlist` returns at most 1,000 rows a call (`TXLIST_PAGE` is `etherscan.MAX_OFFSET`). An
empty page (logs or `txlist`) is asked again once, 2 s later, before it ends a list:
Etherscan once answered an empty page for a range that held 1,018 events. A page
with at least 90 % of the rows asked is read on from (`etherscan.maybe_full`, as in
history paging), since Etherscan can leave a few rows out of a page. Rows
never change, so `--fresh` re-reads nothing and `--offline` refuses the sync.
Measured 2026-11-27: 307,891 deposits and 291,916 withdrawals, 306,629 depositors (171
deposits without one), about 975 requests and 25 minutes for a first sync. Since schema
14 (`shrink-tornado-tables`) they take 325 MB in `transfers.sqlite` (events 127 MB, their
primary key `(chain, tx, log_index)` 50 MB, which also serves lookups by transaction;
senders 52 MB, `WITHOUT ROWID`; indexes by pool and kind 42 MB, by sender 37 MB, by
recipient over withdrawals only 16 MB), about 130 MB less than the earlier layout; the
owner's store went from 478.7 MB to 326.9 MB in 7.8 s. `tornado link` reads the table and stored transfers only: per
deposit (or withdrawal) the other side within `--window` 30 days (max 365), at
most 1,000 events scored (the nearest; the rest counted), `--max-candidates` 10
(max 50); `--read-histories N` (max 25) reads histories through
`chains.transfers` first; each method reads its data in one query per deposit
(Ronin's 33 deposits: 4.9 s offline). Largest structure in memory: one window of a pool's
events for the FIFO replay. Trace, profile and `/api/tornado-links` call `link`
with the defaults and never sync. Candidates never reach the label database,
`risk_score` or `assess`.

**Hack incidents** (`add-hacks-catalogue`, phase-4 item 4.15). Nothing is fetched.
`hacks.json` is at most 2 MB and 1,000 records (larger stops the load; 67 KB and 13
records shipped), loaded once per process; the cited-address index is built once
(975 rows). Name links are one `SELECT` per call over `imported` (a scan by category
text, no index) for the hack-typed rows: 430 rows on the owner's database on 2026-11-27,
about 1.5 s on a cold database and 0.1 s warm. `hacks show` prints or returns at most
1,000 address rows, then "and N more"; a case lists at most 50 incidents, then
counts the rest. The `hacks-le` index (967 addresses today) is built once per
process in about 75 ms; each `imported_rows` call adds one dict lookup.

**Phishing domains** (`add-phishing-domains`, phase-4 item 4.21; `add-scamsniffer-domains`).
One download per source per `update-labels`, streamed and refused above 50 MB; checked before it replaces the
stored copy in one transaction. Lookups are local: at most 1,000 inputs per
`domain check`, at most 20 domains taken from one piece of text, at most 200 listed
per case (the rest counted); a look-alike check is at most 8 edit-distance
comparisons. Blocklists (about 480k hosts) are not held in memory: each host costs
one primary-key query per stored list over its parents. In memory: the allow,
fuzzy and path entries, about 2,000 strings.

- **4.6 Clustering.** Cluster growth is bounded by addresses and by fetches per
  run (an exchange cluster is never expanded in full); a cluster that hit the cap is
  marked incomplete together with its method and confidence. Clusters are cached in
  SQLite with the method, inputs and time they were computed, and grown from where
  they stopped instead of recomputed.
- **4.7 Investigation graph.** The graph sent to the browser has a node and edge
  cap; small transfers and fan-outs beyond the cap are collapsed into a summary
  node that the user expands on demand (one more request, not the whole graph up
  front). The graph is built from `transfers.sqlite` and cases, not from new fetches
  at render time.
- **4.13 Tornado Cash linking.** A pool's deposit and withdrawal events are fetched
  once into a local table and then extended from the last stored block; linking
  runs on that table. The first download reports progress, can be interrupted and
  resumed, and respects the source's rate limit. Candidate pairs per deposit are
  capped and ranked by confidence (done in `add-tornado-linking`, see above).
- **4.10 BitcoinHeist and mining pools.** No graph walk. The BitcoinHeist download
  is capped at 300 MB and its CSV at 1 GB uncompressed, read as a stream; memory holds
  the ransomware addresses (~21 k; import fails above 100,000). The zip is deleted
  after import. Coinbase rows add nothing to fetch: the pool is named from the
  transaction already read and the local `mining_pools` table. `--offline` reads the
  stored `pool`.
- **4.23 ICIJ Offshore Leaks.** No graph walk. The archive download is capped at
  200 MB and each member at 1 GB uncompressed; members are read as streams, so
  memory holds the entity-name index (~12 k forms) and the matches. At most 100
  matches are stored per entity (the full count is kept and shown); `labels entity`
  shows 20. `--offline` gives the same output (lookups read SQLite); `--fresh` does
  not apply.

- **4.9 XRP Ledger.** No graph walk beyond the trace's own caps; a shared deposit
  account (one that requires destination tags) is never expanded. History pages are
  bounded by `--history-pages` (1–20): 200 transactions each on xrplcluster.com, 9 s
  apart, so the default 5 pages take about 40 s and stay under its per-minute quota;
  1,000 each on an own server. `account_info` answers are cached 5 minutes, newest
  history pages 1 minute, older pages an hour. `--offline` reads stored rows and the
  cached `account_info` (shared deposit flag); `verify` needs the network.

## Global modes

- `--offline` (`chains.OFFLINE`): answer only from `transfers.sqlite`; never fetch.
  Prices come only from `cache.sqlite` (any age) or are unknown and said so
  (`prices.price_note`); balances and tonapi/Tronscan enrichment still fetch.
- `--fresh` (`chains.FORCE_FRESH`, `http.FRESH`): skip the store and HTTP caches,
  still store what is fetched. `watch` and `case refresh` always read fresh.

## Tests

`selftest.py` is the test suite: offline, no API keys, fetchers replaced by stubs,
`CHAINRECON_HOME` pointed at a temporary folder. Run it with `python selftest.py`
(install `.[web,pdf,labels]` first: the PDF and TagPack sections need the extras).
A new label source with a live URL needs a stub in every section that runs
`labels.update()`, so the suite never downloads.

### Reference cases

`tools/fixtures/cases/<case>/` holds real, publicly documented thefts replayed
offline (spec `reference-cases`): `ronin-2022` (Ethereum, OFAC-listed Ronin Bridge
exploiter), `bybit-2025` (Ethereum, Bybit exploiter, 2025-02-21 … 2025-03-03: the theft
and the emptying of the 10,000 ETH wallets) and
`dmm-2024` (Bitcoin, DMM Bitcoin attacker and Beosin's ten split addresses).
Each case has `case.json` (`incident`: its id in the hacks catalogue, an unknown id
failing the case; seed, chain, window, trace parameters, sources, cited
facts, `truncated`, notes), one trimmed upstream history per address the trace
reads (Etherscan `txlist`/`txlistinternal` or Esplora transactions, only inside the
window) and `expected.json`, the trace output the owner accepted (tree text,
findings, graph). `tools/reference_cases.py` replays a case with the fetchers
stubbed, every request failing and only the shipped labels. The Etherscan stubs
page like Etherscan: they take `startblock`/`endblock` (inclusive), sort by block
then time and return at most `min(limit, etherscan.MAX_OFFSET)` rows (1,000, as
live Etherscan), so a frozen
list longer than one page is read through the same `endblock` paging as a live
trace. In `bybit-2025` the seed's newest rows in the window are thousands of dust
transfers from 2025-02-22 on; its 40 payouts of 10,000 ETH are only reached by
paging back past them, so the case checks EVM history paging. Selftest checks the
window, the cited facts, that every address read is frozen, and that the output
equals `expected.json`, and replays one case again with `--offline` from the store.

A change that alters what `trace` shows on a case fails selftest with a diff. If
the change is intended, accept it with no network and commit `expected.json` with
the change:

    python3 tools/refresh_reference_cases.py --expect <case>

Freezing a case again reads the chain (by hand only; an Ethereum case needs
`ETHERSCAN_API_KEY`, and the tool refuses to write a file that contains a key):

    python3 tools/refresh_reference_cases.py <case>

The tool reads each Etherscan list newest first inside the window, 1000 rows a
page, page k+1 with `endblock` = the lowest block of page k; the rows of that
block are dropped from page k and read whole from page k+1, so nothing is read
twice and two equal internal transfers of one transaction stay two. A list ends at
a short page.

Caps: depth ≤ 4, branching ≤ 5, at most 5 pages of 1000 rows per Etherscan list
(the `--history-pages` default; a list is truncated when the 5th page is full or
the cursor cannot move), at most 1000 transactions in 60 mempool.space pages per
Bitcoin address, ≤ 3 MB per case; an address cut at a cap is listed in
`truncated`. The windows freeze the chain as it was.
