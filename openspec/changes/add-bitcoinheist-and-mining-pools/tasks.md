# Tasks

## 1. BitcoinHeist

- [x] 1.1 `labels/bitcoinheist.py`: download to `.part` with the 300 MB cap and same-host redirects, member and header checks, the 1 GB member cap, stream parse keeping non-`white` rows, study prefix split, rows per design decisions 1–2, `.part` always deleted. Verify: selftest with a small fixture zip and stubbed HTTP — rows, family and study, latest date, invalid address skipped, oversize / not-a-zip / missing member / wrong header each fail and keep the previous dataset, `.part` gone in every case.
- [ ] 1.2 `update-labels --bitcoinheist` (licence and citation line, count, skipped), `--bitcoinheist --drop`, `--drop` alone refused; plain `update-labels` does not touch the dataset. Verify: selftest — every scenario of "BitcoinHeist ransomware addresses on request"; HTTP stub that raises for UCI on a plain update; risk category `ransomware` for a `bitcoinheist`-only address.

## 2. Mining pools

- [ ] 2.1 `SOURCES` entry and fetcher for `pools-v2.json`, `mining_pools` table replaced with the dataset (decision 3). Verify: selftest — labels and pools stored, address under two pools skipped and counted, failure keeps both.
- [ ] 2.2 Coinbase rows in `fetchers/bitcoin.transfers` with pool naming by literal tag, then payout address (decision 4); `transfers.pool` column, store version bump re-reading Bitcoin rows. Verify: selftest on fixture esplora transactions — tagged, payout-matched, unknown miner, tag `.*` literal, no pools table, `--offline` same pool, old store re-read for `btc` only.
- [ ] 2.3 `heuristics.is_payment` and the counterparty checks moved to it; funder result for a block reward; `verify` counting coinbase rows (decision 5). Verify: selftest — no `coinbase` counterparty in profile, trace, steptrace, offramp, poisoning, cluster; funder prints "newly mined coins (block reward, BlockFills)"; verify reconciles a fixture miner address; CoinJoin checks unchanged.
- [ ] 2.4 Output: `profile` and side panel "Block reward (<pool>)", `/api/transfers` `kind` and `pool`, pool name escaped (decision 6). Verify: selftest — CLI text, route JSON, hostile pool name printed literally.

## 3. Checks and docs

- [ ] 3.1 Live check (network, owner's machine): `update-labels --bitcoinheist` (time, count, overlap with Ransomwhere), `update-labels` (pools, labels, skipped), `profile` of a known pool coinbase address and of a solo-mined address, `verify` on one of them. Verify: numbers and outputs in HANDOFF.md.
- [ ] 3.2 Docs: `openspec/docs/architecture.md` (archive.ics.uci.edu, `mining_pools`, `transfers.pool`), `openspec/docs/security.md` (new host, what is sent, tags never compiled), `README.md` (both sources, licences, coinbase rows, `--bitcoinheist`, `--drop`; 4.10 items not taken and why), `licenses-third-party/bitcoinheist/NOTICE`, `licenses-third-party/mempool-mining-pools/LICENSE`, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name sources, licences, caps.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-bitcoinheist-and-mining-pools --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/bitcoinheist-mining-pools` into `main` when the owner asks.
- Later: XBlock once its terms are readable; IBM AML-Data with a fan-in / fan-out / cycle detector; coinbase rows on Litecoin and Dogecoin.
