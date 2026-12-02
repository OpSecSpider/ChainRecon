# Handoff — add-avalanche-chain

Branch `feat/avalanche-chain` off main e05f62f. Phase-4 item 4.9, fourth change. Owner picked Avalanche + Gnosis on 2026-12-01, then kept Avalanche only: Gnosis has no free source (gnosis.blockscout.com → gnosisscan.io paid; Routescan "chain not supported"; api.blockscout.com 402 without key) and goes to add-blockscout-fallback.

State: approved 2026-12-01 ("Так, починай"). All tasks done: 1.1 46eb496, 1.2 383cfb6, 2.1 0473d07, 2.2 115a0a0, 3.1 f31bbaf, 3.2 35e52c6, 3.3 the last commit. Nothing pushed.

Checks: selftest 2180/0 offline with no keys (sections 258–261), `openspec validate add-avalanche-chain --strict`, specs 29/29, `labels audit` checksums pass. Next: archive (network-access gains "Avalanche through Routescan, keyless"; evm-history dust adds 0.5 AVAX), merge into main and push on the owner's word.

## Live (2026-12-01, keyless: ETHERSCAN_API_KEY unset)

- profile Binance 0x48d7…9d6a: 13,604.78 AVAX ≈ $89.5K, 1,003 transfers (PARTIAL at the 1,000 limit), counterparties include other Binance reserves (0x9020…d4b3, 0x98ad…ba9d) — labels from 2.1 show.
- trace --depth 1 on it: three outflows of 4.9K–5.4K AVAX, prices from CoinGecko.
- verify Ceffu 0x04ac…19d9: CONSISTENT, 0.1 computed vs 0.099412 AVAX on chain (fees), 4 transfers.
- tokens: Ceffu wallet holds airdrop spam only (4 hidden, two nameless 2-decimal tokens from 0xa6a0…d329 are shown — empty name/symbol on chain, nothing to judge); Binance wallet QI, NXPC, ZRO ≈ $20.2K. A counterfeit "AVAX" (name "AṾAX", 0x6fea…53da) was shown unhidden → fixed (spam._NATIVE avalanche).
- No Routescan limit was hit; its limit wording is still unseen (the code matches "daily", "per day", "/day").
- 2.1: Binance feed 1,187 items, 35 AVAXC (all with C-Chain history), 19 new wallets; known.json Binance 584 → 603. wallet-attribution has 5,661 `avalanche` rows (302 `gnosis`); OKX file por_csv_2026110100 has 10,636 AVAXC rows.

## Seen, not fixed (pre-existing)

- OKX's file names Linea `ETH_LINEA`, but `bulk.OKX_NETWORKS` maps only `LINEA`, so OKX's Linea addresses are skipped.
- `spam._NATIVE` covers only eth, tron, ton, xrp (+ avalanche now): a token called BNB, POL, CELO… on its own chain is not called a counterfeit.

Live facts (2026-12-01): Routescan keyless answers txlist, txlistinternal, tokentx, balance, eth_blockNumber, getLogs in Etherscan shape; window page×offset ≤ 10,000; 2 req/s, 10,000/day per IP keyless. AVAX 6.56 USD (dust 0.5 AVAX). DefiLlama `avax`.

Archived 2026-12-01: evm-history (dust scenario adds 0.5 AVAX) and network-access ('Avalanche through Routescan, keyless' added; 'API keys go only to their own service' scenarios) synced; specs 29/29.
