# Design

## Context

New Etherscan chains are mostly data since add-free-evm-chains: `config.CHAINS` drives validation, token support and the cross-chain search, and the selftest fails when an EVM chain is missing from a per-chain map (symbol, explorers, dust, CoinGecko id, DefiLlama name). Avalanche is the first EVM chain whose history does not come from api.etherscan.io. Survey of 2026-12-01 in proposal.md. The paused add-blockscout-fallback branch routes Optimism to Blockscout inside `_call`; it is not merged, so this change does not depend on it.

## Decisions

1. **Name `avalanche`.** Not `avax` (the coin) or `avaxc` (Binance's code): the chain name matches `ETHLABELS_UNTRACED` and the other chain names. DefiLlama's `avax` stays inside `prices.py`.

2. **Routing by chain, inside `_call`.** `config.ROUTESCAN_CHAINS = {"avalanche": "https://api.routescan.io/v2/network/mainnet/evm/43114/etherscan/api"}`. For such a chain `_call` skips the Etherscan key check, sends the params without `chainid`/`apikey` to that URL, and paces with its own clock (`MIN_INTERVAL_ROUTESCAN = 0.5`). Everything above `_call` (paging, `maybe_full`, stores, logs) is unchanged, because Routescan answers in Etherscan's shape with the same 10,000-row window. Cache keys keep the `{chain}:` prefix, so they cannot mix with Etherscan's.

3. **Errors.** Errors name "Routescan (api.routescan.io)" instead of Etherscan. HTTP 429 and "rate limit" answers are retried like Etherscan's (up to 4, growing wait); a daily-limit answer (whatever wording Routescan uses — recorded in 3.1) is raised at once, saying the keyless 10,000 calls a day are spent and the wallet is not empty. Text is passed through `config.redact` as everywhere.

4. **No Etherscan key needed.** `chainrecon chains` lists Avalanche under its own line ("Routescan, keyless"). The missing-key message is shown only for Etherscan chains.

5. **Dust** 0.5 AVAX (USD 3.28 at 6.56).

6. **Labels.** eth-labels chainid 43114 moves from `ETHLABELS_UNTRACED` to the traced map with snowtrace.io (already in the label-page pattern). wallet-attribution/OKX/OpenSanctions get their Avalanche network names (checked against each file in 2.1). Binance PoR: AVAXC maps to `avalanche` only if its listed addresses have `txlist` history there (same check as refresh-binance-por); the new wallets go into `known.json`.

7. **Bridges.** Only contracts Avalanche's own docs or Core name (Avalanche Bridge on Ethereum and its C-Chain side, BTC.b if documented), read in 2.2; nothing from third-party lists. Found 2026-12-01: none — Avalanche's docs and Ava Labs' bridge-resources repo list only the bridged `.e` token contracts, so no bridge is labelled, as for Berachain, Sei, Monad, Plasma and Stable.

## Risks

- 10,000 keyless calls a day per IP: a deep trace or `crosschain` over many addresses can spend it; the error says so. An optional Routescan key is the follow-up.
- Routescan's terms restrict commercial use; ChainRecon's use is local and private, the README says where Avalanche data comes from and credits Routescan.
- Routescan could change its Etherscan-compatible surface; the selftest uses recorded answers, the live check in 3.1 confirms each action.
