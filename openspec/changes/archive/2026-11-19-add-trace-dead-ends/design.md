# Design

## Context

`trace._expand` and `trace.build_graph` already stop at labelled exchanges, mixers, bridges and DEXes, at off-ramp deposit addresses (heuristic) and at CoinJoin rounds (heuristic, add-coinjoin-detector). Every other address is "unknown" and its outflows are followed. Bitcoin history comes from mempool.space Esplora (`/address/<a>/txs`), whose transaction JSON gives per input `prevout.scriptpubkey_type`, `witness`, `inner_witnessscript_asm` and `sequence`, and per transaction `locktime`. That is enough to see how a P2WSH output was spent without another request. Transfer rows are stored in `store.sqlite` (`user_version` 8 after the CoinJoin change).

## Goals / Non-Goals

**Goals:**
- Recognise Lightning channels and COMIT-style BTC→XMR swap locks from data the trace already reads, plus one batched lookup for unspent channels.
- Stop the trail there with a heuristic finding, in tree, graph, case files, and offline.

**Non-Goals:**
- Following funds through a channel close to the peers, or matching a swap to Monero-side data.
- Taproot (simple taproot) channels and unannounced unspent channels: indistinguishable from single-key Taproot / any P2WSH.
- Litecoin MWEB peg-ins, swaps through instant-exchange services, Lightning on Litecoin.
- A generic "unspent balance" marker for leaves; leaves stay as they are.

## Decisions

1. **Recognition from the spending witness script.** `deadend.detect(address, txs)` looks for an input that spends `address` (P2WSH) and parses `inner_witnessscript_asm`:
   - `OP_PUSHNUM_2 OP_PUSHBYTES_33 <k1> OP_PUSHBYTES_33 <k2> OP_PUSHNUM_2 OP_CHECKMULTISIG` with `k1 < k2` (BOLT 3 sorts the funding keys) → `lightning-channel`. `high` when the spending tx has `locktime >> 24 == 0x20` and that input's `sequence >> 24 == 0x80` (BOLT 3 commitment transaction), else `medium` (cooperative close; a BIP67 2-of-2 multisig wallet looks the same, hence medium).
   - `OP_PUSHBYTES_33 <A> OP_CHECKSIGVERIFY OP_PUSHBYTES_33 <B> OP_CHECKSIG` → `xmr-atomic-swap`, `medium`. Source: eigenwallet/core `swap-core/src/bitcoin.rs`, `MINISCRIPT_TEMPLATE = "c:and_v(v:pk(A),pk_k(B))"` wrapped in `Wsh`; the same template since comit-network/xmr-btc-swap. Medium because other 2-key protocols may use this miniscript too, and a cancelled swap (refund to the buyer) spends the same lock.
   Alternative considered: recognise channels by output type and amount alone (P2WSH with round amounts). Rejected: too many multisig wallets.

2. **Unspent channels through mempool.space's Lightning index.** For a btc P2WSH address with no spend in its history, `bitcoin.lightning_channels(txids)` calls `GET https://mempool.space/api/v1/lightning/channels/txids?txId[]=…` (≤150 txids per call, mempool backend `channels.routes.ts`) with the funding transaction ids; a channel at the output paying the address → `high`. Sent: transaction ids only (already public, and the same host already receives the address). Same pacing, cache and error rules as other mempool.space calls; a failure means "not recognised" with a warning, not an error. Not called with `--offline`, nor for Litecoin/Dogecoin. Alternative: 1ML or Amboss — new hosts and keys; rejected.

3. **Marks live on the address's own transfer rows.** `bitcoin.transfers(X)` classifies X once from the transactions it already read and sets `deadend` (method) and `deadend_confidence` on every row it returns. Rows keep `kind` unset, so counterparty views, balances and exports are unchanged (spec: "Transfer rows … otherwise unchanged"). The trace asks `deadend.of(address, chain)`, which reads `chains.transfers(address, chain)` — the same rows it reads next for outflows, so no extra request online and the stored marks offline. The funding txid(s) are the rows into X, the spending txid(s) the rows out of X.

4. **Trace and graph.** In `_expand`, after the label / off-ramp checks and before CoinJoin and outflows, a non-root recognised address gets one line (decision 5 wording) and returns; findings get `heuristics.mark({...}, method)` with `type` = method, `confidence`, `funding_txids`, `closing_txids`, `risk: 0`. In `build_graph` the node gets `terminal: True`, `deadend`, `confidence`, `kind: heuristic`, `txids`, and keeps its address id (unlike CoinJoin there is a real address to show). `export.py` and the web graph colour these nodes by the `deadend` field. The root is never stopped (spec scenario).

5. **Wording** comes from ChainRecon only: "Lightning channel (confidence X) — payments inside the channel are off-chain; trail ends here [heuristic: lightning-channel]" and "Monero atomic swap (confidence X) — the other side of the trade is on Monero; trail ends here [heuristic: xmr-atomic-swap]". `heuristics.METHODS` gets the two one-line assumptions.

6. **Store upgrade.** `user_version` 9 drops btc rows and `fetched` entries once, as step 8 did for CoinJoin. The mark is kept per address in a `deadends(chain, address, method, confidence)` table, not in transfer-row columns: the row A→X is shared by A and X (one content id), so a row column would show X's mark when A is loaded and be wiped when A is read again. `save` of an address's native history writes or deletes its entry (the latest read decides); `load` puts the mark on every row of that address, the same shape `bitcoin.transfers` returns.

7. **Fixtures.** `tools/refresh_deadend_fixtures.py` freezes given txids as Esplora JSON into `tools/fixtures/deadend/` (by hand only). Wanted: one force close, one cooperative close, one XMR swap lock spend, one 2-of-3 multisig spend, one non-sorted 2-of-2. If no real swap txid can be confirmed from a public source, the swap case uses a synthetic transaction built from the template and design.md says so.
   Outcome (task 1.2): the force and cooperative closes come from mempool.space's Lightning index (closing_reason 2 and 1), the 2-of-3 and unsorted 2-of-2 spends from a scan of blocks 976574–976575. No BTC→XMR swap txid could be confirmed from a public source, so the `xmr-swap` case is synthetic (eigenwallet template, keys G and 2G) and marked `synthetic` in `index.json`.

## Risks / Trade-offs

- [BIP67 2-of-2 multisig wallets closed cooperatively look like channels] → confidence `medium`, the finding says it is a heuristic and gives the txids.
- [A cancelled/refunded swap looks like a completed one] → `medium`; finding lists the spending txid for manual check.
- [Lightning index covers only announced channels] → private open channels are missed; documented as a non-goal.
- [One more request per unspent P2WSH leaf] → batched, cached in the store with the rows, skipped offline.
- [Bitcoin refetch on upgrade] → same cost users already paid for CoinJoin; once.

## Migration Plan

Store step 9 on first open; no user action. Rollback: an older ChainRecon ignores the extra columns (SELECT names its columns).
