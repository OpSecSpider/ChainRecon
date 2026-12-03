# Handoff — add-utxo-block-rewards

Branch `feat/utxo-block-rewards` off main 57c308b. One commit per task, not pushed.

## State

- Owner said "Так, починай" 2026-12-02.
- 1.1 BlockCypher coinbase input marked (`output_index` -1); `coinbase_pool(tx, pools, chain)` matches payout addresses on Bitcoin only; selftest 286.
- 1.2 coinbase rows on ltc/doge/bch; store v22 drops ltc/bch/doge rows; selftest 287 (2413/0).
- 2.1 live check (below).
- 2.2 docs (README block rewards on four chains + Limits, roadmap item removed; architecture v21/v22; ЛОКАЛЬНІ-ЗМІНИ). selftest 2413/0 without keys (reference cases unchanged), validate --strict, specs 32/32. All tasks done; next: archive (Purpose of mining-pools by hand: four chains), merge, push on the owner's word.

## Live findings, 2026-12-02 (no API keys)

- BCH: `verify bitcoincash:qpsjfuc0kk2rl87psshthfn8c4p8kml0lczcghr586 --chain bch` MISMATCH, received 1.92166568 vs 5.01622419; off by 3.09455851 = coinbase tx `4755fd97a900bd58a7352259b9c1316ed8d49f7eb0634b8acdd7d0c58ae91794` (block 979,999, script text "Rabid Pool SOLO"). Haskoin input: `coinbase: true`, `sigscript`, `address`/`value` null.
- DOGE: BlockCypher tx `ac7f36d3853cf42cad54d4130d77f0a6aea7d5885c9d95fc764db7dddcd0ae6e` (block 6,482,132): input `{"output_index": -1, "script": "03d4e8620101", "script_type": "empty"}`, no `output_value`; one output 10,003.12380031 DOGE to `DTZSTXecLmSXpRGSfht4tAMyqra1wsL7xb`. Script is the height only (merge mining).
- LTC: litecoinspace.org answered 504/525 on `/api/tx/…` during the check; its `/api/v1/mining/pools/1w` worked (F2Pool, AntPool, ViaBTC, Litecoinpool.org, …). Coinbase shape expected to be Esplora's (`is_coinbase`); confirm in 1.1.

## Live check after 1.2, 2026-12-02 (no API keys)

| Command | Before | After |
|---|---|---|
| `verify bitcoincash:qpsjfuc0kk2rl87psshthfn8c4p8kml0lczcghr586 --chain bch` | MISMATCH, received 1.92166568 vs 5.01622419 | VERIFIED, received 5.01622419, sent 1.27652164 (both = Haskoin) |
| `profile … --chain bch` | no line | "Block reward (unknown miner): 1, total 3.09455851 BCH" — "Rabid Pool" is not in mempool's list |
| `verify DTZSTXecLmSXpRGSfht4tAMyqra1wsL7xb --chain doge` | — | partial view (409,197 txs, newest 200 read), 51 rows: 49 block rewards, 2 payments |
| `--offline profile DTZSTX… --chain doge` | — | "Block reward (unknown miner): 49, total 490403.64271573 DOGE" (merge-mined, no tag) |

Litecoin: not checked live. litecoinspace.org was stuck all day: tip block 3,222,957 (about 12 h old), `/api/tx/…` and `/api/address/…/txs` answer 525/504. The Litecoin path is the Esplora one Bitcoin uses, covered by selftest 286/287. Re-check `verify` on a Litecoin pool payout address when the site is back.
