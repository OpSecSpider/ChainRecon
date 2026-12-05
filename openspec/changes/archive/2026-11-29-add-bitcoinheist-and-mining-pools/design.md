# Design

## Context

Imported labels live in `bulk_labels.sqlite` (`imported`, one dataset per source, replaced as a whole by `update-labels`). Ransomware already comes from Ransomwhere (11,178 Bitcoin addresses, strength 1, category `ransomware: <family>`), and `risk.label_category` maps any `ransomware…` category to the `ransomware` risk category. GraphSense TagPacks carry 177 of mempool's 220 pool payout addresses as `miner`.

Bitcoin history comes from mempool.space (esplora). `fetchers/bitcoin.transfers` splits each transaction by input value and skips any transaction whose inputs sum to zero — which is every coinbase transaction, whose single input has `is_coinbase: true`, a `scriptsig` (hex) and no `prevout`. CoinJoin rows (`kind` `coinjoin`) are kept in the store but skipped by 14 counterparty checks spread over trace, steptrace, offramp, poisoning, render, webapp and funder code.

Survey for 4.2, closed without a change (2026-11-29): KuCoin's PoR page and its `asset-front/proof-of-reserves` API give totals and monthly internal snapshots only (the one external report is Mazars, 2022-11); Bitget's page gives per-chain totals, and the wallet-list call in its script is neither used by the page nor documented, so it is not used; Gate publishes a zk-SNARK verifier (github.com/gateio/proof-of-reserves) and no address list; Crypto.com links a Mazars PDF; Deribit's PoR article now answers 404. Binance, OKX, HTX, MEXC and Bybit stay the PoR sources.

## Decisions

### 1. BitcoinHeist is opt-in and downloaded once

The dataset is frozen (2009–2018) and UCI gives no `Last-Modified` or `ETag`, so a conditional download is impossible and re-downloading 116 MB on every `update-labels` would be waste. `update-labels --bitcoinheist` downloads it; plain `update-labels` leaves the stored dataset alone (it is not in the `SOURCES` loop, so it is neither fetched nor replaced). `--bitcoinheist --drop` removes dataset `bitcoinheist` and its `datasets` row and does nothing else; `--drop` alone is refused, as with `--icij`.

Download: GET with ChainRecon's generic User-Agent to `~/.chainrecon/bitcoinheist.zip.part`, refused above 300 MB (`Content-Length` and while streaming), redirects followed only within archive.ics.uci.edu. The zip must hold `BitcoinHeistData.csv` with the header `address,year,day,length,weight,count,looped,neighbors,income,label` and an uncompressed size under 1 GB. The `.part` file is deleted after import, whether it succeeds or not. Any failure keeps the previous dataset and prints the error.

What is sent: one GET for the public file. No address, key or user data.

### 2. BitcoinHeist rows

Read as a stream (`zipfile` → `io.TextIOWrapper` → `csv.reader`), keeping only rows whose `label` is not `white`; the largest structure is the dict of ransomware addresses (~21 k entries). Per address:

- family: the label with its study prefix removed — `montreal`, `princeton`, `padua` (case-insensitive) — e.g. `paduaCryptoWall` → `CryptoWall`, study `Padua`. A label without a known prefix is kept verbatim with study `unknown`. If an address carried two families they would be joined sorted (none does today).
- row: key = address lower-cased (as Ransomwhere), chain `btc`, name `Ransomware: <Family>`, type `scam`, category `ransomware: <Family>`, upstream `BitcoinHeist (<Study> study)`, licence `CC BY 4.0`, `lastmod` = the latest `year`+`day` seen (ISO date), confidence empty, strength 1, kind `attribution`.
- an address that fails `addresses.validate(…, "btc")` is skipped and counted.
- at most 100,000 addresses; beyond that the import fails (the data would not be what was checked).

Strength 1 (weak), as Ransomwhere: the three studies seeded their lists from reports and grew them by co-spending clustering, which may pull in addresses that are not the operators'. The `source` text says so: "ransomware addresses from the Montreal, Princeton and Padua studies collected in BitcoinHeist (Akcora et al.; UCI dataset 526, DOI 10.24432/C5BG8V); seed addresses expanded by clustering in those studies; seen 2009–2018". Where Ransomwhere also labels an address, the normal source-priority rules pick the shown label; both stay in `labels why`.

Alternative considered: keep the zip for re-import — rejected, the data does not change and nothing is re-matched against it.

### 3. Mining pools as a regular source

A `SOURCES` entry `mempool-mining-pools` with format `mempool-pools-json`, URL `https://raw.githubusercontent.com/mempool/mining-pools/master/pools-v2.json`, fetched on every `update-labels` (36 KB). The fetcher:

- validates that the JSON is a list of objects with `id`, `name`;
- for each payout address valid on Bitcoin: an imported row, name `<Pool> mining pool`, type `service`, category `miner`, upstream `mempool/mining-pools`, licence `MIT`, strength 1, kind `attribution`; an address listed under two pools gets no row (counted in the note);
- returns the pool records (`id`, `name`, `link`, `tags`, `addresses`) for the `mining_pools` table, replaced in the same transaction as the dataset.

```
mining_pools (id INTEGER PRIMARY KEY, name TEXT, link TEXT, tags TEXT /* JSON list */,
              addresses TEXT /* JSON list */) WITHOUT ROWID
```

Strength 1: the list is community-maintained and its addresses are pool payout addresses, not proven by the pools. Pool names and tags are untrusted text (escaped where shown).

### 4. Coinbase rows

In `fetchers/bitcoin.transfers`, a transaction whose first input has `is_coinbase` and an output to the address yields one row: `from` `coinbase`, `to` the address, value the sum of the address's outputs, `kind` `coinbase`, `pool` the pool name or empty. No row is made for a coinbase transaction not paying the address (it cannot be, since the address's history lists it only if paid). Everything else in the function is unchanged.

Pool naming, first match wins:
1. a pool whose tag occurs in the ASCII reading of the coinbase `scriptsig` (hex decoded, non-printable bytes dropped), compared case-insensitively **as a literal substring** — mempool.space treats tags as regular expressions, but tags are untrusted text and are never compiled;
2. a pool one of whose payout addresses receives an output of the coinbase transaction;
3. otherwise empty, shown as "unknown miner".

Pools come from `mining_pools`; without the table (never updated) coinbase rows are still made, with empty `pool`. Naming is done when rows are built, so `--offline` reads the stored `pool`.

Storage: new nullable column `transfers.pool`; `PRAGMA user_version` bumped, and Bitcoin rows and `fetched` marks deleted so histories are read again (as versions 7–9 did).

### 5. Coinbase rows are not payments

One predicate `heuristics.is_payment(row)` → `kind not in {"coinjoin", "coinbase"}` replaces the scattered `kind != "coinjoin"` checks that decide counterparties (trace steps, steptrace, offramp, poisoning, counts in render and webapp, cluster co-inputs, drain, assess, funder). Places that need CoinJoin specifically (the CoinJoin node in trace, round counts) keep their own check. The sentinel `coinbase` never becomes a graph node, a cluster member or a label lookup.

Funder search: when the earliest incoming row is a coinbase row, the result is `{funder: null, coinbase: true, pool, value, timestamp, hash}` and the CLI prints "newly mined coins (block reward, <pool or unknown miner>)" — the trail starts there.

Balance check (`verify`): coinbase rows count as received, so an address that was paid block rewards now reconciles against mempool's `funded_txo_sum`.

### 6. Output

- `labels why`: the two datasets appear like other imported lists (name, category, licence, upstream, source text, strength "weak").
- `GET /api/transfers` rows: `kind` `coinbase` and `pool` (JSON string as-is; the side panel inserts it as text).
- `profile` and the web side panel: a coinbase row shows "Block reward" and the pool (escaped) instead of a sender address, and is not clickable as a counterparty.

### 7. Licences

BitcoinHeist CC BY 4.0: attribution in the dataset row, the `source` text, `labels why` and `licenses-third-party/bitcoinheist/NOTICE` (title, authors, UCI DOI, licence). mempool/mining-pools MIT: `licenses-third-party/mempool-mining-pools/LICENSE` copied from the repository.
