# Proposal

## Why

ChainRecon says on every Bitcoin Cash cluster that "CashFusion and other CoinJoins are not detected on Bitcoin Cash", and keeps the cluster at confidence `medium` for that reason (add-bch-chain). The README roadmap lists CashFusion detection as open. This is a real gap: `cluster --chain bch` links every input of a CashFusion round as one owner, even though each round mixes coins of many wallets. A trace also follows the funds through a fusion as if its outputs were ordinary payments to strangers.

The CashFusion protocol marks its own transactions, so detection does not have to rely on a heuristic. Electron Cash (MIT, `electroncash_plugins/fusion/util.py` `tx_from_components`, `protocol.py` `FUSE_ID`) builds every fusion transaction with a first output of value 0 whose script is `OP_RETURN`, a 4-byte push `FUZ\0` (`46555a00`) and a 32-byte push of the session hash. Checked live on 2026-12-02 through Haskoin: tx `cbe2290b…3d917c42` (block 822,373) has 63 P2PKH inputs and 80 outputs, output 0 is `6a0446555a0020` + 32 bytes with value 0, and no two outputs share an amount. So the existing `equal-output` rule cannot see a fusion, and a separate rule keyed on the marker is needed.

## What Changes

- **New CoinJoin protocol `cashfusion`, confidence `high`**, on Bitcoin Cash only. A transaction is a CashFusion round when an output of value 0 has exactly the script `OP_RETURN <push 4: 46555a00> <push 32: session hash>` and the transaction has at least two inputs. The denomination is none, because fusion outputs are random amounts. The marker is fixed by the protocol, so no list of start heights is needed.
- **The generic `equal-output` rule runs on Bitcoin Cash as well** (confidence `medium`). It catches CashShuffle rounds (2019–2020) and other equal-amount joins. The Bitcoin-only rules (Wasabi, Whirlpool) stay Bitcoin-only.
- **Everything already built for Bitcoin CoinJoins applies to Bitcoin Cash rounds** without new code paths. Rows get `kind` `coinjoin` with the protocol and the confidence. A trace stops at the round as a terminal "CoinJoin (CashFusion, n tx) — trail obscured" step. Clustering skips the round's inputs and counts it. Case files list it as `heuristic: coinjoin`. It is never a label and never adds risk.
- **Bitcoin Cash clusters get the same confidence rule as Bitcoin:** `high` when every link came from a transaction with fewer than 20 distinct inputs, `medium` when any link came from a wider transaction that is not a recognised CoinJoin. The "not detected on Bitcoin Cash" reason and note go away. Litecoin and Dogecoin keep theirs.
- **Store version 24:** stored Bitcoin Cash transfer rows are read again so they carry the marks, and stored Bitcoin Cash common-input clusters are dropped. They may hold members that were linked through a fusion, and a later `cluster` run rebuilds them.

Not in scope: CashTokens, the CashFusion server's tier choice (the tier is not visible on chain), linking a fusion's outputs back to its inputs (the protocol is designed to make that impossible), and CoinJoin detection on Litecoin and Dogecoin.

**New network host:** none (Haskoin is already used). **No new API key, no new dependency, no new files under `~/.chainrecon`.**

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `coinjoin-detection`: Bitcoin Cash transactions are checked; new protocol `cashfusion`; clustering on Bitcoin Cash skips rounds; stored Bitcoin Cash rows are re-read.
- `address-clusters`: Bitcoin Cash clusters use the Bitcoin confidence rule.

## Impact

`coinjoin.py` (new rule, `PROTOCOLS`, a chain argument), `fetchers/bitcoin.py` (`transfers`, `co_inputs`, `cluster` call `detect` on bch), `cluster.py` (`_confidence`), `render.py` (`coinjoin_cluster_note`), `store.py` (v24), `selftest.py`, README, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`, `licenses-third-party/electron-cash/` (LICENSE-MIT and NOTICE: source of the marker format; no code copied).
