# Handoff — add-mayachain-swaps

Follow-up of `add-thorchain-swaps` (4.16). Branch `feat/mayachain-swaps` off `main` 40fcdf0.

## State (2026-11-28)

All tasks done. Commits: proposal d38e240; code and selftest for 1.1–3.2 7198b60; docs, legend fix, this file and the ticks in the next commit. Selftest **1807 passed, 0 failed** (offline, no keys); `openspec validate add-mayachain-swaps --strict` and `openspec validate --specs --strict` (24/24) pass. The owner's `transfers.sqlite` was upgraded to version 17 by the live run (one `ALTER TABLE … ADD COLUMN`; nothing deleted).

## Live facts (2026-11-28)

- `https://midgard.mayachain.info/v2`: keyless, Cloudflare in front without a challenge; same API as THORChain's Midgard. `gateway.liquify.com/chain/mayachain_midgard` answers 403 "Chain not publicly accessible".
- `https://mayanode.mayachain.info/mayachain/inbound_addresses`: routers ETH `0xe3985e6b61b814f7cdb188766562ba71b446b46d`, ARB `0x700e97ef07219440487840dc472e7120a7ff11f4`; vaults BTC, DASH, ZEC, ADA, THOR (halted).
- Units (task 2.2), from the `inPriceUSD`/`outPriceUSD` each swap carries: `MAYA.CACAO` 1e10 (1.678 ZEC × $738.53 = $1,239 → 148,100,434,162,396 raw CACAO at $0.08364 = 14,810 CACAO), `MAYA.MAYA` 1e4 (pool `nativeDecimal: 4`; 5 MAYA ≈ $11.7 ↔ 135.2 CACAO). External assets 1e8 (5.0355 MAYA ↔ 0.00687 ETH at $1,730 checks out).
- MAYAChain names affiliates by short names (`ej`, `_/t1`) and flags the `out` entry `"affiliate": true`.
- Most recent actions are trade-asset (`~`) swaps between `maya1…` accounts; `refund` actions may be `pending` with no `out` and a reason.

## Routers (task 1.1)

`tools/refresh_thorchain_routers.py --protocol mayachain --write --timeout 120`, heights 1 to 19,469,436, one sample every 750,000 blocks, 2 deposits each; receipts from `ethereum-rpc.publicnode.com` and `arb1.arbitrum.io/rpc` (Arbitrum's public RPC served archive receipts). The oldest ARB samples (before ~2024-05) had no deposits.

| chain | router | seen | deposits checked |
|---|---|---|---|
| eth | `0xe3985e6b61b814f7cdb188766562ba71b446b46d` | 2023-06-16 – now (current) | 31 |
| arbitrum | `0x700e97ef07219440487840dc472e7120a7ff11f4` | 2024-05-03 – now (current) | 31 |

The file now has `sources` per protocol and `fetched_by_protocol`; each router names its `protocol`.

## Live run (task 4.1, 2026-11-28)

A public BTC→ETH MAYAChain swap picked from Midgard's latest actions (height 19,469,297); its addresses are a private user's and are not written here. Requests counted per host by wrapping `requests.Session.request`:

| command | hosts | time | result |
|---|---|---|---|
| `mayachain <BTC deposit hash>` | MAYAChain Midgard 1 (`txid`) | 0.3 s | `MAYAChain swap: 0.0016706 BTC → 0.05953971 ETH to 0x… on eth, tx 9CC97DE71018… (success, streaming)` and `continue there: chainrecon trace 0x… --chain eth` |
| `trace <BTC sender> --chain btc --depth 1 --branching 50` (MAYAChain rows removed from the table first) | mempool.space 1, Liquify (THORChain) 1, MAYAChain Midgard 1 — `txid` only | 1.3 s | THORChain: no record → MAYAChain: the swap; "MAYAChain vault — not followed" |
| same with `--offline` | none | 0.1 s | the same lines from `thorchain_swaps` |
| `trace <ETH recipient> --chain eth --direction in --depth 1 --branching 50` | Etherscan 2, MAYAChain Midgard 1 (`txid`; the other payout already stored) | 1.4 s | edge from `MAYAChain: Router` with two "came from a MAYAChain swap" lines (BTC sources) |

No Midgard request carried an address. The trace legend said "THORChain swap = THORChain's own record"; changed to "THORChain/MAYAChain swap = the protocol's own record".

Bybit: none of the 51 Ethereum addresses of FBI PSA 250226 (ic3.gov/PSA/2025/PSA250226) has a MAYAChain swap (`/v2/actions?address=…&type=swap` count 0 for each, 51 requests, no errors), as for THORChain.

## Not done / later

- Chainflip (another cross-chain swap protocol) is still not covered.
- Tron and Solana memos (THORChain) are still not recognised.
- The web UI's step trace does not show swap legs of either protocol.
- A `THOR.RUNE` payout from MAYAChain is shown as a leg on THORChain; it is not looked up on THORChain's Midgard automatically.

## Workflow follow-up

- Archive the change and merge `feat/mayachain-swaps` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
