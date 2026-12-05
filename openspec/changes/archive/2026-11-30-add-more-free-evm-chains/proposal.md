# Proposal

## Why

Phase-4 item 4.9, third change. After Linea, Mantle, Sonic, Unichain and Celo (add-free-evm-chains), Etherscan V2's chain list (`/v2/chainlist`, read 2026-11-30) shows 45 chains on "Free-tier available". The owner picked eight on 2026-11-30: the six named earlier (Abstract, Berachain, World Chain, Sei, HyperEVM, Monad) and the two USDT chains Plasma and Stable, where scam proceeds in USDT are likely to move.

Checked live on 2026-11-30 with the owner's free key (`txlist`, `eth_blockNumber`):

- **All eight answer** `status 1`: Abstract 2741 (block 90.0M), Berachain 80094 (29.5M), World Chain 480 (38.4M), Sei 1329 (246.2M), HyperEVM 999 (52.7M), Monad 143 (126.8M), Plasma 9745 (39.1M), Stable 988 (48.8M). Sei and Monad are past block 100M, so they depend on the open `endblock` fixed in add-free-evm-chains.
- **Not picked:** Katana (shared daily quota, spent today), Taiko, XDC, Fraxtal, MegaETH, BTTC, Memecore (free, answer), and the ten paid-only chains.
- **Prices:** CoinGecko `berachain-bera` 0.074, `sei-network` 0.037, `hyperliquid` 64.87, `monad` 0.0089, `plasma` 0.045, `usdt0` 1.00 USD; Abstract and World Chain pay gas in ETH. DefiLlama prices tokens on `abstract`, `berachain`, `wc` (World Chain), `sei`, `hyperliquid`, `monad`, `plasma`, `stable` (USDC/USDT checked on each).
- **Stable's native coin is USDT0, also an ERC-20** (0x779Ded0c9e1022225f8E0630b35a9b54bE713736, 6 decimals). A native send of 0.005 USDT0 emitted a `Transfer` of 0.005 from that contract — the same double as CELO on Celo, so the same rule applies.

## What Changes

- **Eight new EVM chains** `abstract`, `berachain`, `worldchain`, `sei`, `hyperevm`, `monad`, `plasma`, `stable` in `config.CHAINS`; every command with `--chain`, the web picker and `chainrecon chains` accept them. Native symbols ETH, BERA, ETH, SEI, HYPE, MON, XPL, USDT0; explorer links to abscan.org, berascan.com, worldscan.org, seiscan.io, hyperevmscan.io, monadscan.com, plasmascan.to, stablescan.xyz.
- **Same reading code** as every EVM chain; the per-chain maps checked by the existing selftest (symbol, explorers, dust, price ids, token support) get the new entries.
- **Dust levels** about USD 3 at 2026-11-30 prices: 0.002 ETH (Abstract, World Chain), 40 BERA, 80 SEI, 0.05 HYPE, 300 MON, 70 XPL, 1 USDT0.
- **Stable like Celo.** `chains.NATIVE_TOKEN` gains Stable's USDT0 contract: native history adds its token transfers not already a native or internal row, compared after each side's decimals (18 native, 6 token); the all-token history leaves it out. Priced as a stablecoin.
- **Labels.** eth-labels chainids, wallet-attribution and OKX network names, OpenSanctions currencies, and the Binance PoR networks that are these chains' EVM side (checked per network code in task 2.1; Binance lists SEIEVM, BERA, WLD, PLASMA, STABLE, HYPE). Binance reserve wallets on them added to `known.json`.
- **Bridges.** Abstract's ZK Stack shared bridge and BridgeHub, World Chain's standard bridge and portal, and HyperEVM's HYPE system address, from the projects' own docs, as `bridge` labels; the other five chains document only third-party bridges, so none are labelled for them.

Not in scope: Katana and the other free chains, paid chains, Sei's Cosmos-side addresses (`sei1…`) and HyperCore (Hyperliquid L1) balances — only the EVM side of each chain is read.

Affected: every command with `--chain` (new values), `chains`, web picker, `update-labels` summary, `crosschain` (searches eight more chains). No output format changes.

**New network host:** none (api.etherscan.io, api.coingecko.com, coins.llama.fi already used).
**No new API key, no new dependency, no new files under `~/.chainrecon`.**
**Caps:** unchanged.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: dust levels for the eight chains; Stable's USDT0 read once as native, like CELO.

## Impact

`config.py`, `chains.py`, `spam.py`, `prices.py`, `labels/labels.py`, `labels/bulk.py`, `labels/opensanctions.py`, `labels/known.json`, `tools/refresh_por.py`, `web/index.html`, `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
