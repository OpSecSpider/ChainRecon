# Handoff — add-thorchain-swaps

Phase-4 item 4.16 of the archived change `2026-11-19-add-open-attribution-sources`. Branch `feat/thorchain-swaps` off `main` 2d4839f. Archived 2026-11-28: `openspec/specs/thorchain-swaps/spec.md` created (7 requirements, Purpose written by hand), `network-access` "Known hosts only" updated; merged into `main` the same day.

## State (2026-11-28)

All tasks done. Commits: proposal 2dec2e1; code and selftest for 1.1–3.3 1d517e0; docs 51a16ba; this file and the ticks in the next commit. Selftest **1761 passed, 0 failed** (offline, no keys); `openspec validate add-thorchain-swaps --strict` and `openspec validate --specs --strict` (23/23) pass. The owner's `transfers.sqlite` was upgraded to version 16 by the live run (no copy needed: nothing is deleted, native btc/ltc/doge records only made stale).

## Live facts (2026-11-28)

- `midgard.ninerealms.com`, `thornode.ninerealms.com`, `midgard.thorchain.network`: no DNS answer.
- `midgard.thorswap.net`: Cloudflare "Just a moment…" challenge — not bypassed.
- `https://gateway.liquify.com/chain/thorchain_midgard/v2`: keyless; THORChain developer docs state 50,000 requests/day per IP. `/v2/actions?txid=` matches the inbound and the outbound hash; `toTimestamp` is refused (400); `nextPageToken` = height × 10^10 reads before a height; history back to 2021.
- THORNode on the same gateway (`/chain/thorchain_api/thorchain/inbound_addresses`) has no archive state: `?height=` answers "no commit info found" or 503 "No archive nodes configured".

## Routers (task 1.1)

`tools/refresh_thorchain_routers.py`: current routers from `inbound_addresses`; earlier ones from the contract whose log data holds the memo of two Midgard deposits sampled every 750,000 THORChain blocks. publicnode.com refuses archive receipts on BSC and Base ("Archive requests require a personal token"); `bsc-dataseed.bnbchain.org` and `mainnet.base.org` serve them. Result:

| chain | router | seen | deposits checked |
|---|---|---|---|
| eth | `0xc145990e84155416144c532e31f89b840ca8c2ce` | 2021-07-16 – 2021-12-15 | 2 |
| eth | `0x3624525075b88b24ecc29ce226b0cec1ffcb6976` | 2022-03-27 – 2022-05-18 | 4 |
| eth | `0xd37bbe5744d730a1d98d8dc97c42f0ca46ad7146` | 2022-07-09 – now (current) | 35 |
| bsc | `0xb30ec53f98ff5947ede720d32ac2da7e52a5f56b` | 2023-10-21 – now (current) | 40 |
| base | `0x68208d99746b805a1ae41421950a47b711e35681` | 2025-02-13 – 2026-02-26 | 11 |
| base | `0x00dc6100103bc402d490aee3f9a5560cbd91f1d4` | 2026-04-21 – now (current) | 7 |

The run takes ~15 minutes; old Midgard pages filtered by pool sometimes time out (use `--timeout 120`, `--chain BSC`).

## Memo shapes checked live (task 1.2)

- Esplora (mempool.space), a BTC deposit: `OP_RETURN OP_PUSHBYTES_64 3d3a74723a…` → `=:tr:T…:524287100/0/0:-_/t1:0/80`, recognised as a deposit.
- BlockCypher, a DOGE deposit (`a53f7ef3…ab781`): output `script_type: null-data`, `data_string: "=:b:bc1q…:20411/0/0:-_/t1:0/80"` — kept by `_bc_out`.

## Live run (task 4.1, 2026-11-28)

A finished ETH→BTC swap picked from Midgard (height ≈ 28.7M) — its addresses are a private user's and are not written here. Requests counted per host by wrapping `requests`:

| command | hosts | time | result |
|---|---|---|---|
| `thorchain 0x<deposit hash>` | Midgard 1 (`txid` only) | — | swap line with the BTC payout tx and `continue there: chainrecon trace … --chain btc` |
| `trace <sender> --chain eth --depth 1 --branching 50` | Etherscan 2, CoinGecko 1, Midgard 2 (`txid` only; one swap already stored) | 2.5 s | 3 deposits under the router edge, each with its payout; router line instead of the bridge line |
| same with `--offline` | none | 0.0 s | the same 12 THORChain lines from `thorchain_swaps` |
| `trace <BTC payout address> --chain btc --direction in --depth 1` | mempool.space 8, CoinGecko 1, Midgard 1 | 3.0 s | 3 payouts from three different vault addresses show their ETH source; the vaults are not followed; one `OUT:` payout unknown to THORChain's Midgard |

No request to Midgard carried an address. The unknown payout (`71b1ace0…1a8b`, memo `OUT:6D899E…2540`) is in MAYAChain's Midgard (`midgard.mayachain.info`, queried by hand once): MAYAChain writes the same memos. The line now says "THORChain's Midgard has no record of this transaction; MAYAChain uses the same memos and is not covered".

Bybit: none of the 51 Ethereum addresses of FBI PSA 250226 (reference case `bybit-2025`) has a THORChain swap in Midgard (`actions?address=…&type=swap` count 0 for each, checked 2026-11-28); the exploiters' THORChain deposits came from other intermediaries. So the live check used a recent public swap instead of a cited Bybit one.

## Not done / later

- Tron and Solana deposits (memo in the transaction data / memo instruction) are not recognised.
- MAYAChain (same memos, its own Midgard at `midgard.mayachain.info`) — a natural follow-up: same parser, second host.
- The web UI's step trace does not show swap legs yet (edges in `build_graph` carry `thorchain` hashes for it).
- The payout is not verified on the destination chain automatically; the explorer link is given.
- A reference case seeded at a cited THORChain deposit would freeze one swap as a regression fixture.

## Workflow follow-up

- Archive the change and merge `feat/thorchain-swaps` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
