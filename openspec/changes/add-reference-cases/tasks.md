# Tasks

## 1. Replay helper and tool

- [x] 1.1 `tools/reference_cases.py` (design decisions 2, 3, 4, 5, 7): load a case, stub `etherscan.get_txs` / `get_internal_txs` / `bitcoin.raw_txs` / `bitcoin.lightning_channels`, block `requests`, run `trace.build` and `build_graph`, produce the text form, check the window and evaluate facts. Verify: selftest over a synthetic two-hop case under a temp folder — tree and graph built, a fact of each kind passes and fails as expected, an out-of-window item is reported, no network call.
- [x] 1.2 `tools/refresh_reference_cases.py` (decision 6): fetch mode with recording wrappers, window, caps (depth ≤ 4, branching ≤ 5, 1000 items, one Etherscan page per list / 60 Esplora pages), `truncated`, size budget (decision 8), missing-key stop, no API key in written files, swap-in on success; `--expect` mode offline. Verify: selftest runs both modes with stubbed `requests` returning canned pages — truncation recorded, missing key leaves fixtures untouched, a file holding the key is refused, `--expect` makes no request.

## 2. The three cases

- [ ] 2.1 `dmm-2024` (Bitcoin, keyless): `case.json` with Beosin seed and 10 addresses, window 2024-05-31…2024-08-31; freeze with the tool; accept. Verify: facts `sends-to` pass; size within budget; note in `case.json` what the trace shows past the split (mixer / CoinJoin / unknown).
- [ ] 2.2 `ronin-2022` (Ethereum, needs the owner's Etherscan key): `case.json` with OFAC seed, window 2022-03-23…2022-04-20; freeze; accept. Verify: facts `root-type sanctioned` and `reaches-type mixer` pass.
- [ ] 2.3 `bybit-2025` (Ethereum): `case.json` with the seed and FBI PSA addresses, window 2025-02-21…2025-03-04; freeze; accept. Verify: `fan-out` passes; `reaches-any` kept or dropped with its reason.

## 3. Selftest and docs

- [ ] 3.1 `selftest.py` section: replay every case (decision 2), check sources, window, facts, accepted output with diff and re-accept command, show truncation; replay one case again with `--offline` from the store. Verify: green on the committed fixtures; a deliberate edit of one expected line fails with the diff and the command (checked once by hand, not committed).
- [ ] 3.2 Docs: `openspec/docs/architecture.md` (testing: reference cases, how to refresh and re-accept), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the three cases, the tool and the re-accept command.
- [ ] 3.3 Full checks: `python3 selftest.py` in a scratch venv with `.[web,pdf,labels]` (0 failed) and `openspec validate add-reference-cases --strict`; HANDOFF.md in the change folder. Verify: both pass.

## Workflow follow-up

- Archive the change (`/opsx:archive`) and sync the spec; merge `feat/reference-cases` into `main` when the owner asks.
