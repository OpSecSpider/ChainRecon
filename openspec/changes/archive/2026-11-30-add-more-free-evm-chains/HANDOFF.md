# Handoff — add-more-free-evm-chains

Branch `feat/more-free-evm-chains` off main 14710b6. Phase-4 item 4.9, third change (owner picked six chains + Plasma and Stable on 2026-11-30). All tasks 1.1–3.3 done. Archived 2026-11-30 (evm-history synced; dust levels and native-token contracts moved into scenarios to keep requirements under 500 characters) and merged into main on the owner's word.

Commits: proposal e0ac50f; 1.1 0c143d9 (web moved here); 1.2 74454ed; 2.1 7a1667d; 2.2 e9189be; Stable decimals fix 5234a25; docs and checks in the last commit.

Checks: selftest 2113/0 (sections 249–252), validate --strict, specs 29/29.

## Findings

- **Stable decimals.** Native value 18 decimals, USDT0 event 6 (56.141036979 vs 56.141036): every move was kept twice; verify on Binance's Stable wallet 0x2cdb…6aca was 1,512 USDT0 over. `NATIVE_TOKEN_DECIMALS` compares at the token's precision, cut down; now 1,383,126.578 computed vs 1,383,126.559 on chain (0.0194 = its fees). 1e-06 USDT0 events from 0x511395… ride along some deposits; dust.
- **Binance PoR codes.** SEIEVM, BERA, WLD, PLASMA, STABLE, HYPE: 14/14, 4/4, 14/15, 5/5, 1/1, 11/11 addresses have txlist history on sei, berachain, worldchain, plasma, stable, hyperevm. 24 wallets added.
- **Bridges.** Docs name: Abstract (ZK Stack Shared Bridge 0xd7f9…cb2cb, BridgeHub 0x303a…5213 — shared with zkSync Era), World Chain (L1StandardBridgeProxy 0x4704…1113, OptimismPortalProxy 0xd5ec…ea6c), HyperEVM HYPE system address 0x2222…2222. Berachain (LayerZero canonical, no L1 address), Sei (third-party; IBC off since 2026-07-31), Monad, Plasma, Stable: third-party only. Selftests using 0x22…22 as fake moved to 0xdd…dd.

## Live (2026-11-30)

verify: Sei 0x0b12… CONSISTENT (2 tx); HyperEVM Binance 0x5a1e… CONSISTENT 22,819.945 HYPE (20 tx); Monad 0x1995… CONSISTENT (150); Stable as above (206); Abstract, Berachain, World Chain, Plasma PARTIAL (1,000 rows, exchange wallets). Monad trace depth 1 fine. HyperEVM profile: counterparties are other Binance reserves.

## Seen, not fixed (pre-existing)

`tokens` prints "No token transfers found" when transfers were read but every token's net in the read part is ≤ 0 (Binance Plasma wallet: 1,000 outgoing USDT0, −20.5M net). Message should say the read part holds no positive balance.
