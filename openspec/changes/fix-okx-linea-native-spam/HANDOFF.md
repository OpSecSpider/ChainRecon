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

## 2.1 Each chain's coin and its token contracts (checked 2026-12-01)

Ticker = `chains.symbol(chain)`, except Polygon, whose coin is POL now (`symbol` still says MATIC; both tickers count). Contracts that legitimately carry the coin's ticker on their own chain, checked by `symbol()` via eth_call and by Etherscan `tokentx`:

| Chain | Ticker(s) | Coin's own token contract(s) | How checked |
|---|---|---|---|
| eth, arbitrum, base, linea, unichain, worldchain | ETH | none | Base/Unichain/World Chain: `0xdead…0000` has no code (public RPC `eth_call` → `0x`) |
| optimism | ETH | `0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000` (LegacyERC20ETH, pre-Bedrock ETH) | mainnet.optimism.io `symbol()` = ETH (Etherscan: paid plan) |
| abstract | ETH | `0x000000000000000000000000000000000000800a` (ZK-stack L2BaseToken) | Etherscan tokentx: rows with symbol ETH, 2026-12-01 |
| polygon | POL, MATIC | `0x0000000000000000000000000000000000001010` (system contract) | `symbol()` = POL; tokentx rows POL |
| mantle | MNT | `0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000` (legacy BVM_MNT) | `symbol()` = MNT (tokentx timed out); `…1111` is WETH, not ETH |
| celo | CELO | `0x471e…a438` (`chains.NATIVE_TOKEN`) | add-free-evm-chains, checked 2026-11-30 (Celo quota spent today) |
| stable | USDT0 | `0x779d…3736` (`chains.NATIVE_TOKEN`) | add-more-free-evm-chains |
| bsc BNB, sonic S, berachain BERA, sei SEI, hyperevm HYPE, monad MON, plasma XPL, avalanche AVAX | — | none known: the coin is native, the wrapped coin has another symbol (WBNB, wS, WBERA, WSEI, WHYPE, WMON, WXPL, WAVAX) | chains' docs |
| tron TRX, ton TON, xrp XRP | as now | unchanged | — |

Not in scope: Solana (Wrapped SOL's mint is named SOL; `verdict` for sol stays as now), btc/ltc/doge (no tokens). `assets.tokens_for` has no entry on any of the chains above, so only these contracts keep the coin's ticker.

Seen, not fixed: Polygon's `0x…1010` POL events show up in the all-token history (like Celo's CELO before add-free-evm-chains), so `tokens` may list POL as a token next to the native balance — not changed here.
