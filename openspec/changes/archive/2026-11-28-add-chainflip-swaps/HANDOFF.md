# HANDOFF — add-chainflip-swaps

Branch `feat/chainflip-swaps` off main b8b04fc. Chainflip swaps as explicit cross-chain links beside THORChain's and MAYAChain's.

## What was built

- `chainflip.py` — vault list, marks, legs, lookups (shared `--max-swaps` state with `thorchain.py`), findings, `history_txs`, id detection.
- `fetchers/chainflip.py` — status API client: `GET {base}/v2/swaps/{id}`, pace through `http.MIN_INTERVAL`, `retries=0`, 400/404 = no record.
- `trace.py` — `chainflip_edge` / `_chainflip_lines`; Vault node, channel address and inputs swept with a vault payout are not followed; an address's flows are read once per trace (`_ctx_outflows`, graph `gflows`), so the channel look-ahead costs nothing when the address is expanded anyway.
- `store.py` v18 — `chainflip_swaps`; Bitcoin vault swaps in `thorchain_marks` under kind `chainflip`.
- `labels/chainflip_vaults.json`, `tools/refresh_chainflip_vaults.py`, curated labels "Chainflip: Vault" (entity `chainflip`, present in GraphSense's ActorPack as "Chainflip.io").
- CLI: `chainflip ID`, `crosschain` heading "Cross-chain swaps", legend names Chainflip.

## Live facts used (2026-11-28)

- Status API accepts swap id, channel id, deposit hash (ETH vault swap, ETH channel deposit, Tron channel deposit, BTC vault swap — all found); a payout hash → 404. No list-by-address.
- Rate limit: ~45 burst requests → 429 for ~12 min; 1 request / 4 s for 40+ requests fine. The explorer's GraphQL (`explorer-service-processor.chainflip.io`) has introspection off and is undocumented — not used.
- EVM and Tron channel addresses are reused: `0x08db…b045` passed 10 deposits from 10 senders to the Ethereum Vault; `TCRv…JkZb` the same to the Tron Vault.
- Bitcoin vault `bc1pypc0kf38…syssp94` lived 2026-11-18 21:54 → 2026-11-21 11:24 (1,845 tx); its first transaction has one input (127.27 BTC) from the previous vault `bc1px306unwf…3nspa`. Payouts are batched, change back to the vault, no OP_RETURN; swept deposit addresses appear as extra inputs.
- Chainflip looks paused since 2026-11-23: the newest swap id is 2,132,020 (Solana USDT → SOL, witnessed 2026-11-23 12:37 UTC, still `SWAPPING` on 2026-11-28); no higher id exists; the newest Bitcoin payout found is from 2026-11-21. So the newest vault in the file may not be the one Chainflip uses when it resumes; run the refresh tool again then.
- Bitcoin vault swap `49819c78…4fe5`: output 0 to the deposit address, output 1 `OP_RETURN 0x01 03 d56f…` (48 bytes), output 2 change.

## Decimals (task 2.2)

Checked against live swaps (prices consistent between swaps of the same day): Ethereum USDT 6 (780 USDT → 0.42520426 ETH; 5,000 USDT → 0.08550786 BTC), ETH 18, BTC 8 (0.09998996 BTC → 5,874.757225 USDC), Tron USDT 6 (10,096.015317 USDT → 0.16968812 BTC), SOL 9 (0.47003886 ETH → 11.884274532 SOL), DOT 10 (swap 1: 0.1 ETH → 31.13 DOT). BSC and Arbitrum token decimals read on-chain with `decimals()` (bsc-dataseed.bnbchain.org, arb1.arbitrum.io): BSC USDT 18, BSC USDC 18, Arbitrum USDC 6, Arbitrum USDT 6. Many recent swap ids are FLIP buy-back or liquidity-account swaps with no deposit amount.

## Vault file (task 1.1)

`labels/chainflip_vaults.json`: eth, arbitrum, bsc and tron Vault contracts from docs.chainflip.io, and 19 Bitcoin vaults from 2026-09-25 13:52 to the vault in use until 2026-11-21 11:24 (`bc1pypc0kf38…syssp94`, marked current), each with first/last transaction, transaction count and how it was found. Epochs are about 3 days (vault lifetimes 3 days, 500–2,500 transactions each).

How the list was built: the current vault from the change output of swap 2,129,789's BTC payout (`4c690090…322c`), then walked back. The first run stopped at 2026-10-31 (that vault's first transaction had several inputs: the previous vault plus swept deposit addresses), so the rule became "the input that put in at least half the value". A second run hit a mempool.space failure after 2026-10-10 and exited without writing (fixed: the tool now keeps what it found); its vaults were taken from its own output. The third run (`--start bc1p4ggk… --merge`) reached 2026-09-25, where the vault `bc1pydlq…uauwa` begins with a payout spending only deposit addresses; the tool took a 2-transaction deposit address as the "previous vault" — removed by hand, and the tool now stops at a candidate with fewer than 20 transactions. Requests: status API about 25 (swap-id search) + 1 per sampled swap at 4 s; mempool.space a full history page-through per vault (25 transactions a page).

## Live run (task 4.1, 2026-11-28, owner's machine)

Requests counted per host by wrapping `requests.Session.request`.

| command | hosts | time | result |
|---|---|---|---|
| `chainflip <ETH vault-swap hash>` | Chainflip 1 | 0.2 s | `Chainflip swap: 780 USDT → 0.42520426 ETH to 0x… on eth, tx 0xeaba3d9df9… (completed)` |
| `chainflip <ETH channel-deposit hash>` | Chainflip 1 | 0.3 s | `5000 USDT → 0.08550786 BTC to bc1q… on btc (completed)` |
| `chainflip <Tron channel-deposit hash>` | Chainflip 1 | 0.2 s | `10096.015317 USDT → 0.16968812 BTC (completed)` |
| `chainflip <BTC vault-swap hash>` | Chainflip 1 | 0.3 s | `0.09998996 BTC → 5874.757225 USDC on eth (completed)` |
| `trace <ETH sender> --asset usdt --depth 2 --branching 8` | Etherscan 8, Chainflip 5 | 18.2 s | six channel deposits recognised through the next hop (five BTC payouts, one refund back to the sender); one swap came from the store; each channel "not followed" |
| same with `--offline` | none | 0.1 s | the same six swaps from `chainflip_swaps` |
| `trace <BTC payout recipient> --direction in --depth 2` | mempool.space 1, CoinGecko 1 | 0.3 s | "Chainflip payout — the source swap cannot be looked up by payout hash"; vault not followed; nothing sent to Chainflip |

The sender, recipients and channel addresses are private users'; they are not written here.

Bybit: none of the 51 Ethereum addresses of FBI PSA 250226 (ic3.gov/PSA/2025/PSA250226) sent native ETH to a Chainflip Vault (their histories read, 102 Etherscan requests, nothing sent to Chainflip). Channel deposits were not checked: the 51 addresses paid 2,403 distinct recipients ≥ 0.1 ETH, and reading each recipient's history would cost about 2,400 Etherscan requests.

## Checks (task 4.3)

`PYTHONPATH=src .venv/bin/python3 selftest.py` 1865 passed, 0 failed (offline; sections 212–217 new); `openspec validate add-chainflip-swaps --strict` valid; `openspec validate --specs --strict` 25/25.

## Not done / later

- Solana as a deposit chain (vault program instructions); Polkadot and Assethub legs beyond their note.
- Finding the source swap of a payout (the status API has no payout index).
- Bitcoin vaults older than the shipped list (walk further with `--epochs`).
- The web UI's step trace does not show swap legs (any protocol).
- Bybit channel-deposit check (≈2,400 Etherscan requests) if the owner wants it.

## Workflow follow-up

- Archive the change and merge `feat/chainflip-swaps` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
