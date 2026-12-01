# Design

## Context

add-free-evm-chains made a new Etherscan chain mostly data: `config.CHAINS` drives address validation, incident blocks, token support and the cross-chain search, and a selftest fails when an EVM chain is missing from a per-chain map (symbol, explorers, dust, CoinGecko id, DefiLlama name). It also added `chains.NATIVE_TOKEN` for a native coin that is also an ERC-20 (Celo) and the open `endblock`. Survey of 2026-11-30 in proposal.md.

## Decisions

1. **Chain names.** `abstract`, `berachain`, `worldchain`, `sei`, `hyperevm`, `monad`, `plasma`, `stable`. `worldchain`, not `world`, because "world" alone is ambiguous and eth-labels' skip list already calls it worldchain; `hyperevm`, not `hyperliquid`, because only the EVM side is read. DefiLlama's own names (`wc`, `hyperliquid`) stay inside `prices.py`.

2. **Symbols and prices.** ETH (`ethereum`) on Abstract and World Chain, BERA (`berachain-bera`), SEI (`sei-network`), HYPE (`hyperliquid`), MON (`monad`), XPL (`plasma`), USDT0 (`usdt0`) on Stable. World Chain's WLD is a token there, not the gas coin.

3. **Dust.** About USD 3 at 2026-11-30 prices: 0.002 ETH, 40 BERA (2.95), 80 SEI (2.95), 0.05 HYPE (3.24), 300 MON (2.67), 70 XPL (3.13), 1 USDT0 (the stablecoin rule's one dollar).

4. **Stable's USDT0.** `NATIVE_TOKEN["stable"]` = 0x779ded0c9e1022225f8e0630b35a9b54be713736. Unlike Celo, a plain native send on Stable does emit a `Transfer` (seen live: 0.005 native, 0.005 token event), so most moves appear in both lists and the dedup by hash, sender, receiver and amount carries the load; token-interface moves (value-0 calls) appear only as token rows and are kept. Amounts compare at the token's precision, cut down: seen live 2026-11-30, the native value carries 18 decimals and the USDT0 event 6 (56.141036979 native is a 56.141036 event), so rounding both to 12 places kept every move twice and `verify` on Binance's Stable wallet was 1,512 USDT0 over; with `NATIVE_TOKEN_DECIMALS` the gap is 0.0194 USDT0, the wallet's fees. Celo compares at 18. Some token events on Stable move tiny amounts between two system-looking addresses (0xf1829676… → 0x93354845…, seen 10 in a row); Seen live: 1e-06 USDT0 events from a system address (0x511395…) ride along some deposits; they stay as rows under the 1 USDT0 dust level and do not count toward `--limit`.

5. **Labels.** eth-labels: chainids 2741, 80094, 480, 1329, 999, 143, 9745, 988 with their explorers, which also join the Etherscan-label-page pattern. Binance PoR: a network code maps to one of these chains only when its addresses are 0x EVM addresses (SEIEVM yes; HYPE may be HyperCore — included only if its listed addresses have EVM history on HyperEVM, checked in 2.1). wallet-attribution, OKX and OpenSanctions get the plain names.

6. **Bridges.** Only contracts a project's own documentation names (read 2026-11-30). Abstract: the ZK Stack Shared Bridge and BridgeHub on Ethereum (docs.abs.xyz) — shared by every ZK Stack chain, zkSync Era included, so the labels say so and a deposit there is not read as Abstract alone. World Chain: L1StandardBridgeProxy and OptimismPortalProxy (docs.world.org). HyperEVM: HYPE's system address 0x2222…2222 for HyperCore ↔ HyperEVM transfers (Hyperliquid docs), labelled on `hyperevm`; HyperCore itself is not read. Berachain's canonical bridge runs on LayerZero with no Ethereum address in its docs; Sei, Monad, Plasma and Stable name only third-party bridges (LayerZero, CCIP, Hyperlane, Wormhole, CCTP…), and Sei's IBC is off since 2026-07-31 — no labels for those. Two older selftests used 0x22…22 as a made-up address; they now use 0xdd…dd.

## Risks

- Stable's system token events may add noise rows; bounded by the dust rule (decision 4).
- Chain names could clash with future chains (another "stable"); the explicit names keep `--chain` unambiguous today.
