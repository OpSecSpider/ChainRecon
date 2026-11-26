# Handoff — add-tornado-linking

State on 2026-11-25 (stopped by the owner, to continue next day).

## Done

- Proposal approved by the owner ("Так, починай"). Data source: Etherscan `getLogs` (owner's choice).
- Task 1.1, partly:
  - **Papers read** (Tutela arXiv 2201.06811v1 §6; UZH arXiv 2510.09433v1 §IV — v3 withdrawn for reference errors). Rules and parameters are now in design.md decision 4, proposal and spec: gas price pre-London only, relayers removed; linked addresses ≥ 3 transfers (medium), 1–2 low; multi-denomination ≥ 3 deposits, ≥ 2 pools, 24 h windows, exact match; FIFO has no parameters in the paper (one-to-one, per pool and the window are ours). Neither paper reports precision.
  - **getLogs checked** (2026-11-25): rows carry address, topics, data, blockNumber, blockHash, timeStamp, gasPrice, gasUsed, logIndex, transactionHash, transactionIndex — no `from`. topic0 Deposit `0xa945e51eec50ab98c161376f0db4cf2aeba3ec92755fe2fcd388bdbbb80ff196`, Withdrawal `0xe9e508bad6d4c3227e881ca19068f099da81b5164dd6d62b2eaf1e8bc6c34931` (only these two in the pools). Withdrawal: relayer is topic 1; to, nullifierHash, fee in data.
  - **Gas price in logs is the effective price**: equal to `effectiveGasPrice` of the receipt for type-0 and type-2 transactions (6 rows of the 10 ETH pool from block 20,000,900). So `tornado-gas-price` stops at London (12,965,000).
  - Post-2024 deposits and withdrawals go to the router `0xd90e…f31b` (`to` of the transaction), so the router's `txlist` gives the sender of both.
  - **First event blocks**: 0.1 ETH 9,117,019; 1 ETH 9,117,802; 10 ETH 9,118,009; 100 ETH 9,162,622. Chain head at the time 26,494,876.
  - The 0.1 ETH pool's first 1,000 logs fall in 10 blocks (9,117,019–9,117,028): 500 deposits, 500 withdrawals.

## Measurement, interrupted

`measure_pools.py` (in this folder; reads `ETHERSCAN_API_KEY` from the environment, never writes it) pages each pool's logs oldest first with whole-block paging, then counts `txlist` of both routers and the four pools. Run it as:

    zsh -ic '.venv/bin/python3 -I openspec/changes/add-tornado-linking/measure_pools.py /tmp/out.json'

Stopped in the 0.1 ETH pool at block 23,179,429 after 73 requests and 133 s of request time: 38,580 deposits, 34,143 withdrawals so far. Etherscan answered a 1,000-row `getLogs` in about 2 s, not 0.22 s, so a full first sync is slower than the throttle alone suggests (rough estimate 15–25 min for all logs and txlists).

## Next

1. Run the measurement to the end (or measure only the remaining pools and txlists) and record per pool: deposits, withdrawals, post-London share, log pages; per router: tx count, pages; total requests and time. Decide the per-run cap default from it (500 may be about one full sync).
2. Commit 1.1, then 1.2 (1 ETH pool in `known.json`, `tornado.POOLS` with the deployment blocks above).
