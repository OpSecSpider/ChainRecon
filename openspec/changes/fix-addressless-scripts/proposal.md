# Proposal

## Why

Seen on 2026-12-01 during the add-bch-chain live check and reproduced on Bitcoin on 2026-12-02: `chainrecon verify 15kDhRAcpgsugmh6mQsTcCHdvbsuYncEEV --chain btc` reports MISMATCH. ChainRecon computes 44.62018456 BTC received, but the chain reports 104.63018456. The missing 60.01 BTC came from P2PK outputs. Example: tx `ea44e972…5aee708e` (block 92,240) spends Hal Finney's 10 BTC P2PK output from tx `f4184fc5…831e9e16` into this address.

On every UTXO backend, an output whose script has no address (P2PK, bare multisig, nonstandard, an OP_RETURN that carries value) has `scriptpubkey_address` empty: Esplora (mempool.space, litecoinspace.org) and Haskoin (`address: null`) were checked on the same transaction. `fetchers/bitcoin.py` `_in_pairs` / `_out_pairs` skip such inputs and outputs. In `transfers()` this leads to:

- **Incoming funded only by address-less inputs is dropped.** `total_in` is 0, so the transaction is skipped. That is the 60.01 BTC above.
- **Incoming funded partly by them is split wrongly.** The address's share is spread over the addressed inputs only, so they get credit for coins they did not put in.
- **Outgoing payments to address-less outputs disappear as payments.** Their value ends up in `fee_share`, because the fee is computed as addressed inputs minus addressed outputs. When the transaction pays only such outputs (plus change), it makes no row at all, so `verify` loses both the payment and the fee. This is the BCH case of 2026-12-01: 241 pre-fork spends to P2PK.

Profiles, flows, trace and reports built on these rows have the same gaps, so `verify` is not the only place that is wrong.

## What Changes

- **Address-less inputs and outputs become rows with a sentinel counterparty** `script:<type>`, where type is `p2pk`, `multisig`, `op_return` (value > 0 only) or `nonstandard`. Each row has `kind` `script` and `script_type`. This follows the coinbase rows (spec mining-pools): they count in balances, the store, `verify`, CSV and `/api/transfers`, but are never a counterparty, a trace or graph node, a cluster member or a funder. Profiles list them on a separate line, e.g. "Paid to P2PK outputs" or "From P2PK outputs".
- **Shares and fees use every input and output.** `total_in` and the fee include address-less inputs and outputs. The address's share and each funder's share are taken over all inputs, so `fee_share` is the real fee again.
- **Script type per backend.** Esplora gives `scriptpubkey_type`. For Haskoin the type is read from `pkscript`: a 33/65-byte push plus `OP_CHECKSIG` is P2PK, ending in `OP_CHECKMULTISIG` is multisig, `OP_RETURN` is op_return, anything else is nonstandard. BlockCypher (Dogecoin) gives `script_type`. It names P2PK keys by their derived address and indexes them there, so those keep that address (design, Risks).
- **Store version 21:** stored rows of btc, ltc, bch and doge are re-read on next use, like the coinbase change (version 19).
- **Roadmap:** phase-4 items **4.4** (Elliptic2, Kaggle Elliptic benchmarks) and **4.1** (Forta) are closed without work. Elliptic2's nodes are clusters (49M, features binned) and Kaggle Elliptic's transaction ids are anonymised, so neither can be joined to an address ChainRecon looks up. The address-level benchmark (Elliptic++) already exists as `tools/elliptic_benchmark.py`. Forta's labelled datasets are stale since 2023 and are already imported through wallet-attribution. Recorded in `ЛОКАЛЬНІ-ЗМІНИ.md`, like 4.2.

Not in scope: deriving the P2PKH address of a P2PK key, which would be a same-key lead. It would show an address whose own history does not contain the coins, so it needs its own design. Also out of scope: following a P2PK output to where it is spent, and CashTokens.

**New network host:** none. **No new API key, no new dependency, no new files under `~/.chainrecon`.**

## Capabilities

### New Capabilities
- `script-outputs`: UTXO inputs and outputs without an address are kept as `script:<type>` rows that count in totals and `verify` and are never counterparties.

### Modified Capabilities
None. The coinbase rule in `mining-pools` stays as it is; `script` joins `coinbase`, `coinjoin` and `dex` among the kinds that are not payments.

## Impact

`fetchers/bitcoin.py` (`_in_pairs`, `_out_pairs`, `_from_haskoin`, `_bc_out`, `transfers`, `change`), `heuristics.NOT_PAYMENTS`, `chains.py` (the same kind list), `render.py`, `steptrace.py`, `funder.py`, `store.py` (v21), `web/index.html`, export/report wording, `selftest.py`, README, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
