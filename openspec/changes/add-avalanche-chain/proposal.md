# Proposal

## Why

Phase-4 item 4.9, fourth change. Avalanche C-Chain is a large EVM chain for stablecoins and bridged funds, and three of ChainRecon's own sources already hold its addresses but have to drop them: eth-labels skips 4,955 Avalanche rows (`ETHLABELS_UNTRACED`), and Binance's PoR feed lists AVAXC reserve wallets that were left unmapped in refresh-binance-por. The owner picked Avalanche and Gnosis on 2026-12-01, then kept Avalanche only (Gnosis below).

Checked live on 2026-12-01:

- **Etherscan V2** (`/v2/chainlist`): Avalanche C-Chain 43114 and Gnosis 100 are "Paid Plan required".
- **Routescan** (Avalanche's own explorer, snowtrace.io) serves an Etherscan-compatible API at `api.routescan.io/v2/network/mainnet/evm/43114/etherscan/api` with no key: `txlist`, `txlistinternal`, `tokentx`, `balance`, `proxy eth_blockNumber`, `logs getLogs` all answer in Etherscan's shape; a page holds up to 10,000 rows and `page × offset` may not exceed 10,000 ("Result window is too large…"), as on Etherscan. 12 back-to-back calls answered 200.
- **Routescan limits and terms** (docs.routescan.io/plans-and-limits/rate-limits, routescan.io/terms-and-conditions, read 2026-12-01): keyless 2 requests/s and 10,000 calls/day per IP; a free key gives 5/s and 100,000/day. API data is licensed for internal and personal use; resale and commercial use need written permission; a "Powered by Routescan.io APIs" mention or backlink is asked for when data is not used privately. ChainRecon runs locally for its user, so its use is private; the README credits Routescan anyway.
- **Gnosis has no free source now**: gnosis.blockscout.com redirects to gnosisscan.io (Etherscan, paid), Routescan answers "chain not supported" for 100, and api.blockscout.com answers 402 without a key. Gnosis goes to the paused add-blockscout-fallback change, which already adds `BLOCKSCOUT_API_KEY`.
- **Prices**: CoinGecko `avalanche-2` 6.56 USD; DefiLlama prices tokens under `avax` (USDC 0xB97E…a6E checked).

## What Changes

- **New EVM chain `avalanche`** (chainid 43114, native AVAX, explorer snowtrace.io) in `config.CHAINS`; every command with `--chain`, the web picker and `chainrecon chains` accept it.
- **Read through Routescan, keyless.** A new `config.ROUTESCAN_CHAINS` maps `avalanche` to its Routescan base URL; `etherscan._call` sends that chain's requests there with the same parameters, no `chainid` and no key, so Avalanche works without `ETHERSCAN_API_KEY`. Paging, caching, the dust rule, open `endblock` and error handling stay the same code. Requests 0.5 s apart (2/s). A daily-limit or 429 answer is reported as Routescan's limit, never as an empty wallet.
- **Dust level** 0.5 AVAX (about USD 3.3).
- **Labels.** eth-labels' Avalanche rows are kept (43114 leaves `ETHLABELS_UNTRACED`); wallet-attribution, OKX, OpenSanctions network names; Binance PoR code AVAXC mapped after checking that its addresses have C-Chain history, and those reserve wallets added to `known.json`.
- **Bridges.** Avalanche Bridge contracts named in Avalanche's own documentation, as `bridge` labels; none from third-party lists. (2.2: the docs name none, so none are added.)

Not in scope: Gnosis (above), the X- and P-Chains and subnets/L1s (only the C-Chain is EVM history here), an optional Routescan key (later change if 10,000 calls a day proves short).

Affected: every command with `--chain` (new value), `chains`, web picker, `update-labels` summary, `crosschain` (searches one more chain, keyless). No output format changes.

**New network host:** api.routescan.io (analysis, Avalanche only; receives the address and query parameters, no key).
**No new API key, no new dependency, no new files under `~/.chainrecon`.**
**Caps:** unchanged; Routescan's own 10,000 calls/day applies.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `network-access`: api.routescan.io as a known host for Avalanche; no key is sent to it; its pacing; Avalanche needs no Etherscan key.
- `evm-history`: dust level for Avalanche.

## Impact

`config.py`, `fetchers/etherscan.py`, `chains.py`, `spam.py`, `prices.py`, `labels/labels.py`, `labels/bulk.py`, `labels/opensanctions.py`, `labels/known.json`, `tools/refresh_por.py`, `web/index.html`, `cli.py` (`chains` text), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
