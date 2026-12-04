# Proposal

## Why

Follow-up left by add-xrpl-evm-staking-rows: on XRPL EVM some coins reach an account without any transaction. A governance deposit is refunded, a matured undelegation is paid out, a community-pool spend is paid, all in the block's end events. Tx search never returns these. Today ChainRecon counts the deposits and undelegations it saw going out and writes a note "N staking/governance move(s) settle outside transactions (X XRP); not counted", so `verify` stays short by that amount.

Checked live on 2026-12-04:

- **The chain's CometBFT RPC indexes block events.** `https://cosmos-rpc.xrplevm.org` (network `xrplevm_1440000-1`, CometBFT 0.38.22, no key) answers `block_search?query="transfer.recipient='ethm1…'"` and `transfer.sender='ethm1…'` with the blocks whose end events move coins for that account, and `block_results?height=H` gives those events (`finalize_block_events`, attribute `mode: EndBlock`).
- **Real refunds are there.** The proposer `ethm1z4f0lx5t3mwxq9799nlefpz7v0s0t0eed7w3w8` (0x1552ff9a8b8edc6017c52cff94845e63e0f5bf39) has 38 such blocks, from height 1589172 to 8796368. They include deposit refunds from the governance module `ethm10d07y265gmmuvt4z0w9aw880jnsr700jpva843` of 1000 XRP (height 8796368, proposal 40) and 500 XRP (heights 6359612, 4644560). No block search finds transfers *sent* by that account.
- **Other payers seen in end events:** the unbonding pool `ethm1tygms3xhhs3yv487phx3dw4a95jn7t7l64muvp` (8 blocks, only in `poa` so far), the distribution module (3 blocks, e.g. 563.3694 XRP to `ethm1y69ary732dmngmj2g2e8m2ssedugya4mvh4nlx` at 4644560, a community-pool spend), and a `poa` transfer when a validator is added.
- **History reaches back.** The node's `earliest_block_height` is 3199201 (2025-11-20), but `block_search` and `block_results` still answer for height 1589172. Search pages hold at most 100 blocks. A `block.height` condition in the query returned nothing, so newer blocks are found by ordering, not by a height filter.

## What Changes

- **Payouts without a transaction become rows.** For an XRPL EVM address ChainRecon also asks the CometBFT RPC for blocks whose end events transfer coins to or from its `ethm1…` spelling, reads those blocks' events, and turns each `transfer` touching the account in XRP (or a known IBC denom) into a Cosmos-side row. The kind comes from the module account on the other end, as for message rows: `gov-deposit` (refund), `stake` (matured undelegation), `reward` (distribution, community-pool spend). Other payers give a plain row. `poa` moves are dropped.
- **The note shrinks to what is still unread.** When the block events were read, the "settle outside transactions" note is not given. When the RPC failed or the read was cut, the note stays as today and says why.
- **Stored and read incrementally.** Block payouts are kept per address. A later run searches again (the RPC's nodes answer differently) and reads only blocks not stored; `--offline` uses the store.
- **Both hosts' answers merged across their nodes (found in the live check).** cosmos-api.xrplevm.org and cosmos-rpc.xrplevm.org each answer from two nodes, one of which lacks entries older than about height 3.2M (55 or 42 transactions, 38 or 27 blocks for the same account). Searches now learn the largest total first and ask short pages again, and a stored Cosmos-side read that fell short is read again in full.
- **New host:** cosmos-rpc.xrplevm.org (keyless, only the `ethm1…` spelling and block heights are sent).

Not in scope: burned deposits (nothing reaches the account); unclaimed rewards; other Cosmos chains; any block event that does not move coins to or from the account.

Affected: `verify`, `trace`, `profile`, `export`, step trace on `xrplevm` (new rows, note text). No other chain changes.

**One new network host, no API key, no new dependency.** Store version +1 (two new tables; XRPL EVM fetch records dropped so stored addresses are read again, rows kept).

## Capabilities

### Modified Capabilities
- `xrplevm-cosmos-side`: end-block payouts read as rows; the note limited to payouts that could not be read.
- `network-access`: XRPL EVM block events through the chain's CometBFT RPC, keyless.

## Impact

`ibc.py` (block search, block events parse, note), `fetchers/cosmos.py` (paged searches over differing nodes), `config.py` (RPC host), `store.py` (v28: `cosmos_blocks`, `cosmos_block_reads`), `verify.py`, `steptrace.py` (block link), `web/index.html` (block link), `tools/fixtures/cosmos/` (recorded block answers), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
