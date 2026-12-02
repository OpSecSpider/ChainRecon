# Handoff — add-avalanche-chain

Branch `feat/avalanche-chain` off main e05f62f. Phase-4 item 4.9, fourth change. Owner picked Avalanche + Gnosis on 2026-12-01, then kept Avalanche only: Gnosis has no free source (gnosis.blockscout.com → gnosisscan.io paid; Routescan "chain not supported"; api.blockscout.com 402 without key) and goes to add-blockscout-fallback.

State: proposal only, waiting for the owner's "так, починай". Tasks 1.1–3.3 open.

Live facts (2026-12-01): Routescan keyless answers txlist, txlistinternal, tokentx, balance, eth_blockNumber, getLogs in Etherscan shape; window page×offset ≤ 10,000; 2 req/s, 10,000/day per IP keyless. AVAX 6.56 USD (dust 0.5 AVAX). DefiLlama `avax`.
