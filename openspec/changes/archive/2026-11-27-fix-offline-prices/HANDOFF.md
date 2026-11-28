# Handoff — fix-offline-prices

Branch `fix/offline-prices` (worktree `../chainrecon-offline-prices`), off `main` 9b18cd4. All tasks done; not archived, not merged.

## Done

- 1.1–1.3, 2.1–2.4, 3.1–3.3. Selftest 1710 passed, 0 failed (sections 196–198 new). `openspec validate fix-offline-prices --strict` and `openspec validate --specs --strict` pass.
- Token prices moved to DefiLlama (coins.llama.fi) on the owner's choice, 2026-11-27, after keyless CoinGecko refused more than one contract per request: `HTTP 400 {"error_code":10012,"status":{"error_message":"Number of contract addresses in the request exceeds the allowed limit of 1 contract address. …"}}`. Native prices stay on CoinGecko.

## Live, 2026-11-27 (owner's machine, `0xd8da6bf26964af9d7eed9e03e53415d37aa96045`, store within 24 hours so no Etherscan request)

| Run | Time | Requests |
|---|---|---|
| before (main) | ~75 s | 752 to CoinGecko, online and offline |
| `tokens`, cold price cache | 7.6 s | 8 to coins.llama.fi (7 × 100, 1 × 52), all HTTP 200 |
| `tokens` again within the hour | 0.3 s | 0 |
| `--offline tokens` | 0.3 s | 0 |

59 tokens priced, 693 "DefiLlama has no price", 16 junk hidden, "Total (priced tokens)" $220.9K. Offline caption: "prices from local cache, oldest 2026-11-28 06:29 UTC".

DefiLlama chain ids checked live: ethereum, bsc, polygon, arbitrum, optimism, base, tron (base58), solana, ton (friendly `EQ…` and raw `0:…`).

## For the owner

- SNOWMOON (`0xa314…b5b8`, 40,000,000 airdropped) is priced at $0.0035 with DefiLlama confidence 0.99 → $141K, most of the total. Quoted price, not a sale value; README says so. Filtering by liquidity is not in this change.
- 18 `price:token:…` rows in `~/.chainrecon/cache.sqlite` from the first (CoinGecko) live run are never read (new key prefix `price:llama:`); harmless.
- Still a known gap under `--offline`: balances and tonapi/Tronscan enrichment.

## Workflow follow-up

- Archive the change and merge `fix/offline-prices` into `main` when the owner asks.
