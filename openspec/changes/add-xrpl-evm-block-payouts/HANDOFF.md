# Handoff — add-xrpl-evm-block-payouts

Branch `feat/xrpl-evm-block-payouts` off main c1ed6bb. Owner said "Так, починай" 2026-12-04.

Live facts (2026-12-04) in proposal.md and design.md. cosmos-rpc.xrplevm.org balances over two nodes: the same `block_search` gave 38 blocks (lowest 1589172) or 27 (lowest 3277622); `block_results` for an old height fails on one node with "height N is not available, lowest height is 3199201". Hence a full search every run and a retry of unavailable blocks (design decision 4). Other chain-registry RPCs (Cumulo, Polkachu) answer even fewer blocks; not used.

## 1.1 done
`config.py`: `cosmos.rpc` = https://cosmos-rpc.xrplevm.org. `fetchers/cosmos.py`: `_rpc` (JSON-RPC GET, errors name the host, `BlockUnavailable`), `block_search` (desc, 100 a page, stop height, page cap), `account_blocks` (recipient + sender, merged), `block_events` (finalize events, 3 tries on unavailable). `ibc.py`: `parse_block` (transfer events touching the account, money denoms only, kind by module, hash `block:<h>` / `block:<h>#n`), `is_block_hash`, `block_height`. Fixtures: `block-search-ethm1z4f0.json` (38 blocks), `block-results-8796368.json`, `block-results-3611758.json`. Selftest section 306 (`account_blocks`/`block_events` stubbed globally, real ones as BLOCKS_REAL / BLOCK_EVENTS_REAL); 2642/0.

## 1.2 done
`store.py` v28: tables `cosmos_blocks` (chain, address, height, payload) and `cosmos_block_reads` (state, detail); `cosmos_blocks_put/load`, `cosmos_block_read_put/get`; upgrade adds tables only. `ibc.py`: `_read_blocks` (full search every run, `block_results` only for heights not stored, cap `MAX_BLOCKS` 100, unavailable blocks skipped and not stored, state read/cut/failed/offline), called from `read()` in every branch; status carries `blocks`; `status()` from the store adds the stored block read; `open_pending(st)` = pending unless the block read is `read` (for 2.1). Selftest section 307; sections 303/305 version checks now `>=`. 2652/0.

## 2.1 done
`ibc.status_note`: block read `cut` → "N block(s) with payouts without a transaction not read yet (… over the cap …; … not held by the node that answered); run again", `failed` → "payouts without a transaction not read from cosmos-rpc.xrplevm.org: …"; the pending part only through `open_pending` (none once blocks are read). `verify.py` keys the Cosmos note off `open_pending` and block state cut/failed. Step trace: `module_text` says "Governance deposit refunded" for a refund and "(paid in block H, no transaction)" for block rows. Links: `chains.tx_url` and the page's `txUrl` send `block:H[#n]` to https://explorer.xrplevm.org/block/H. `NOT_PAYMENTS` already covers the module kinds; plain block rows are ordinary transfers. Selftest section 308; 2661/0.
