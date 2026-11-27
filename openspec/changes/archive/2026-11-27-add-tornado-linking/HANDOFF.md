# Handoff — add-tornado-linking

State on 2026-11-27: all tasks 1.1–4.3 done; selftest 1431/0, `openspec validate add-tornado-linking --strict` and `--specs --strict` pass. Not archived or merged.

## Done

- Proposal approved by the owner ("Так, починай"). Data source: Etherscan `getLogs` (owner's choice).
- Task 1.1, partly:
  - **Papers read** (Tutela arXiv 2201.06811v1 §6; UZH arXiv 2510.09433v1 §IV — v3 withdrawn for reference errors). Rules and parameters are now in design.md decision 4, proposal and spec: gas price pre-London only, relayers removed; linked addresses ≥ 3 transfers (medium), 1–2 low; multi-denomination ≥ 3 deposits, ≥ 2 pools, 24 h windows, exact match; FIFO has no parameters in the paper (one-to-one, per pool and the window are ours). Neither paper reports precision.
  - **getLogs checked** (2026-11-25): rows carry address, topics, data, blockNumber, blockHash, timeStamp, gasPrice, gasUsed, logIndex, transactionHash, transactionIndex — no `from`. topic0 Deposit `0xa945e51eec50ab98c161376f0db4cf2aeba3ec92755fe2fcd388bdbbb80ff196`, Withdrawal `0xe9e508bad6d4c3227e881ca19068f099da81b5164dd6d62b2eaf1e8bc6c34931` (only these two in the pools). Withdrawal: relayer is topic 1; to, nullifierHash, fee in data.
  - **Gas price in logs is the effective price**: equal to `effectiveGasPrice` of the receipt for type-0 and type-2 transactions (6 rows of the 10 ETH pool from block 20,000,900). So `tornado-gas-price` stops at London (12,965,000).
  - Post-2024 deposits and withdrawals go to the router `0xd90e…f31b` (`to` of the transaction), so the router's `txlist` gives the sender of both.
  - **First event blocks**: 0.1 ETH 9,117,019; 1 ETH 9,117,802; 10 ETH 9,118,009; 100 ETH 9,162,622. Chain head at the time 26,494,876.
  - The 0.1 ETH pool's first 1,000 logs fall in 10 blocks (9,117,019–9,117,028): 500 deposits, 500 withdrawals.

## Measurement (finished 2026-11-27)

`measure_pools.py` (this folder; reads `ETHERSCAN_API_KEY` from the environment, never writes it) pages each pool's logs oldest first over whole blocks. The 0.1 ETH pool was counted in two runs (stopped at block 23,179,429 on 2026-11-25, resumed 2026-11-27 with the earlier counts passed in).

| Pool | Deposits | Withdrawals | Log pages | Stored to block |
|---|---|---|---|---|
| 0.1 ETH | 77,996 | 71,363 | 77 + 73 | 26,504,888 |
| 1 ETH | 98,662 | 94,397 | 194 | 26,504,961 |
| 10 ETH | 80,587 | 78,266 | 160 | 26,503,970 |
| 100 ETH | 50,643 | 47,845 | 99 | 26,504,788 |
| **all** | **307,888** | **291,871** | **603** | |

Post-London share (block ≥ 12,965,000): 1 ETH 74 % of deposits, 10 ETH 76 %, 100 ETH 70 % (the 0.1 ETH figures cover only the resumed part, so are not given). So `tornado-gas-price` can apply to roughly a quarter of the deposits at most.

Time: 536 requests in 902 s on 2026-11-27 (about 1.7 s a call; Etherscan answers a 1,000-row `getLogs` slowly, the 0.22 s throttle is not the limit). Earlier run: 73 requests in 133 s.

**txlist count failed, and found a bug.** Every `txlist` call returned exactly 1,000 rows with `offset=10000`: Etherscan now caps `txlist` at 1,000 rows a call. The measurement script (and the 1.4 sync) took a page as full only at 10,000 rows, so it stopped after one page and would have moved the senders' cursor to the end. Fixed in the sync (`TXLIST_PAGE = 1000`). Checked the same day: `chains.py` EVM history paging uses `etherscan.MAX_OFFSET = 10000`; see "Open" below.

**Senders.** Samples of 6 deposits per era (1 ETH and 10 ETH pools) show who users called: the pools directly (blocks 9.2M, 10.5M), the old proxy `0x905b63ff…7601` (11.5M; it was missing from ROUTERS and from `known.json`, now added), the proxy `0x722122df…6967` (12.5M, 13.5M), the router `0xd90e2f92…f31b` (15.5M, 19M). Each proxy and the router emit `EncryptedNote(sender, bytes)` (topic0 `0xfa28df43db3553771f7209dcef046f3bdfea15870ab625dcda30ac58b82b4008`) once per deposit with the depositor in topic 1; notes are about half as many rows as their `txlist` (samples of 20,000 blocks: e.g. proxy at 12.5M 1,000 txs vs 724 notes; router at 15.5M 303 vs 76). The sync now reads depositors from the notes, plus the pools' own `txlist` for direct calls (design decision 2).

**Estimate of a full first sync:** about 603 event pages + note pages (≈ all pools' deposits including ERC-20 pools, a few hundred) + direct-call txlists (small) — roughly 900–1,100 requests, 25–30 minutes; with the default cap of 500 requests that is two or three runs. Measured for real in task 4.1.

## Open

- `etherscan.MAX_OFFSET = 10000` and EVM history paging: confirmed, and made its own change `fix-etherscan-page-size` (branch `fix/etherscan-page-size`, worktree `../chainrecon-etherscan-page-size`).

## Live check (task 4.1, 2026-11-27, owner's key and ~/.chainrecon)

| Run | Requests | Time | Result |
|---|---|---|---|
| 1 | — | 4 s | failed: Etherscan writes zero as `"0x"` (`logIndex` 0); 2 pages of the 0.1 ETH pool kept (1,799 events). Fixed (`_int`, `_block`). |
| 2 | 500 | 752 s | capped in the 10 ETH pool at block 26,385,607; 0.1 and 1 ETH pools complete. The report left out the pool it stopped in; fixed. |
| 3 | 455 | 746 s | "synced to block 26,505,145" — but the 10 ETH pool missed 1,018 events (see below) |
| repair | 19 | 24 s | 10 ETH pool complete: 80,587 deposits, 78,266 withdrawals, as measured |

**Etherscan answered an empty page mid-range.** In run 3, the 10 ETH pool's page from block 26,444,094 came back empty; the same request later returned 1,000 rows. The sync took it as the end and moved the cursor to the head, losing blocks 26,444,094–26,505,145. Fix: an empty page (logs or `txlist`) is asked again once, 2 s later, before it ends a list (`etherscan.EMPTY_RETRY_WAIT`); selftest 162 replays it. Repair of the owner's store: the 10 ETH events cursor and every senders cursor above it were set back to 26,444,076 (`UPDATE tornado_sync`), and one more sync read the gap (rows are `INSERT OR IGNORE`).

**Stored after the repair:** 599,807 events (deposits 307,891, withdrawals 291,916), 306,629 depositors; deposits without a sender: 0.1 ETH 92, 1 ETH 34, 10 ETH 11, 100 ETH 34 (171, 0.06 %). A full first sync: about 975 requests, about 25 minutes, two runs at the default cap.

**Size.** `transfers.sqlite` grew from 0.9 MB to 456 MB: `tornado_events` 163 MB plus its primary-key index 83 MB, `ix_tornado_tx` 46 MB, `ix_tornado_events` 44 MB, `ix_tornado_recipient` 21 MB; `tornado_senders` 52 MB plus 26 + 18 MB. Hex strings (tx, note, addresses, pool) stored as text are most of it. Not reduced in this change; options for the owner below.

**`tornado link`, offline:**
- Ronin: the exploiter `0x098b…2f96` made no deposit itself; its intermediary `0x1bf5…d8d6` made the 33 deposits of 100 ETH the reference case shows (block 14,581,331 and on, through the router). All 33 are stored with that sender. Every one: "no linking evidence; nearest withdrawals by time order" (FIFO only), 1,000 withdrawals scored each, 35,165 more in the 30-day windows not scored. First run took 52 s; after batching the per-candidate queries, checking the multi-denomination sender side first and indexing events by tx: 4.9 s, same output.
- An address found by an address-match query (a deposit after block 20M into the 0.1 ETH pool, a withdrawal to the same address within 20 days): 1 deposit, 2 withdrawals; the top candidate is `tornado-address-match`, high, 0.6 h after the deposit. 4.2 s.

## Open for the owner

- **Table size (456 MB).** Options: `WITHOUT ROWID` tables (drops the duplicate primary-key indexes, about −110 MB), drop `note` (not used by any method, about −40 MB), store the pool as its catalogue index instead of its address. Each needs a rebuild of the stored tables (or a fresh sync).

## Merge with main (task 4.4, 2026-11-27)

`main` (with `fix-etherscan-page-size`) merged into the branch. Conflicts: `selftest.py` (both added sections 161–163; main's keep their numbers, Tornado's are now 164–171) and `ЛОКАЛЬНІ-ЗМІНИ.md` (both sections kept, main's first). Follow-up done: `tornado.TXLIST_PAGE = etherscan.MAX_OFFSET`; `etherscan.log_pages` and the sync's `txlist` loop use `etherscan.maybe_full`, so a page of 900–999 rows is read on from instead of ending the stream. New selftest 172 (fails without the change: 998 of 2,405 logs, 9 of 25 depositors). Selftest 1453/0. The owner's stored sync was made before this change. Its 10 ETH pool matched the 1.1 measurement after the repair; the other streams were not re-counted, so a stream that ended on a 900–999-row page would still miss rows. Not checked live; a re-count per pool would settle it.
