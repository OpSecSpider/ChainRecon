# Handoff — add-xrpl-evm-block-payouts

Branch `feat/xrpl-evm-block-payouts` off main c1ed6bb. Owner said "Так, починай" 2026-12-04.

Live facts (2026-12-04) in proposal.md and design.md. cosmos-rpc.xrplevm.org balances over two nodes: the same `block_search` gave 38 blocks (lowest 1589172) or 27 (lowest 3277622); `block_results` for an old height fails on one node with "height N is not available, lowest height is 3199201". Hence a full search every run and a retry of unavailable blocks (design decision 4). Other chain-registry RPCs (Cumulo, Polkachu) answer even fewer blocks; not used.

## 1.1 done
`config.py`: `cosmos.rpc` = https://cosmos-rpc.xrplevm.org. `fetchers/cosmos.py`: `_rpc` (JSON-RPC GET, errors name the host, `BlockUnavailable`), `block_search` (desc, 100 a page, stop height, page cap), `account_blocks` (recipient + sender, merged), `block_events` (finalize events, 3 tries on unavailable). `ibc.py`: `parse_block` (transfer events touching the account, money denoms only, kind by module, hash `block:<h>` / `block:<h>#n`), `is_block_hash`, `block_height`. Fixtures: `block-search-ethm1z4f0.json` (38 blocks), `block-results-8796368.json`, `block-results-3611758.json`. Selftest section 306 (`account_blocks`/`block_events` stubbed globally, real ones as BLOCKS_REAL / BLOCK_EVENTS_REAL); 2642/0.
