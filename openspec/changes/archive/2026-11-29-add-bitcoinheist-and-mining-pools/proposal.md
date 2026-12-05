# Proposal

## Why

Phase-4 item 4.10 lists more sources from the second survey: BitcoinHeist (UCI), XBlock (terms first), mempool mining pools, RolodETH (check overlap), IBM AML-Data for pattern-detector tests. Checked on 2026-11-29:

- **BitcoinHeist** (UCI dataset 526, DOI 10.24432/C5BG8V, CC BY 4.0; Akcora et al., "BitcoinHeist: Topological Data Analysis for Ransomware Detection on the Bitcoin Blockchain"). One zip, `https://archive.ics.uci.edu/static/public/526/bitcoinheistransomwareaddressdataset.zip`, 116,104,947 bytes, one member `BitcoinHeistData.csv` (235.9 MB, 2,916,697 rows: `address, year, day, length, weight, count, looped, neighbors, income, label`). `label` is `white` or a ransomware family prefixed with the study it came from (`montreal…`, `princeton…`, `padua…`). 41,413 ransomware rows give **20,849 distinct Bitcoin addresses** in 28 families (paduaCryptoWall 12,390 rows, montrealCryptoLocker 9,315, princetonCerber 9,223, princetonLocky 6,625, montrealCryptXXX 2,419, …); no address has two families. On the owner's database 6,614 of them are already labelled (all by Ransomwhere, one also as a GraphSense service), so **~14,200 are new**. The data is frozen (2009–2018, last updated 2024-04-16); UCI sends no `Last-Modified` or `ETag`.
- **mempool mining pools** (github.com/mempool/mining-pools, MIT, pushed 2026-11-29). `pools-v2.json` (36 KB, with an `ETag`) lists 173 pools: `id, name, addresses[], tags[], link` — 220 payout addresses of 110 pools and the coinbase tags mempool.space uses to name a block's miner. 177 of the 220 addresses are already GraphSense `miner` labels; 43 are new. The tags matter more: a coinbase transaction (newly mined coins) has no inputs, and `bitcoin.transfers` drops every transaction without input value — so today **block rewards paid to an address are not shown at all** and that address's balance check cannot reconcile.
- **RolodETH** (github.com/verynifty/RolodETH, MIT): last pushed 2023-01-20; its sources are Etherscan labels (brianleect/etherscan-labels — Etherscan-derived, opt-in only per decision 15), the MEW darklist (already inside wallet-attribution), token lists, NFT minters and Snapshot voters (not attributions of who controls an address; voter lists are personal data). Not imported.
- **XBlock** (xblock.pro): the site did not answer from this machine and its terms could not be read. Deferred until the terms are known.
- **IBM AML-Data** (github.com/IBM/AML-Data, data under CDLA-Sharing-1.0): synthetic bank transfers with fan-in, fan-out, cycle, scatter-gather and similar laundering patterns. ChainRecon has no detector for these patterns yet, so there is nothing to test against it. Deferred to a change that adds such a detector.

4.2 (more exchange proof-of-reserves lists) is closed without a change: KuCoin, Bitget, Gate, Crypto.com and Deribit publish no current list of reserve addresses (survey of 2026-11-29 in design.md, Context).

## What Changes

- **BitcoinHeist, opt-in.** `chainrecon update-labels --bitcoinheist` downloads the UCI zip once into a temporary file, streams the CSV, keeps only rows whose `label` is not `white`, and stores one imported label per address in dataset `bitcoinheist`: name "Ransomware: <Family>", category `ransomware: <Family>` (study prefix removed, kept as the upstream: Montreal, Princeton or Padua study), type `scam`, kind `attribution`, strength 1 (weak: research lists expanded by clustering), licence CC BY 4.0, last date the address was seen in the dataset. The zip is deleted after import. A plain `update-labels` neither downloads nor drops it; `update-labels --bitcoinheist --drop` removes the dataset. Risk follows from the existing `ransomware` category rule; no new type.
- **Mining pools, every `update-labels`.** `pools-v2.json` from raw.githubusercontent.com becomes a source like the others: payout addresses become imported labels in dataset `mempool-mining-pools` (name "<Pool> mining pool", type `service`, category `miner`, kind `attribution`, strength 1, licence MIT), and the pools' names, links and coinbase tags are stored in a new table `mining_pools`.
- **Coinbase transactions are shown.** A Bitcoin coinbase transaction paying the address becomes an incoming row with `kind` `coinbase`, `from` `coinbase`, the block reward share paid to the address, and `pool` set to the pool whose tag appears in the coinbase script (or whose payout address receives the reward), else empty. Like CoinJoin rows, coinbase rows count in balances and the transfers JSON but never as a counterparty; funder search reports "newly mined coins (block reward, <pool>)" instead of a funder. Bitcoin rows stored by earlier versions are read again on next use.
- **Output.** `labels why` shows both datasets with licence and upstream; `GET /api/transfers` rows carry `kind` `coinbase` and `pool`; `profile` and the web side panel list a coinbase row as "Block reward (<pool>)".

Not in scope: RolodETH, XBlock, IBM AML-Data (reasons above); BitcoinHeist's graph features (`length`, `weight`, `looped`, …) and its `white` rows; coinbase detection on Litecoin or Dogecoin; naming the miner of arbitrary blocks.

Affected: CLI `update-labels` (new `--bitcoinheist`, `--drop` with it), `labels why`, `profile`/`trace`/`funder`/`verify` and the other commands that read Bitcoin transfers (coinbase rows); web `/api/transfers`, `/api/profile` and the side panel. No output file format changes.

**New network host:** `archive.ics.uci.edu`, only on `update-labels --bitcoinheist`; one GET for the public zip, nothing else sent. raw.githubusercontent.com is already contacted by `update-labels`.
**No API key, no new dependency** (`zipfile`, `csv`, `json`).
**Files under `~/.chainrecon`:** none kept; the zip goes to a temporary `.part` file in `~/.chainrecon` during import and is deleted afterwards. New table `mining_pools` in `bulk_labels.sqlite`.
**Caps:** BitcoinHeist download refused above 300 MB and the member above 1 GB uncompressed; streamed row by row; at most 100,000 ransomware addresses stored (20,849 today). No graph walk, cluster growth or whole-contract history.

## Capabilities

### New Capabilities
- `mining-pools`: the pool list import, coinbase rows on Bitcoin, pool naming from tags and payout addresses, and how coinbase rows are treated in counterparties, funder search, balances and the transfers JSON.

### Modified Capabilities
- `address-labels`: BitcoinHeist as an opt-in imported list; mining-pool payout addresses as an imported list.
- `network-access`: archive.ics.uci.edu only with `--bitcoinheist`.

## Impact

- Code: `labels/labels.py` (mempool source and its fetcher), new `labels/bitcoinheist.py` (download, stream, rows), `labels/bulk.py` (`mining_pools` table), `fetchers/bitcoin.py` (coinbase rows), `funder.py`, counterparty filters that skip `coinjoin` also skip `coinbase`, `cli.py` (`--bitcoinheist`, `--drop`), web side panel text, `selftest.py`.
- Docs: `openspec/docs/architecture.md` (host, table), `openspec/docs/security.md` (new host), `README.md` (sources, licences, coinbase rows), `licenses-third-party/` (BitcoinHeist CC BY 4.0, mempool MIT), `ЛОКАЛЬНІ-ЗМІНИ.md`.
