# Handoff — fix-okx-linea-native-spam

Branch `fix/okx-linea-native-spam` off main a02883b. Fixes the two "seen, not fixed" items from add-avalanche-chain: OKX `ETH_LINEA` dropped; `spam._NATIVE` only on eth, tron, ton, xrp, avalanche.

State: proposed 2026-12-01, waiting for the owner's "так, починай". No code yet.

## 1.1 OKX network survey (por_csv_2026110100_V1.zip, newest on the page 2026-12-01, 111 MB)

Every network name in the address table, rows, and whether ChainRecon maps it:

| Network | Rows | Mapped |
|---|---:|---|
| TRON | 474,583 | tron |
| APTOS | 102,042 | — (not read) |
| DOGE | 40,854 | **— → doge (new)** |
| ETH | 24,176 | eth |
| SOL | 16,115 | sol |
| AVAXC | 10,636 | avalanche |
| BTC | 6,727 | btc |
| FIL | 4,306 | — |
| ETH-ROBINHOOD | 4,093 | — (Robinhood chain, not read) |
| BASE | 572 | base |
| OKC | 401 | — |
| AELF | 264 | — |
| FEVM | 253 | — (Filecoin EVM) |
| TON | 212 | ton |
| XLAYER | 183 | — |
| SUI | 151 | — |
| ARBITRUM | 135 | arbitrum |
| OPTIMISM | 118 | optimism |
| POLYGON | 112 | polygon |
| LTC | 78 | **— → ltc (new)** |
| ASSET_HUB | 59 | — (Polkadot) |
| XRP | 56 | xrp |
| ETC | 43 | — |
| BCH | 21 | — |
| VAULTA | 21 | — (ex-EOS) |
| ZKSYNC2 | 7 | — |
| ETH_LINEA | 6 | **— → linea (new)** |

Decision: map `ETH_LINEA` → linea, `DOGE` → doge, `LTC` → ltc. DOGE and LTC are chains ChainRecon reads (`chains.ALL_CHAINS`) and were never in `OKX_NETWORKS` — a bigger gap than Linea (40,932 addresses). All 40,938 new rows pass `addresses.validate`, none duplicate. Keep the old `LINEA` spelling (harmless). No BSC rows in this file; the names in `OKX_NETWORKS` that the file does not use (BSC, MANTLE, SONIC…) stay for older/newer files.
