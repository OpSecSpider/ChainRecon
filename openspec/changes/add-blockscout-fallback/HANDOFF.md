# HANDOFF — add-blockscout-fallback

Branch `feat/blockscout-fallback` off `main` c08993c.

## Proposal (2026-11-27)

Live check of public Blockscout instances (WETH predeploy `0x4200…0006`, no key):

- optimism.blockscout.com → 301 → explorer.optimism.io: `txlist`, `txlistinternal`, `tokentx`, `balance` in Etherscan's format. `offset=10000` gave 10,000 rows. `txlistinternal` answered `status: "2"` ("Some internal transactions within this block range have not yet been processed") with rows. Invalid address → `status 0`, "Invalid address format". Empty → `status 0`, "No transactions found". Header `x-ratelimit-limit: 10`.
- base.blockscout.com: 403 Cloudflare challenge for `/api` and `/api/v2` (curl and requests UA). Not usable.
- bsc.blockscout.com: 404, no official instance.

Scope therefore: Optimism only; Base and BSC keep the paid-plan error with a note. Awaiting owner approval.
