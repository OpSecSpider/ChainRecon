# Design

## Context

EVM chains are one table: `config.CHAINS` maps a name to an Etherscan V2 chainid, and `fetchers/etherscan.py` reads any of them with the same calls. Several modules still list EVM chains by hand (`addresses.py` validation, `assets.TOKEN_CHAINS`, `spam.py` dust, `prices.py` CoinGecko/DefiLlama maps, `hacks.ADDRESS_CHAINS`, label importers, web picker), so a new chain is mostly wiring plus a check that each hand-written list still agrees with `config.CHAINS`. Survey of 2026-11-29 in proposal.md.

## Decisions

1. **One table drives the hand lists where it can.** `addresses.py` and `hacks.ADDRESS_CHAINS` take EVM names from `config.CHAINS` instead of a literal tuple; per-chain facts that differ (symbol, explorer, dust, CoinGecko id, DefiLlama name) stay in their maps, and a selftest fails if any EVM chain is missing from one of them, so the next chain cannot be half-wired.

2. **Chain names.** `linea`, `mantle`, `sonic`, `unichain`, `celo` — the names DefiLlama uses, short and unambiguous. Explorer base URLs are Etherscan's own sites for each (lineascan.build, mantlescan.xyz, sonicscan.org, uniscan.xyz, celoscan.io).

3. **Native symbols and prices.** Linea and Unichain: ETH, priced as `ethereum`. Mantle: MNT (`mantle`; since Mantle v2 ETH there is a token, priced by DefiLlama). Sonic: S (`sonic-3`). Celo: CELO (`celo`). Mantle's native `value` is in wei of MNT like any EVM chain.

4. **Dust.** About USD 3 per chain at 2026-11-29 prices, rounded: 0.002 ETH (Linea, Unichain, same as other ETH L2s), 10 MNT (≈3.8), 100 S (≈2.7), 50 CELO (≈2.9). Same rule as today: dust is stored and returned, it only does not count toward `--limit`.

5. **Shared daily quota.** Etherscan answers `NOTOK` with "Community Free API Limit reached. Resets <time> UTC" for chains under a shared free allowance. `_call` raises `EtherscanError` saying the free shared quota for that chain is spent until that time, that a paid key or waiting lifts it, and that the wallet is not empty; no retry (it does not clear within seconds) and no cache. Seen live on 2026-11-30: Linea read at 08:00 UTC and was spent again within the hour while Etherscan still named 00:00 UTC as the reset, so a reset time already past is said as "spent again since its reset at …, until the next daily reset". In practice Linea and Celo are readable only for part of a day on a free key. `config.SHARED_QUOTA_CHAINS = {"linea", "celo"}` only labels them in `chainrecon chains`; the error is driven by Etherscan's text, so a chain that moves into or out of the quota needs no code change.

6. **Celo's native coin is also a token.** On Celo the native coin is also the ERC-20 at 0x471EcE3750Da237f93B8E339c536989b8978a438. Checked on chain 2026-11-30 (forno.celo.org, research only, not a ChainRecon host): a plain CELO send makes no `Transfer` event, while most of that contract's `Transfer` events (50 of 60 sampled) come from contract calls with transaction value 0 — CELO moved through the token interface, which `txlist` shows as value 0 and `txlistinternal` does not show. Dropping those token rows would lose real moves, so on Celo the native history is `txlist` + `txlistinternal` + `tokentx` of that contract, a token row kept only when no native or internal row has the same hash, sender, receiver and amount. Token-contract rows become native rows (symbol CELO, no contract, stored as native). The all-token history (`tokens`, holdings) leaves the contract out; asking for it by contract still gives its rows. `NATIVE_TOKEN` in `chains.py` holds the one entry. Costs one more Etherscan list per Celo native read.

7. **Labels.** Network codes added where a source has them: OpenSanctions (`LINEA`, `MANTLE`, `SONIC`, `CELO` if present), Binance/OKX/MEXC PoR maps in `tools/refresh_por.py`, `labels.py` explorer-chainid table (59144, 5000, 146, 130, 42220). Shipped PoR labels regenerated only if the feeds list these networks.

8. **Bridges.** `bridges.find_arrivals` already searches every chain in `config.CHAINS`, so the new chains are searched without change (a chain under the spent shared quota goes to `unread`, never counted as searched). What was missing are the L1 contracts: nine go into `known.json` as `bridge` labels on `eth`, each sourced to the project's own contract list read 2026-11-30 (docs.linea.build, docs.mantle.xyz, developers.uniswap.org for Unichain, docs.celo.org, docs.soniclabs.com). No `entity` is set: none of these projects has a curated entity record. There is no per-bridge "trace --chain" hint in ChainRecon today; the cross-chain search is how a bridge deposit is followed.

## Risks

- Linea and Celo can be unreadable for part of a day; the error says so and when it clears.
- Etherscan may move a chain to paid-only; the existing paid-plan error covers that without code change.
- Dust levels drift with prices; they are rough by design and stated in the spec.
