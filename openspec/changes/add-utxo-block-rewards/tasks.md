# Tasks

## 1. Parsing

- [x] 1.1 `_from_blockcypher` marks the coinbase input (`output_index` −1) as `is_coinbase` with its script; `coinbase_pool` takes the chain and matches payout addresses on Bitcoin only. Verify: selftest with fixtures of a Dogecoin coinbase (BlockCypher shape, tx `ac7f36d3…`), a Bitcoin Cash coinbase (Haskoin shape, tx `4755fd97…`, tag "Rabid Pool") and a Litecoin coinbase (Esplora shape) whose tag is in the stored pools.
- [x] 1.2 `transfers()` makes coinbase rows on ltc, doge and bch; store v22 re-reads their rows. Verify: selftest on rows, `verify` totals of the fixtures, funder "newly mined coins", profile "Block rewards" line, upgrade from v21 keeps btc rows, offline round-trip.

## 2. Checks and docs

- [x] 2.1 Live check: `chainrecon verify bitcoincash:qpsjfuc0kk2rl87psshthfn8c4p8kml0lczcghr586 --chain bch` is VERIFIED (received 5.01622419 BCH or its value at the time); one Litecoin and one Dogecoin pool payout address with `verify` and `profile`. Write the results in HANDOFF.md.
- [ ] 2.2 Docs: README (block rewards on four chains, tag-only naming, Dogecoin merge mining in Limits; roadmap item removed), architecture (store v22), `ЛОКАЛЬНІ-ЗМІНИ.md`. Full checks: selftest offline with no keys, 0 failed; `openspec validate add-utxo-block-rewards --strict`; `openspec validate --specs --strict`; reference cases unchanged.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
