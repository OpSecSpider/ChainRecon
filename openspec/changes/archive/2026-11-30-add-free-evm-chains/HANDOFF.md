# Handoff — add-free-evm-chains

Branch `feat/free-evm-chains` off main 6658bde. Phase-4 item 4.9, second change (owner picked free-tier EVM chains on 2026-11-29). All tasks 1.1–3.3 done. Archived 2026-11-30 (specs evm-history and network-access synced) and merged into main on the owner's word.

Commits: proposal eaf75fb; 1.1 4f36c96; 1.2 121861f; 1.3 f3cdb71; 2.1 624b1e8; 2.2 7dd6e42; quota-past-reset 18e9357; endblock fix 053f9f0; docs and checks in the last commit.

Checks: selftest 2097/0 (sections 243–248), `openspec validate add-free-evm-chains --strict`, specs 29/29.

## Findings during the work

- **Celo (decision 6 flipped).** On chain (forno.celo.org, research only): plain CELO sends make no Transfer event; 50 of 60 sampled CELO Transfer events came from contract calls with tx value 0, missing from native txlist. So native history adds the CELO token's tokentx rows once; the all-token history leaves the contract out. Not seen live through Etherscan: Celo's shared quota was spent all morning.
- **Shared quota.** Linea read at 08:00 UTC on 2026-11-30 and was spent again within the hour while Etherscan still said "Resets 2026-11-30 00:00:00 UTC"; the error now says "spent again since its reset" when the named time has passed.
- **endblock 99,999,999.** Mantle (block ~103.9M) answered "No transactions found" for every row past 100M; Arbitrum's Etherscan ignores the bound. Default now 9,999,999,999 (`etherscan.OPEN_END`). Affects every chain's cache keys once.
- **Bridges.** No per-bridge `--chain` hint exists; nine L1 bridge labels (from docs.linea.build, docs.mantle.xyz, developers.uniswap.org for Unichain, docs.celo.org, docs.soniclabs.com) let `crosschain` see deposits; `find_arrivals` already searched every `config.CHAINS` chain.

## Live (2026-11-30, owner's free key)

- Sonic, Binance reserve 0x64de…c06d8a: profile 57 transfers, 48.75 S, label shown; trace depth 1 → 142.0M S to 0xfc00face…, 101.0M S to Binance reserve 0xf977…; verify CONSISTENT (49.00 computed vs 48.75 on chain, fees).
- Mantle 0x7819…2866: tokens read 1,000 USDC rows after the endblock fix (0 before); holdings empty because the address passes USDC through (net ≤ 0).
- Unichain 0x5438…623a: 1 transfer, verify CONSISTENT.
- Linea, Celo: shared-quota error shown (both before and after the reset time).

## Left for later

- Other free chains on Etherscan V2: Abstract, Berachain, World Chain, Sei, HyperEVM, Monad. Binance PoR also lists SEIEVM, BERA, WLD.
- The other ~164 new Binance PoR entries (separate refresh).
