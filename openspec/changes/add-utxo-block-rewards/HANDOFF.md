# Handoff — add-utxo-block-rewards

Branch `feat/utxo-block-rewards` off main 57c308b. One commit per task, not pushed.

## State

- Proposal written; waits for the owner's "так, починай". No task started.

## Live findings, 2026-12-02 (no API keys)

- BCH: `verify bitcoincash:qpsjfuc0kk2rl87psshthfn8c4p8kml0lczcghr586 --chain bch` MISMATCH, received 1.92166568 vs 5.01622419; off by 3.09455851 = coinbase tx `4755fd97a900bd58a7352259b9c1316ed8d49f7eb0634b8acdd7d0c58ae91794` (block 979,999, script text "Rabid Pool SOLO"). Haskoin input: `coinbase: true`, `sigscript`, `address`/`value` null.
- DOGE: BlockCypher tx `ac7f36d3853cf42cad54d4130d77f0a6aea7d5885c9d95fc764db7dddcd0ae6e` (block 6,482,132): input `{"output_index": -1, "script": "03d4e8620101", "script_type": "empty"}`, no `output_value`; one output 10,003.12380031 DOGE to `DTZSTXecLmSXpRGSfht4tAMyqra1wsL7xb`. Script is the height only (merge mining).
- LTC: litecoinspace.org answered 504/525 on `/api/tx/…` during the check; its `/api/v1/mining/pools/1w` worked (F2Pool, AntPool, ViaBTC, Litecoinpool.org, …). Coinbase shape expected to be Esplora's (`is_coinbase`); confirm in 1.1.
