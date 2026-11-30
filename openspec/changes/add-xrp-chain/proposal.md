# Proposal

## Why

Phase-4 item 4.9: chains not yet supported, XRP first. The owner picked XRP alone for this change on 2026-11-29 (Linea, Mantle, Sonic, Unichain, Celo on Etherscan's free tier, Bitcoin Cash via Haskoin, Avalanche and Gnosis via Routescan or Blockscout stay for later changes).

XRP matters for investigations because scams and hacks move funds through it and exchanges receive it on shared deposit accounts with a destination tag, so the tag names the customer in a request to the exchange. Today ChainRecon cannot read it: THORChain payouts to XRP end with "not read by ChainRecon", the OFAC `XRP` ticker is downloaded and skipped, and the 32 XRP reserve wallets in Binance's proof-of-reserves feed are dropped.

Checked live on 2026-11-29:

- **API.** The XRPL JSON-RPC (`account_info`, `account_lines`, `account_tx`, `tx`) needs no key. xrpl.org's public-server list names xrplcluster.com (InFTF) as a non-commercial full-history cluster with no stated limits; Ripple's own s1/s2 are "not for sustained or business use". `account_tx` on xrplcluster.com answered 1,000 transactions per page with a `marker`, full history back to ledger 32,570, and `api_version: 2` rows (`tx_json`, `meta`, `hash`, `close_time_iso`, `validated`). `account_info` returns `account_flags`, including `requireDestinationTag` (true for the exchange account rEb8TK3gBgk5auZkwc6sHnwrGVJH8DuaLh, 18,500 XRP).
- **Amounts.** A payment's `Amount`/`DeliverMax` is not what arrived: with the partial-payment flag it can be far larger. The metadata's `delivered_amount` is the received amount (a known fake-deposit trick against exchanges).
- **Labels already on hand.** OFAC 0xB10C `XRP`: 1 address. GraphSense TagPacks: 2 XRP addresses (Huobi reserve, OFAC). Binance PoR feed: 32 addresses on network `XRP` (1,180 entries in all); HTX's CSV a few more.

## What Changes

- **New chain `xrp`.** `fetchers/xrpl.py` reads xrplcluster.com (or `CHAINRECON_XRPL_URL`, redacted in errors like the other endpoint variables), 0.5 s between requests, keyless. `balance`, `profile`, `trace`, `funder`, `verify`, `report`, `investigate`, `crosschain`, `watch` and the web UI accept `--chain xrp`; explorer links go to xrpscan.com.
- **Rows.** XRP in drops / 10^6; issued tokens as `<issuer>.<currency>` contracts; amounts from `delivered_amount`; value-moving types `Payment`, `AccountDelete`, `CheckCash`, `EscrowFinish`, `PaymentChannelClaim`; failed transactions only pay a fee; partial payments marked. Rows carry `dest_tag` and `source_tag`.
- **Destination tags.** An account that requires destination tags is said to be a shared deposit account of a service; edges into it show the tag, the trace stops there, and reports keep the tag for a request to the service.
- **Funder = activator.** The payment whose metadata creates the account is its funder ("activated by").
- **Addresses.** Classic `r…` checksum validation, X-address decoding to address + tag.
- **History.** Newest first, 200 per page 9 s apart on xrplcluster.com (its unit quota, measured during 2.1) and 1,000 on an own server, `--history-pages` cap (default 5), stored in `transfers.sqlite`, incremental by ledger index, `--offline`/`--fresh` as on other chains.
- **Prices.** XRP via CoinGecko `ripple`; issued tokens priced only for listed issuers (RLUSD, plus whatever the shipped token list holds); others unpriced and flagged as imitations when the code copies a listed symbol.
- **Labels.** OFAC `XRP`, GraphSense `XRP`, OpenSanctions XRP wallets and Binance/HTX PoR `XRP` entries are kept as `xrp` labels.
- **THORChain.** A payout on XRP gets a `chainrecon trace r… --chain xrp` command; an XRP payment carrying a THORChain memo in `Memos` is recognised like a Bitcoin OP_RETURN memo and asked of Midgard by hash.

Not in scope: the XRPL DEX and AMM (an `OfferCreate` crossing or AMM swap is shown as a DEX trade on the account, not followed as a transfer), NFTs, cross-chain bridges other than THORChain (Axelar, XRPL EVM sidechain), Hooks, other new chains of 4.9.

Affected: every command with `--chain` (new value), `balance` (reserve), `funder` (activation), `verify` (reserve), web chain picker, `/api/transfers` rows (`dest_tag`, `source_tag`, `partial`), `tools/refresh_por.py`, `update-labels` summary. Case JSON gains `dest_tag` on XRP edges; no other output format changes.

**New network host:** xrplcluster.com (XRP Ledger JSON-RPC), only when an XRP address is read; it receives the address read and nothing else.
**No API key, no new dependency** (`hashlib` for checksums, base58 already in `addresses.py`).
**Files under `~/.chainrecon`:** none new; XRP rows in `transfers.sqlite` (store version bump for the new columns).
**Caps:** 200 transactions per page on xrplcluster.com (1,000 on an own server), 1–20 pages per read; no walk of a tagged deposit account's other customers.

## Capabilities

### New Capabilities
- `xrp-ledger`: reading XRP accounts, addresses and X-addresses, delivered amounts, tokens, destination tags, activation as funder, paging and storage, balance check.

### Modified Capabilities
- `network-access`: xrplcluster.com and `CHAINRECON_XRPL_URL` in the known hosts.
- `address-labels`: XRP addresses kept from OFAC, GraphSense, OpenSanctions and PoR lists.
- `thorchain-swaps`: payouts on XRP get a trace command.

## Impact

`src/chainrecon/fetchers/xrpl.py` (new), `chains.py`, `addresses.py`, `assets.py`, `prices.py`, `store.py`, `funder.py`, `verify.py`, `trace.py`, `thorchain.py`, `labels/labels.py`, `labels/opensanctions.py`, `tools/refresh_por.py`, `config.py` (endpoint variable), `web/index.html`, `selftest.py`, docs.
