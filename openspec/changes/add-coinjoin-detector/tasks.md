# Tasks

## 1. Detector and data

- [x] 1.1 `src/chainrecon/coinjoin.py`: `detect(tx)` with the four rules of design decision 1; pin the constants (Wasabi block heights, Wasabi 1 base denomination/precision and coordinator scripts, Whirlpool pool sizes) from primary sources cited in the docstring, leaving out any that cannot be confirmed and noting it in design.md. `heuristics.METHODS["coinjoin"]`. Verify: selftest section with synthetic transactions — one match per protocol, and non-matches for coinbase, 4-input Whirlpool look-alike, two equal outputs, a single input paying an equal output plus change.
- [x] 1.2 Fixtures: `tools/refresh_coinjoin_fixtures.py` (txids → Esplora JSON, by hand only) and `tools/fixtures/coinjoin/` with at least one real Whirlpool, Wasabi 1, Wasabi 2 and JoinMarket-like round and a sample of crocs-muni `false_cjtxs.json` ids; crocs-muni MIT notice in `licenses-third-party`. Verify: selftest runs `detect` over the fixtures — rounds match their protocol, listed false positives do not match that protocol; no network.

## 2. Transfers and store

- [x] 2.1 `bitcoin.transfers` (btc only): rows from a detected CoinJoin get `kind = "coinjoin"`, `coinjoin`, `confidence` (decision 2). Verify: selftest with stubbed `raw_txs` — `chains.flows` lists no round participant, `funder`/`analysis` ignore them, transfer export shows `kind` `coinjoin`, `verify` reconciliation unchanged.
- [x] 2.2 `store.py`: columns `coinjoin`, `confidence`; `user_version` step drops `btc` rows and `fetched` entries (decision 3); save/load carry the fields. Verify: selftest opens an old-schema store — btc rows gone, ton/eth rows kept; round-trip keeps `coinjoin`/`confidence`.

## 3. Trace, cluster, output

- [x] 3.1 `trace._expand` and `build_graph`: terminal CoinJoin step / node per protocol in both directions, heuristic findings (decision 4); `render`/web graph show the node; `export.py` node kind `coinjoin`. Verify: selftest tree text, graph JSON (node type, terminal, protocol, edge value), backward trace, `--offline` over stored rows.
- [ ] 3.2 `bitcoin.cluster` skips CoinJoins and counts them; `cli cluster` prints the count; ltc/doge print "not detected" (decision 5). Verify: selftest with one ordinary co-spend and one Wasabi 2 round.
- [ ] 3.3 Case files: CoinJoin findings in the heuristics place of MD/HTML/JSON with method, description, protocol, confidence, txids; no label, no risk. Verify: selftest report — the wording appears, risk score and labels equal to a run without the round, `labels why` shows nothing for a participant.

## 4. Checks and docs

- [ ] 4.1 `openspec/docs/architecture.md` (Bitcoin tracing, heuristics, store upgrade); `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian (CoinJoin stops the trail, cluster skips rounds, one-time Bitcoin refetch). Verify: docs mention `coinjoin` method and the refetch.
- [ ] 4.2 Full checks: `python3 selftest.py` in a scratch venv with `.[web,pdf,labels]` (0 failed) and `openspec validate add-coinjoin-detector --strict`; HANDOFF.md in the change folder. Verify: both pass.

## Workflow follow-up

- Archive the change (`/opsx:archive`) and sync the spec; merge `feat/coinjoin-detector` into `main` when the owner asks.
