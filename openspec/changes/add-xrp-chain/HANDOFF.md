# HANDOFF — add-xrp-chain

Branch `feat/xrp-chain` off main f238dd7. One commit per task.

## State

- Proposal, design, tasks and spec deltas written 2026-11-29 (new `xrp-ledger`;
  deltas to `network-access`, `address-labels`, `thorchain-swaps`).
- Owner chose XRP only for 4.9 in this change.
- Next: wait for the owner's go-ahead, then task 1.1.

## Facts checked live (2026-11-29)

- xrplcluster.com `account_tx`: 1,000 rows per page with `marker`, history from
  ledger 32,570; `api_version` 2 row shape `tx_json`/`meta`/`hash`/`close_time_iso`.
- rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh: `requireDestinationTag` true, 18,500 XRP.
- Labels: OFAC XRP 1 address, GraphSense 2, Binance PoR 32 on network `XRP`.
