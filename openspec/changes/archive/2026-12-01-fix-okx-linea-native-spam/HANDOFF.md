# Handoff — fix-okx-linea-native-spam

Branch `fix/okx-linea-native-spam` off main a02883b. Fixes the two "seen, not fixed" items from add-avalanche-chain: OKX `ETH_LINEA` dropped; `spam._NATIVE` only on eth, tron, ton, xrp, avalanche.

State: proposal 76a4887; approved 2026-12-01 ("Так, починай"). All tasks done, one commit each: 1.1 ec5d90e, 1.2 35da5d3, 2.1 b5f5c0d, 2.2 a055d5a, 3.1 3eb5d75, 3.2 e3210b6, 3.3 the last commit. Nothing pushed.

Checks: selftest 2197/0 offline with no keys (sections 262–263), `openspec validate fix-okx-linea-native-spam --strict`, specs 29/29. Next: archive (address-labels gains 'OKX network names are all mapped', evm-history gains 'A token named after its chain's coin is a counterfeit'), merge into main and push on the owner's word.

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

## 3.1 Live check (2026-12-01, owner's free Etherscan key)

- **OKX import** (`bulk.import_okx` on the same por_csv_2026110100_V1.zip, the step `update-labels --okx-file` runs): "stored 567316 addresses, skipped 6561 ETH staking validator keys, skipped 111844 on networks ChainRecon does not read". Per chain: tron 474,530, doge 40,854, eth 17,383, sol 16,053, avalanche 10,575, btc 6,724, base 563, ton 184, arbitrum 115, optimism 102, polygon 93, ltc 78, xrp 56, linea 6. Before: this machine had no OKX set at all (`sets` and `labels` empty); with the old mapping the same file gives 526,378 (−40,938: doge, ltc, linea).
- `chainrecon label 0x0ba37936c50bbcdc7130c67d931e5fe14285b8eb` (Linea) and `label 9rSKieAM9gMDvu1Yc4BiZuJcuSYfjBPogD` (Dogecoin) → "OKX deposit address — type: exchange, risk 20/100".
- **`tokens 0xf977…acec -c polygon --all`** (Binance): a "POL" token from 0xe174c72d8f772838269a4dc5a88ce0cdfcbbc02b (name "PỌL", unverified) is now hidden as "counterfeit POL (the coin itself is not a token)"; before it was shown as a holding. The stored history also has a fake 12,061,519 "POL" outflow event from unverified 0x552960717b86389a3b5fe2a16d21259ec1ec870e, emitted in tx 0x1fa0…e6a9 sent by 0x43b2…04bd (not Binance) — also a counterfeit now. Real WPOL (17,764) shown.
- **`tokens 0xcdda…05f2 -c abstract --all`**: ETH from the L2BaseToken 0x…800a (438 rows) shown as a holding with no note — the exception works.
- Celo: not run, Etherscan's shared Celo/Linea quota was spent until 2026-12-02 00:00 UTC; the CELO contract case is in selftest 263 and was checked on chain in add-free-evm-chains.

Seen, not fixed: on Polygon and Abstract the coin's own token contract shows in `tokens` as a token next to the native balance (as on Celo before add-free-evm-chains decision 6) — a separate change if wanted.

Archived 2026-12-01: address-labels ('OKX network names are all mapped') and evm-history ('A token named after its chain's coin is a counterfeit') synced; specs 29/29.
