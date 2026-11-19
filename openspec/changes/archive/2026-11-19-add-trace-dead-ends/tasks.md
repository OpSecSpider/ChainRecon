# Tasks

## 1. Detector and data

- [x] 1.1 `src/chainrecon/deadend.py`: `detect(address, txs)` per design decision 1 (BOLT 3 funding script sorted keys, commitment markers; eigenwallet lock script), sources cited in the docstring; `heuristics.METHODS` gets `lightning-channel` and `xmr-atomic-swap`. Verify: selftest with synthetic Esplora transactions — force close `high`, cooperative close `medium`, swap `medium`; no match for 2-of-3, unsorted 2-of-2, single-key P2WSH, non-P2WSH.
- [x] 1.2 Fixtures: `tools/refresh_deadend_fixtures.py` (txids → Esplora JSON, by hand) and `tools/fixtures/deadend/` with the cases of decision 7. Verify: selftest runs `detect` over the fixtures with expected method/confidence; no network.

## 2. Transfers, Lightning index, store

- [x] 2.1 `bitcoin.transfers` (btc only) sets `deadend`, `deadend_confidence` on the address's rows (decision 3); `bitcoin.lightning_channels(txids)` for unspent P2WSH (decision 2), batched ≤150, skipped offline, failure → warning. Verify: selftest with stubbed `raw_txs`/`_get` — marks set, `chains.flows`/`verify` unchanged, no lookup when offline or when the address was spent, lookup error does not fail `transfers`.
- [x] 2.2 `store.py`: table `deadends` (per address, decision 6); `user_version` 9 drops btc rows and `fetched` entries; save/load carry `deadend`, `deadend_confidence`. Verify: selftest opens a version-8 store — btc rows gone, ton/eth kept; round-trip keeps the marks; the funder's read of the shared row neither shows nor wipes the channel's mark.

## 3. Trace and output

- [x] 3.1 `trace._expand` and `build_graph`: terminal dead-end step / node in both directions, heuristic findings, root not stopped (decisions 4, 5); `export.py` and web graph show the node. Verify: selftest tree text for both methods, `--direction in`, graph JSON fields, root-is-channel case, `--offline` over stored rows.
- [x] 3.2 Case files: dead-end findings in the heuristics place of MD/HTML/JSON with method, description, confidence, txids; no label, no risk. Verify: selftest report — wording appears, risk score and labels equal to a run without the dead end, `labels why` shows nothing for the channel address.

## 4. Checks and docs

- [x] 4.1 `openspec/docs/architecture.md` (Bitcoin tracing, heuristics, store step 9), `openspec/docs/security.md` (mempool.space Lightning path, txids only), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs mention both methods, the new path and the refetch.
- [x] 4.2 Full checks: `python3 selftest.py` in a scratch venv with `.[web,pdf,labels]` (0 failed) and `openspec validate add-trace-dead-ends --strict`; HANDOFF.md in the change folder. Verify: both pass.

## Workflow follow-up

- Archive the change (`/opsx:archive`) and sync the spec; merge `feat/trace-dead-ends` into `main` when the owner asks.
