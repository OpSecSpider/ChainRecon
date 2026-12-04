# Tasks

## 1. Parsing

- [x] 1.1 `ibc.py`: rows from `transfer` events of staking, distribution and governance messages with kinds `reward` / `stake` / `gov-deposit`, non-money denoms dropped, `pending` count and amount instead of `staking`, EVM skip by `.MsgEthereumTx` suffix (decisions 1, 2, 5, 6). Verify: selftest with recorded answers — reward tx E58B95AB… gives 14.12144518 XRP from the distribution module plus its 0.16 fee; a vote gives only its fee and no count; an `/ethermint.evm.v1.MsgEthereumTx` tx gives no row; a `poa` delegation gives no row; a native undelegation counts as pending.

## 2. Into the history

- [x] 2.1 `heuristics.py` `NOT_PAYMENTS`, `labels.py` module labels, note text in `verify` and trace, step trace rows, `store.py` v27 (decisions 3, 4, 5, 7). Verify: selftest — reward rows counted by verify and not followed, module labelled, note only with pending moves, upgrade from v26 drops Cosmos-side rows and keeps EVM rows.

## 3. Checks and docs

- [x] 3.1 Live check: `verify` on 0xD255…f3af gives CONSISTENT (the top verdict on a chain without gross totals) (9.96 XRP: −173.17949117 − 4.95802725 + 188.09751842), no "not counted" note; `verify` on 0xD2F6…0e14 still consistent (0.002). Verify: numbers in HANDOFF.md.
- [ ] 3.2 Docs: `README.md` (Cosmos-side section: rewards counted, what is still not read; roadmap line), `openspec/docs/architecture.md` (store v27), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: rules and limits named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-xrpl-evm-staking-rows --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
- Later, if wanted: block end events (matured unbondings, deposit refunds) through the CometBFT RPC.
