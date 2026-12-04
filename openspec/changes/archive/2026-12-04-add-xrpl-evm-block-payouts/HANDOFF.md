# Handoff — add-xrpl-evm-block-payouts

Branch `feat/xrpl-evm-block-payouts` off main c1ed6bb. Owner said "Так, починай" 2026-12-04.

Live facts (2026-12-04) in proposal.md and design.md. cosmos-rpc.xrplevm.org balances over two nodes: the same `block_search` gave 38 blocks (lowest 1589172) or 27 (lowest 3277622); `block_results` for an old height fails on one node with "height N is not available, lowest height is 3199201". Hence a full search every run and a retry of unavailable blocks (design decision 4). Other chain-registry RPCs (Cumulo, Polkachu) answer even fewer blocks; not used.

## 1.1 done
`config.py`: `cosmos.rpc` = https://cosmos-rpc.xrplevm.org. `fetchers/cosmos.py`: `_rpc` (JSON-RPC GET, errors name the host, `BlockUnavailable`), `block_search` (desc, 100 a page, stop height, page cap), `account_blocks` (recipient + sender, merged), `block_events` (finalize events, 3 tries on unavailable). `ibc.py`: `parse_block` (transfer events touching the account, money denoms only, kind by module, hash `block:<h>` / `block:<h>#n`), `is_block_hash`, `block_height`. Fixtures: `block-search-ethm1z4f0.json` (38 blocks), `block-results-8796368.json`, `block-results-3611758.json`. Selftest section 306 (`account_blocks`/`block_events` stubbed globally, real ones as BLOCKS_REAL / BLOCK_EVENTS_REAL); 2642/0.

## 1.2 done
`store.py` v28: tables `cosmos_blocks` (chain, address, height, payload) and `cosmos_block_reads` (state, detail); `cosmos_blocks_put/load`, `cosmos_block_read_put/get`; upgrade adds tables only. `ibc.py`: `_read_blocks` (full search every run, `block_results` only for heights not stored, cap `MAX_BLOCKS` 100, unavailable blocks skipped and not stored, state read/cut/failed/offline), called from `read()` in every branch; status carries `blocks`; `status()` from the store adds the stored block read; `open_pending(st)` = pending unless the block read is `read` (for 2.1). Selftest section 307; sections 303/305 version checks now `>=`. 2652/0.

## 2.1 done
`ibc.status_note`: block read `cut` → "N block(s) with payouts without a transaction not read yet (… over the cap …; … not held by the node that answered); run again", `failed` → "payouts without a transaction not read from cosmos-rpc.xrplevm.org: …"; the pending part only through `open_pending` (none once blocks are read). `verify.py` keys the Cosmos note off `open_pending` and block state cut/failed. Step trace: `module_text` says "Governance deposit refunded" for a refund and "(paid in block H, no transaction)" for block rows. Links: `chains.tx_url` and the page's `txUrl` send `block:H[#n]` to https://explorer.xrplevm.org/block/H. `NOT_PAYMENTS` already covers the module kinds; plain block rows are ordinary transfers. Selftest section 308; 2661/0.

## 1.3 done (found in the live check)
First live run after 2.1: 0x1552… stayed MISMATCH because its history was fresh in the store and never re-read → v28 now also drops `fetched` for `xrplevm` (rows stay; decision 7; the owner's store was set back from 28 to 27 once so the real upgrade ran — v28 had only added empty tables). Next run: block rows came in but only 27 blocks (shorter RPC node), then with a merged search 38 blocks and an overshoot of +5592.40 XRP: cosmos-api.xrplevm.org also answers from two nodes (55 vs 42 txs sent; the stored read had 42 from 3312610 on, so 12 old deposits were missing). `fetchers/cosmos.py` `_paged`: probe totals with a one-entry page (≤4 asks until totals differ), page with re-asks while a page ends short of the largest total; `account_txs(totals=…)`: incremental stop only if stored total + new reach today's total, else full read; totals kept in `cosmos_reads.detail.totals`. Block note: `cut` no longer repeats the pending count; text names a short search. Selftest 301 and 306 rewritten with fake two-node hosts (`SERVE301`); 2668/0.

## 3.1 done (live, 2026-12-04)
`verify 0x1552ff9a8b8edc6017c52cff94845e63e0f5bf39 --chain xrplevm`:
- before (main c1ed6bb): MISMATCH, computed −17807.92198891, chain 1599.67321567 (off 19407.59520458), 80 transfers, note "25 staking/governance move(s) settle outside transactions (18000 XRP); not counted".
- after: CONSISTENT, computed 1599.99801109, chain 1599.67321567 (0.32479542 within the gas tolerance), 146 transfers, no Cosmos-side note. Cosmos read: totals sent 55 (oldest 1374198), recv 26; 63 deposits (43000 XRP) out; 38 block refunds (25000 XRP) in, among them 1000 XRP at 8796368, 500 at 6359612 and 4644560.
- One run met the shorter node on every re-ask of a block page (≈1 in 16): state `cut`, note "payouts without a transaction partly read (…); `chainrecon --fresh` (or a run after 24 h) reads them" — the note first said "run again", which does nothing while the history is fresh (24 h), so it now names `--fresh`; `chainrecon --fresh trace …` then gave `read`.
- `trace --depth 1`: only the three EVM payees (2000, 810.5834, 10 XRP); refunds are not counterparties.
`verify` 0xD255…f3af: CONSISTENT 9.96 = 9.96, 51 transfers. 0xD2F6…0e14: CONSISTENT 0.002 = 0.002, 9 transfers. Owner store now v28.

## 3.2 done
README: Cosmos-side section (block events, `block:` rows, caps, `--fresh`, two nodes), keys table and chains table name cosmos-rpc.xrplevm.org, limitations bullet, roadmap line now only Axelarscan. architecture.md: store v28, new block-payouts paragraph (`_paged`, totals), hosts table. ЛОКАЛЬНІ-ЗМІНИ.md: new section.

## 3.3 done
Selftest without keys 2668/0 (sections 301, 303, 305 adjusted; 306, 307, 308 new), `openspec validate add-xrpl-evm-block-payouts --strict` valid, specs 34/34. All tasks done, one commit each, nothing pushed. Next on the owner's word: archive (MODIFIED two requirements and ADDED one in `xrplevm-cosmos-side`, ADDED one in `network-access`), merge into main, push.
