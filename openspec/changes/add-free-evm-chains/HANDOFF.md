# Handoff — add-free-evm-chains

Branch `feat/free-evm-chains` off main 6658bde. Phase-4 item 4.9, second change (owner picked free-tier EVM chains on 2026-11-29).

State: proposal, design, tasks and spec deltas (evm-history, network-access) written; `openspec validate add-free-evm-chains --strict` passes. No code yet. Waiting for the owner's go-ahead before task 1.1.

Live facts (2026-11-29, owner's free Etherscan key): Mantle, Sonic, Unichain answer; Linea and Celo answered "Community Free API Limit reached. Resets 2026-11-30 00:00:00 UTC" (shared daily quota); Avalanche, Gnosis paid-only; Scroll, Blast, zkSync Era, Polygon zkEVM, ApeChain not on V2; Abstract, Berachain, World, Sei, HyperEVM, Monad free (not in scope). CoinGecko: MNT 0.38, S 0.027, CELO 0.057, ETH 1,640 USD.

Next: task 1.1. Re-check Linea and Celo after 00:00 UTC to see whether they read at all on a fresh day.
