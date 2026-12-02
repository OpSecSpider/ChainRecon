# Tasks

## 1. Parsing

- [x] 1.1 Script type for every input and output: Esplora `scriptpubkey_type`; Haskoin from `pkscript` (P2PK, multisig, OP_RETURN, else nonstandard); BlockCypher `script_type` (check one live P2PK output for a derived address). `_in_pairs` / `_out_pairs` yield `script:<type>` for address-less entries with value > 0. Verify: fixtures of tx `f4184fc5…` (P2PK out), `ea44e972…` (P2PK in), a bare-multisig and a valued OP_RETURN output, in Esplora and Haskoin shape.
- [x] 1.2 `transfers()`: shares and fee over all inputs and outputs; rows to and from `script:<type>` with `kind` `script` and `script_type`; a spend that pays only script outputs still makes rows. Verify: selftest, where the received and sent sums of the fixtures equal the chain's figures and `fee_share` equals the real fee.

## 2. Views and store

- [x] 2.1 `script` among the non-payment kinds (`heuristics.NOT_PAYMENTS`, `chains.py`); profile and web side panel show "Paid to / From <TYPE> outputs" lines; trace, graph, clusters and funder skip them; funder names a P2PK origin when it is the earliest row. Verify: selftest on profile, trace, graph JSON, funder.
- [x] 2.2 Store v21: re-read btc, ltc, bch, doge rows; `--offline` shows stored script rows (type taken from the `script:<type>` party, no new column). `/api/transfers` carries `kind` and `script_type`; the CSV export is the graph edge list, which has no script rows. Verify: selftest on upgrade from v20 and on an offline round-trip.

## 3. Checks and docs

- [ ] 3.1 Live check: `chainrecon verify 15kDhRAcpgsugmh6mQsTcCHdvbsuYncEEV --chain btc` is VERIFIED (received 104.63018456), plus the BCH address of 2026-12-01 if it can be found again. Write the result in HANDOFF.md.
- [ ] 3.2 Docs: README (verify, rows without an address), architecture (store v21), `ЛОКАЛЬНІ-ЗМІНИ.md` with 4.4 and 4.1 closed and the reason. Full checks: selftest offline with no keys, 0 failed; `openspec validate fix-addressless-scripts --strict`; `openspec validate --specs --strict`.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
