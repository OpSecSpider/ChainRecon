# Design

## Context

EVM chains are one table: `config.CHAINS` maps a name to an Etherscan V2 chainid, and `fetchers/etherscan.py` reads any of them with the same calls. Several modules still list EVM chains by hand (`addresses.py` validation, `assets.TOKEN_CHAINS`, `spam.py` dust, `prices.py` CoinGecko/DefiLlama maps, `hacks.ADDRESS_CHAINS`, label importers, web picker), so a new chain is mostly wiring plus a check that each hand-written list still agrees with `config.CHAINS`. Survey of 2026-11-29 in proposal.md.

## Decisions

1. **One table drives the hand lists where it can.** `addresses.py` and `hacks.ADDRESS_CHAINS` take EVM names from `config.CHAINS` instead of a literal tuple; per-chain facts that differ (symbol, explorer, dust, CoinGecko id, DefiLlama name) stay in their maps, and a selftest fails if any EVM chain is missing from one of them, so the next chain cannot be half-wired.

2. **Chain names.** `linea`, `mantle`, `sonic`, `unichain`, `celo` — the names DefiLlama uses, short and unambiguous. Explorer base URLs are Etherscan's own sites for each (lineascan.build, mantlescan.xyz, sonicscan.org, uniscan.xyz, celoscan.io).

3. **Native symbols and prices.** Linea and Unichain: ETH, priced as `ethereum`. Mantle: MNT (`mantle`; since Mantle v2 ETH there is a token, priced by DefiLlama). Sonic: S (`sonic-3`). Celo: CELO (`celo`). Mantle's native `value` is in wei of MNT like any EVM chain.

4. **Dust.** About USD 3 per chain at 2026-11-29 prices, rounded: 0.002 ETH (Linea, Unichain, same as other ETH L2s), 10 MNT (≈3.8), 100 S (≈2.7), 50 CELO (≈2.9). Same rule as today: dust is stored and returned, it only does not count toward `--limit`.

5. **Shared daily quota.** Etherscan answers `NOTOK` with "Community Free API Limit reached. Resets <time> UTC" for chains under a shared free allowance. `_call` raises `EtherscanError` saying the free shared quota for that chain is spent until that time, that a paid key or waiting lifts it, and that the wallet is not empty; no retry (it does not clear within seconds) and no cache. `config.SHARED_QUOTA_CHAINS = {"linea", "celo"}` only labels them in `chainrecon chains`; the error is driven by Etherscan's text, so a chain that moves into or out of the quota needs no code change.

6. **Celo double rows.** On Celo the native coin is also the ERC-20 at 0x471EcE3750Da237f93B8E339c536989b8978a438, so `tokentx` repeats every CELO transfer. Token reads on Celo drop rows of that contract (they are still in native history); `tokens` holdings do not show it a second time. Checked in task 1.3 against a live address; if Etherscan's `txlist`/`txlistinternal` turns out to miss transfers made through the token interface, the rule flips (keep token rows, mark them native) and the design is updated.

7. **Labels.** Network codes added where a source has them: OpenSanctions (`LINEA`, `MANTLE`, `SONIC`, `CELO` if present), Binance/OKX/MEXC PoR maps in `tools/refresh_por.py`, `labels.py` explorer-chainid table (59144, 5000, 146, 130, 42220). Shipped PoR labels regenerated only if the feeds list these networks.

8. **Bridges.** `bridges.py` already iterates `config.CHAINS`; L1 bridge contracts for the new chains go into `known.json` with `type: bridge` and `entity: <chain>` only from a public, checkable source (the projects' own docs), so a trace reaching one says where to continue.

## Risks

- Linea and Celo can be unreadable for part of a day; the error says so and when it clears.
- Etherscan may move a chain to paid-only; the existing paid-plan error covers that without code change.
- Dust levels drift with prices; they are rough by design and stated in the spec.
