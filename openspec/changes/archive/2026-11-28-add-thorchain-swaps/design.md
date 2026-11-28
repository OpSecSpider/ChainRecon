# Design — add-thorchain-swaps

## Context

THORChain is a chain whose validators hold vaults on other chains. A user deposits on chain A (to a vault address, or on EVM chains through the router contract) with a memo naming the target asset and destination address; THORChain swaps through its pools and its vault pays out on chain B. Midgard indexes THORChain's own events into "actions"; each swap action carries the inbound and outbound legs with their transaction hashes. That is a record kept by the protocol, so a leg read from it is a link, not a guess like `bridge-timing`.

Live facts used below were checked on 2026-11-28 against `https://gateway.liquify.com/chain/thorchain_midgard/v2` (see proposal).

## Decisions

### 1. Host: Liquify's public Midgard, replaceable

`gateway.liquify.com/chain/thorchain_midgard/v2` is the default. Nine Realms and `midgard.thorchain.network` no longer resolve; THORSwap's Midgard sits behind a Cloudflare challenge, which ChainRecon does not bypass. `CHAINRECON_MIDGARD_URL` replaces the base URL (a user's own Midgard or another public one); it joins `config.ENDPOINT_VARS`, so its path and query are redacted in error text. No `x-client-id` header is sent (it would identify the user's installation; the 50,000/day limit is far above the caps here).

**What is sent:**
- From `trace`, `report`, `investigate`, `crosschain`: only transaction hashes that the chain data already shows as THORChain deposits or payouts (decision 2), as `?txid=`. No address under investigation, no key.
- From `thorchain ADDRESS`: that address, because the user asked Midgard about it. The command's help and its first output line say "asks THORChain's Midgard (gateway.liquify.com) about this address". `thorchain TXHASH` sends the hash.

Pacing 0.5 s per request (`http.MIN_INTERVAL`), 429/503 retried by `http.request_json` with backoff. A Midgard failure stops further Midgard requests in the same command (like prices), and each affected swap says "THORChain swap not looked up (Midgard: <error>)".

### 2. Recognising THORChain transactions from the chain data

Midgard is asked only about transactions that already look like THORChain on the chain itself:

- **EVM (eth, bsc, base).** A transfer row whose `to` (deposit) or `from` (payout, which is an internal transfer or token transfer out of the router) is a THORChain router. Routers live in `labels/thorchain_routers.json`: `{chain, address, first_seen, last_seen, deposits_checked, current}` plus one `source`. THORNode's `inbound_addresses` names only the current router, and the public gateway keeps no archive state (`?height=` answers "no commit info found" or 503 "No archive nodes"), so the maintainer tool `tools/refresh_thorchain_routers.py` finds earlier routers from THORChain's own record instead: it samples Midgard swaps every 750,000 THORChain blocks, reads each sampled deposit's receipt from the chain's public RPC, and takes the contract whose log data holds that swap's memo. publicnode.com refuses archive receipts for BSC and Base without a token; `bsc-dataseed.bnbchain.org` and `mainnet.base.org` serve them. Result on 2026-11-28: ETH `0xc145…c2ce` (2021-07 to 2021-12), `0x3624…6976` (2022-03 to 2022-05), `0xd37b…7146` (current, since 2022-07); BSC `0xb30e…f56b` (current, since 2023-10); Base `0x6820…5681` (2025-02 to 2026-02), `0x00dc…f1d4` (current, since 2026-04). Routers become curated labels of type `bridge`, name "THORChain: Router", entity `thorchain` (GraphSense ActorPack id), unless known.json already has the address, so `labels why` explains them; the trace line for a THORChain router replaces the generic bridge line. On EVM chains only a router edge is read for THORChain rows, so no other edge costs a history read.
- **Bitcoin, Litecoin, Dogecoin.** The transaction has an OP_RETURN output whose text starts with a THORChain memo prefix: deposits `SWAP:`, `s:`, `=:`, `=<:`, `=>:` (and `+:`/`a:` add-liquidity, which are marked but not followed); payouts `OUT:` and `REFUND:`. The prefix list follows THORNode's memo documentation (`docs/concepts/memos.md`); case-insensitive. The fetcher already has each transaction's `vout` with `scriptpubkey_type` and `scriptpubkey_asm`, so this needs no request. DOGE through BlockCypher keeps `data_string` for null-data outputs; checked in task 1.2.
- A mark is per transaction, stored in `thorchain_marks(chain, tx_hash, kind)`, `kind` ∈ `deposit`, `payout`, `other`, written when the history is fetched. Under `--offline` the marks come from the table; an address fetched before this change has no marks until it is fetched again, and the trace says "THORChain marks not available for history stored before <date>; re-run without --offline".

MAYAChain, a THORChain fork, writes the same memos. Seen live on 2026-11-28: an `OUT:` payout to a Bitcoin address that THORChain's Midgard did not know was in MAYAChain's Midgard. Such a transaction is still marked; the lookup says "THORChain's Midgard has no record of this transaction; MAYAChain uses the same memos and is not covered".

Tron and Solana: deposits go to the vault with the memo in the transaction's data field (Tron) or a memo instruction (Solana). Neither is in the normalised rows today; left out, said in docs.

### 3. Reading a swap

`fetchers/midgard.py` returns the raw `actions` list; `thorchain.py` turns one action into legs:

- `in[]` → source legs: chain from the asset (`ETH.ETH` → eth, `BTC.BTC` → btc, `BSC.*` → bsc, `BASE.*` → base, `LTC`, `DOGE`, `TRON` → tron, `SOL` → sol; others kept by THORChain's name with "not read by ChainRecon").
- `out[]` → destination legs. Entries with an empty `txID` are THORChain-internal bookkeeping and are dropped, except when the asset is a THOR-native, trade (`~`) or secured (`-` on THOR) asset — then the funds stay on THORChain at a `thor1…` address and the line says so. An `out` paying the affiliate address named in `metadata.swap.affiliateAddress` is an affiliate fee, shown separately and not as a destination.
- Amounts: integer / 1e8, symbol from the asset name (token contract in the asset string kept for the token's chain).
- Status: `success`; `pending` (no payout yet, or a streaming swap still running — shows payouts so far); a `refund` action → "refunded to <sender> (<reason>)"; anything else shown verbatim as text.
- Several actions for one txid (a deposit that was partly refunded) are all shown.

Everything from Midgard is untrusted text: memo, addresses, asset names and reasons are escaped in HTML, neutralised in CSV, cut to 200 characters, and addresses are checked against the destination chain's format (`chains.norm_addr`) before a "trace on" command is printed; a malformed one is shown quoted without a command.

### 4. Link, not heuristic, not label

A swap finding is `{"kind": "link", "method": "thorchain-midgard", ...}` with the legs, status and the Midgard URL used. It sets no risk score and no label on the destination address; the destination is simply where the money went. `heuristics.describe` is not used; the source line is "THORChain's own record of the swap, read from Midgard (<host>)". Verifying the payout on the destination chain (that the tx exists and pays that address) is left to the investigator via the printed explorer link; doing it automatically is a later change.

### 5. Trace and crosschain output

- `trace` (direction out): under the edge into the router or vault, one magenta line per swap with amount in → amount out, destination chain/address, tx hash short, status; a dim second line with `chainrecon trace <addr> --chain <c>` when the destination chain is supported. The router/vault node itself is not expanded further (it is a protocol vault, like a bridge).
- `trace --direction in`: under an edge from a router or a vault payout, "came from a THORChain swap: <amount> <asset> from <address> on <chain> (tx …)".
- `crosschain ADDRESS`: section "THORChain swaps (THORChain's record)" from the address's marked deposits, before "Bridge-timing guesses (heuristic)".
- `report`/`investigate`: findings appear under a new "Cross-chain links" heading; case JSON carries them as findings of kind `link`.

### 6. Caps, storage, modes

- **Lookups per command:** 25 by default, `--max-swaps N` (max 200) on `trace`, `report`, `investigate`, `crosschain`. Over the cap: the line says "not looked up (cap 25 reached; --max-swaps)", and the run ends with a count of unasked swaps.
- **`thorchain ADDRESS`:** 4 pages × 50 actions by default, `--pages N` (max 20); "more swaps exist (N read, use --pages)".
- **Largest structure in memory:** one command's actions, at most 20 × 50 = 1,000 action dicts (each a few KB) — under 10 MB.
- **Tables in `transfers.sqlite`:**
  - `thorchain_marks(chain, tx_hash, kind, PRIMARY KEY(chain, tx_hash)) WITHOUT ROWID` — extended whenever a history is fetched; rows for a tx are replaced, never duplicated.
  - `thorchain_swaps(txid PRIMARY KEY, status, fetched_at, payload) WITHOUT ROWID` — the actions for one txid as Midgard returned them (JSON, capped at 64 KB per row; larger is refused and said). `success` and `refund` are final and kept; `pending` is asked again after 10 minutes. Keyed by upper-case txid without `0x`, so a deposit and its payout hash both find the same swap after one request (both keys are written).
  - Address queries from `thorchain ADDRESS` go through `cache.sqlite` for an hour like other API answers; the swaps they contain are also written to `thorchain_swaps`.
- **`--offline`:** marks and swaps from the tables only; nothing stored → "THORChain swap not looked up (offline)". `thorchain TXHASH --offline` answers from the table; `thorchain ADDRESS --offline` asks nothing and says it was not asked.
- **`--fresh`:** asks Midgard again for every swap it needs (within the cap) and replaces stored rows.

### 7. Tests

Selftest stubs `fetchers/midgard.py` with the live shapes captured on 2026-11-28 (a successful ETH→BTC swap with its two out entries, a pending swap with no out, a refund, a streaming swap with two payouts, a trade-asset swap, an affiliate fee, a malformed address), plus Esplora transactions with OP_RETURN memos and an EVM history with a router deposit and a router payout. No live request in selftest.

## Risks

- **One public host.** If Liquify changes or closes the path, swaps are said as not looked up; `CHAINRECON_MIDGARD_URL` is the way out. README says so.
- **Router list goes stale** when THORChain deploys a new router. The refresh tool and the "THORChain router" label make it a data update; a deposit to an unknown new router is simply not recognised (as today).
- **Memo prefixes evolve.** Unknown prefixes are not marked; the list is one constant.
- **Midgard's record could be wrong or tampered by the gateway.** It is shown with its host; the explorer link lets the investigator confirm the payout on the destination chain.
