# Tasks

## 1. Chain in

- [x] 1.1 `addresses.py`: CashAddr codec, legacy → CashAddr, `bch` validation and detection (decision 3). Verify: selftest — spec test vectors round-trip, bad checksum refused, prefix optional, legacy `1…` without `--chain` stays btc, with `--chain bch` becomes CashAddr.
- [x] 1.2 `fetchers/bitcoin.py`: `bch` network, `_from_haskoin`, `stats`, `raw_txs` paging with offset limit, pacing, errors, optional `CHAINRECON_HASKOIN_URL` (decisions 2, 4). Verify: selftest on recorded Haskoin answers — totals, Esplora shape, OP_RETURN kept, paging stops, offset cut marked, 429 retried, 5xx not empty and not cached.
- [x] 1.3 `chains.py`, `spam.py`, `prices.py`, `cluster.py`, `web/index.html`, `cli.py`: symbol, explorer links, 0.01 BCH dust, CoinGecko `bitcoin-cash`, cluster reads and confidence, picker, `chains` text, pre-fork note, CashTokens line (decisions 5–7, 10). Verify: selftest — per-chain maps complete, cluster confidence reason, `tokens --chain bch` line.

## 2. Labels and swaps

- [x] 2.1 Labels (decision 8): OFAC BCH, OKX, Binance PoR, OpenSanctions, TagPack, wallet-attribution — each name checked in its file first. Verify: selftest — rows kept as `bch` in CashAddr; counts in HANDOFF.md.
- [x] 2.2 THORChain BCH (decision 9); MAYAChain and Chainflip checked for BCH. Verify: selftest — a BCH THORChain memo is recognised and the swap looked up. Done 2026-12-01: THORChain lists pool BCH.BCH; Midgard writes BCH addresses without the `bitcoincash:` prefix, so swap legs are turned into CashAddr. MAYAChain's live pool list has no BCH; Chainflip's asset table (chainflip.py) has no Bitcoin Cash.

## 3. Checks and docs

- [x] 3.1 Live check (keyless): `balance`, `profile`, `trace`, `cluster`, `verify` on one active BCH address and one OFAC BCH address. Verify: numbers in HANDOFF.md. Found live: shortened BCH addresses showed only `bitcoincas…`; `render.shorten`, the web shorteners and poisoning's body now skip the prefix (selftest section 271). (There is no `balance` command; `profile` shows the balance.)
- [x] 3.2 Docs: `README.md` (source, Haskoin test-bench note, roadmap line), `openspec/docs/architecture.md` (hosts table), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: chain, host, limits named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-bch-chain --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
- Later: CashFusion detection if BCH cases need it.
