# Proposal

## Why

`known.json` has 415 Binance reserve wallets from Binance's proof-of-reserves feed. Refreshes during add-xrp-chain, add-free-evm-chains and add-more-free-evm-chains took only the wallets on the chains each change added, and left the rest "for a separate refresh". On 2026-12-01 the feed lists 584 wallets on networks ChainRecon reads, and 168 of them are not in `known.json`. Nearly all were first listed on 2026-11-11. Funds traced into one of them now end at an unlabelled address, not at Binance.

Dry run of `tools/refresh_por.py binance` (2026-12-01): 584 listed, 168 new, 0 no longer listed.

| chain | new |
|---|---|
| EVM (one label for every EVM chain) | 105: listed for Ethereum 60, BNB Chain 24, Arbitrum 9 (+1 with Base), Optimism 5, Base 3, Polygon 3 |
| TON | 17 |
| BTC | 11 |
| Solana | 11 |
| LTC | 10 |
| Tron | 9 |
| DOGE | 5 |

157 are "Binance reserve wallet". 11 are "Binance reserve wallet (custodied by Ceffu)".

## What Changes

- **`known.json`:** the 168 wallets added with `tools/refresh_por.py binance --write`. Each gets the same name, type `exchange`, entity `binance`, source kind `self-published` and feed source text as the other Binance labels: networks listed and "listed since" date, "fetched 2026-12-01". They are placed after the family's last label. No existing label changes, because no wallet left the list.
- **Selftest:** a few of the new wallets, one per chain, look up as Binance reserve wallets. The Binance count rises from 415 to 583.
- **Spec:** `address-labels` states how the shipped exchange reserve labels follow the published lists. This is what `refresh_por.py` already does: new wallets are added, and wallets no longer listed keep their label marked "possibly retired".

Not in scope:
- **EVM wallets on unread networks only.** 122 EVM wallets appear only on networks ChainRecon does not read (AVAXC, zkSync Era, Scroll, opBNB, Manta, Ronin, Kaia and others). Each Binance network code is mapped only after checking that the listed addresses have history on that chain, so these networks stay unmapped until they are read.
- **Non-EVM networks ChainRecon does not read:** BCH, XLM, NEAR, APT, SUI, ALGO, DOT and others.
- **The `OLPTIMISM` code.** The feed has this misspelling for one wallet, 0xf977…acec. That wallet is already labelled through its other networks.
- **HTX, MEXC and Bybit refreshes.** HTX needs `gh`, and MEXC and Bybit need the owner's downloaded audit PDFs.

**New network host:** none (binance.com is already the tool's source, and the tool is maintainer-only). **No new API key, no new dependency, no code change in `src/` beyond the label file.**

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `address-labels`: exchange reserve labels follow the published lists; delisted reserve wallets keep their label.

## Impact

`src/chainrecon/labels/known.json`, `selftest.py`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
