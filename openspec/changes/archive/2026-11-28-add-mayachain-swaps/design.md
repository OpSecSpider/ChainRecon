# Design — add-mayachain-swaps

## Context

`add-thorchain-swaps` built the whole path: marks from chain data (routers on EVM, OP_RETURN memos on btc/ltc/doge), a Midgard lookup by transaction hash, legs, statuses, caps, storage, findings of kind `link`. MAYAChain is a fork with the same memo grammar and the same Midgard API, so this change adds a second protocol to that path instead of a second module. Live facts are in the proposal (2026-11-28).

## Decisions

### 1. One module, a protocol table

`thorchain.py` gets a small table:

| protocol | Midgard default | env | method | label name | native chain prefix |
|---|---|---|---|---|---|
| `thorchain` | `https://gateway.liquify.com/chain/thorchain_midgard/v2` | `CHAINRECON_MIDGARD_URL` | `thorchain-midgard` | THORChain: Router | `thor1` |
| `mayachain` | `https://midgard.mayachain.info/v2` | `CHAINRECON_MAYA_MIDGARD_URL` | `mayachain-midgard` | MAYAChain: Router | `maya1` |

`lookup(tx_hash, protocol=None)`, `legs`, `swap_text` and `finding` take the protocol; everything else (statuses, caps, text cutting, escaping) is shared. The module name stays `thorchain.py` (renaming would touch every caller for no behaviour). `fetchers/midgard.py` takes the base URL per protocol and keeps its stop-after-failure state **per host**, so a MAYAChain outage does not stop THORChain lookups and the reverse.

### 2. Which protocol to ask

- **EVM router row:** the router entry names its protocol; only that Midgard is asked.
- **UTXO memo mark (btc, ltc, doge):** the memo does not say who wrote it, and vault addresses change at every churn, so ChainRecon does not guess from the address. Order: THORChain's Midgard; if it answers with no action for the hash, MAYAChain's Midgard with the same hash. A Midgard *failure* does not fall through (the line says not looked up with the error, as today), because "THORChain could not be asked" is not "THORChain has no record". Both answers empty → "neither THORChain's nor MAYAChain's Midgard has a record of this transaction", nothing stored.
- LTC and DOGE are not MAYAChain chains today; asking MAYAChain about them costs one request per unknown hash and would find nothing. They are still asked, so a future MAYAChain pool needs no code change; the cap bounds the cost.

What leaves the machine is unchanged in kind: during analysis only transaction hashes already marked from chain data, now possibly to a second host. No address under investigation is sent to either Midgard except by the explicit `thorchain ADDRESS` / `mayachain ADDRESS` commands.

### 3. Routers

`labels/thorchain_routers.json` entries gain `"protocol"`; entries without it (none after the refresh) mean `thorchain`. `tools/refresh_thorchain_routers.py --protocol mayachain` reads current routers from `mayanode.mayachain.info/mayachain/inbound_addresses` and earlier ones the same way as for THORChain: sample MAYAChain Midgard deposits on ETH and ARB across its history, read each deposit's receipt from a public RPC, take the contract whose log data holds the memo. Arbitrum archive receipts: try `arb1.arbitrum.io/rpc` and record which host served them in HANDOFF.md. Labels: curated `bridge`, "MAYAChain: Router", entity from GraphSense's ActorPack if it has a MAYAChain actor (checked in task 1.1), else none. `EVM_ROUTER_CHAINS` becomes the set of chains present in the file (eth, bsc, base, arbitrum).

### 4. Legs for MAYAChain

Same parser, a MAYAChain asset map:

- `ETH.*` → eth, `ARB.*` → arbitrum, `BTC.BTC` → btc: read by ChainRecon, a "trace on" command is printed.
- `DASH`, `ZEC`, `ADA`, `KUJI`, `XRD`: kept by name with "not read by ChainRecon".
- `THOR.RUNE` with a `txID`: a leg on THORChain (`thor1…`), not read; the line names it. No automatic second lookup on THORChain.
- `MAYA.CACAO`, `MAYA.MAYA`, trade assets (`~`) and anything to a `maya1…` address with no outbound `txID`: "stays on MAYAChain at maya1…", no command.
- Amount units: Midgard uses 1e8 for external assets. MAYAChain's own assets differ, checked live in task 2.2 from the `inPriceUSD`/`outPriceUSD` each swap carries: `MAYA.CACAO` is 1e10 (1.678 ZEC at $738.53 = $1,239 paid 148,100,434,162,396 raw CACAO at $0.08364 → 14,810 CACAO), `MAYA.MAYA` is 1e4 (pool `nativeDecimal: 4`; 50,000 raw MAYA paid 135.2 CACAO ≈ $11.7 at $2.33 per MAYA). The divisors are per protocol, so the same asset string read from THORChain keeps 1e8.
- Affiliate payouts: MAYAChain names the affiliate by a short name (`ej`, `_/t1`) rather than an address and flags the `out` entry with `"affiliate": true`; that flag puts it apart as a fee.
- `refund` actions with status `pending` and no `out` (seen live, e.g. "emit asset … less than price limit") are shown as "refund pending (<reason>)".

### 5. Storage

`thorchain_swaps` gains `protocol TEXT NOT NULL DEFAULT 'thorchain'` (one `ALTER TABLE`, store version 16 → 17; existing rows keep their meaning). A stored row answers for its hash regardless of which protocol is asked first, so a MAYAChain swap found once is never re-asked of THORChain. Marks are unchanged (they say deposit/payout, not who). Not-found answers are still not stored.

### 6. Output

- `trace` / `--direction in`: the same lines with the protocol's name; the router node of either protocol is not expanded.
- `crosschain`: one section "THORChain and MAYAChain swaps (protocol records)", each line naming its protocol, before the bridge-timing guesses.
- `report`/`investigate`/case files: under "Cross-chain links", method `mayachain-midgard`, source "MAYAChain's own record of the swap, read from Midgard (<host>)".
- `mayachain ADDRESS_OR_TXHASH`: same code path as `thorchain` with the protocol fixed; `thorchain TXHASH` does not fall through to MAYAChain (the user named the protocol).

### 7. Tests

Selftest stubs both Midgards with live shapes captured in task 2.2: a BTC→ETH MAYAChain swap with its ETH payout via the router, a trade-asset swap to `maya1…`, a `THOR.RUNE` payout, a pending refund, a CACAO leg. Cases: ETH router row asks only MAYAChain; BTC `OUT:` unknown to THORChain is found in MAYAChain (two requests, stored with protocol, second run zero requests); THORChain failure does not fall through; both empty → the two-protocol line; MAYAChain outage leaves THORChain lookups working; store upgrade 16 → 17 keeps old rows. No live request in selftest.

## Risks

- **One host, Cloudflare in front.** If it starts a browser challenge, ChainRecon does not bypass it; lookups say not looked up and `CHAINRECON_MAYA_MIDGARD_URL` is the way out.
- **Extra request for every THORChain-unknown UTXO hash.** Bounded by `--max-swaps`; most marked hashes are found in THORChain on the first request.
- **A hash known to both** is impossible for one transaction (one vault received it); THORChain's answer wins by order.
- **MAYAChain routers go stale** like THORChain's; same refresh tool.
