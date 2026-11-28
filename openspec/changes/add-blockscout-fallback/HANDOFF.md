# HANDOFF — add-blockscout-fallback

Branch `feat/blockscout-fallback` off `main` c08993c.

## Proposal (2026-11-27)

Live check of public Blockscout instances (WETH predeploy `0x4200…0006`, no key):

- optimism.blockscout.com → 301 → explorer.optimism.io: `txlist`, `txlistinternal`, `tokentx`, `balance` in Etherscan's format. `offset=10000` gave 10,000 rows. `txlistinternal` answered `status: "2"` ("Some internal transactions within this block range have not yet been processed") with rows. Invalid address → `status 0`, "Invalid address format". Empty → `status 0`, "No transactions found". Header `x-ratelimit-limit: 10`.
- base.blockscout.com: 403 Cloudflare challenge for `/api` and `/api/v2` (curl and requests UA). Not usable.
- bsc.blockscout.com: 404, no official instance.

Scope therefore: Optimism only; Base and BSC keep the paid-plan error with a note. Awaiting owner approval.
Approved by the owner 2026-11-27 ("Так, починай").

## 1.1 Routing (2026-11-27)

`config.BLOCKSCOUT_API = {"optimism": "https://explorer.optimism.io/api"}`. `etherscan._call` → `_blockscout` when `uses_blockscout(chain)` (no key, or chain in `_switched`); Etherscan's "not supported for this chain" on a chain in the table → `_switch` (one stderr line) and the same request to Blockscout. `_blockscout`: params as given (no apikey/chainid), own 0.25 s interval, HTTP 429 and "rate limit" retried `RETRIES`=4 times, errors "Blockscout (explorer.optimism.io) …", cache key `blockscout:{chain}:…`; status "2" returned with `_incomplete`, never cached (used in 1.2). `source_name(chain)` for notes. Paid-plan error for bsc/base adds "No keyless source is available". New selftest section 187 (12 checks). Selftest 1620/0.

## 1.2 Status 2 (2026-11-27)

`etherscan.Rows(list)` with `incomplete` from `_history`; `_evm_list` / `_evm_forward` set `info["indexing"]`, cut and not complete; `History.indexing` (native, token, oldest-first); `cut_summary` carries `indexing`, `cut_note` gives the indexing reason. `chains.transfers` does not save a read with `indexing` (design decision 4 rewritten: not stored rather than stored cut, so `_extend` cannot carry the cut forward and no new column is needed). New selftest section 188 (8 checks, incl. ≤ 1,000 rows per request on Blockscout with `--limit 5000`). Selftest 1628/0.

## 2.1 Live check — blocked on the keyless limit (2026-11-27)

`profile 0x4200…0010 --chain optimism` without a key (temporary CHAINRECON_HOME, requests counted): the first request already got HTTP 429; 5 requests (1 + 4 retries), 11 s, 0 requests with apikey/chainid. Headers: `x-ratelimit-limit: 10`, `x-ratelimit-remaining: 0`, `x-ratelimit-reset: 1077434` (ms, ≈18 min; ≈25 min after the proposal probes), `bypass-429-option: no_bypass`. So explorer.optimism.io allows about 10 keyless requests per ~30 min per IP — far below Blockscout's documented instance default (300/min). A trace needs dozens of requests.

Blockscout's multichain API (docs.blockscout.com/devs/migrate-from-etherscan, /rate-limits): `https://api.blockscout.com/v2/api?chain_id=…&module=account&action=txlist…&apikey=proapi_…`, Etherscan-compatible. Free key at dev.blockscout.com (no card): 5 RPS, 100K credits/day (≈20 credits a call, ≈5,000 calls/day). Without a key: `{"error":"Proceed with API key or make a X402 payment to continue"}` (402). `/api/json/featured-chains` (keyless): 8453 Base, 137, 324, 300, 84532 are Builder/Pro/Business only — Base is not on the free tier. Docs list BNB Chain (56) as not supported. OP Mainnet (10) supported.

Awaiting the owner's decision on scope: optional free `BLOCKSCOUT_API_KEY` → api.blockscout.com for Optimism (keyless explorer.optimism.io kept for small lookups, 429 reported at once with its reset time), or keyless only, or drop.
