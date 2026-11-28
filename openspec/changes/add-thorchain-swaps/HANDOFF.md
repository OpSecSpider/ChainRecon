# Handoff — add-thorchain-swaps

Phase-4 item 4.16 of the archived change `2026-11-19-add-open-attribution-sources`. Branch `feat/thorchain-swaps` off `main` 2d4839f.

## State (2026-11-28)

Proposed: proposal, design, tasks, specs (`thorchain-swaps` new, `network-access` "Known hosts only" modified). No code yet. Waiting for the owner's go-ahead.

## Live facts (2026-11-28)

- `midgard.ninerealms.com`, `thornode.ninerealms.com`, `midgard.thorchain.network`: no DNS answer.
- `midgard.thorswap.net`: Cloudflare "Just a moment…" challenge — not bypassed.
- `https://gateway.liquify.com/chain/thorchain_midgard/v2`: keyless, `/health` in sync at height 28,862,327; 15 requests in a row → 200. THORChain developer docs state 50,000 requests/day per IP for Liquify.
- `/v2/actions?txid=` matches the inbound and the outbound hash; `/v2/actions?address=` pages with `nextPageToken`; `toTimestamp` is not accepted (400 "Unknown key").
- `https://gateway.liquify.com/chain/thorchain_api/thorchain/inbound_addresses`: routers ETH `0xD37BbE5744D730a1d98d8DC97c42F0Ca46aD7146`, BSC `0xb30ec53f98ff5947ede720d32ac2da7e52a5f56b`, BASE/AVAX `0x00dc6100103BC402d490aEE3F9a5560cBd91f1d4` (BASE halted at the time).

## Open questions for the owner

- Host choice (Liquify as default, `CHAINRECON_MIDGARD_URL` to replace) — design decision 1.
- Scope: Tron/Solana memos and automatic continuation on the destination chain left out.
