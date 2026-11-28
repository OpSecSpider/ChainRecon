# Handoff — fix-offline-prices

Branch `fix/offline-prices` (worktree `../chainrecon-offline-prices`), off `main` 9b18cd4.

## Done

- 1.1–1.3, 2.1–2.3 (commits 8530edd, 4dadc2a, f17c5b8, b85556f). Selftest 1709 passed, 0 failed (sections 196–198 new).
- Docs: README, `openspec/docs/architecture.md`, `openspec/docs/security.md` updated (3.2 partly: README's "up to 100 per request" depends on the decision below; `ЛОКАЛЬНІ-ЗМІНИ.md` not yet written).

## Live, 2026-11-27 (owner's machine, `0xd8da6bf26964af9d7eed9e03e53415d37aa96045`)

- `--offline tokens`: **0.4 s, 0 requests** (was ~75 s and 752 requests to CoinGecko). 733 tokens "not fetched, working offline", 19 "CoinGecko has no price" (cached from the online run below), 16 junk hidden, "Total (priced tokens)" $92.92 (stablecoins at $1).
- Online `tokens` with batches of 100: stopped after 10 min. CoinGecko without a key refuses any request with more than one contract:
  `HTTP 400 {"error_code":10012,"status":{"error_message":"Number of contract addresses in the request exceeds the allowed limit of 1 contract address. ... subscribe to Demo plan or a paid plan ..."}}`
  (its reference page says 515; that is the paid figure). The first build halved refused batches down to single contracts and paced them 2.5 s apart, so 752 tokens would take well over 30 minutes. Fixed in b85556f: the stated limit is read from the answer and used at once (one refused request, then one per token).
- With one contract per request, 752 tokens cost 752 requests whatever the code does. The old code made them in ~75 s because most came back 429 and were shown as "—" without a word.
- DefiLlama (`coins.llama.fi/prices/current/ethereum:0x…,ethereum:0x…,coingecko:ethereum`), checked with WETH, UNI and ETH: HTTP 200, no key, several coins in one request (WETH and ETH priced; UNI absent from the answer).

## Open: owner's decision on online token prices

Batching as proposed cannot work on keyless CoinGecko. Options:

1. **DefiLlama for token prices** (keyless, many contracts per request): new host coins.llama.fi, which receives token contracts (as CoinGecko does now). Needs the proposal and the `network-access` "Known hosts only" requirement amended.
2. **Optional CoinGecko Demo key** (`COINGECKO_API_KEY`, header `x-cg-demo-api-key`): new key; the Demo per-request limit is not published on the pages read.
3. **Stay keyless CoinGecko, one contract per request**, with a much smaller cap (for example 30 tokens priced per command, about 75 s at 2.5 s apart); the rest "not priced: over the cap".

Until then `TOKEN_PRICE_BATCH = 100` and `TOKEN_PRICE_CAP = 2000` are in place; online `tokens` on a large wallet is slow (one request per token, paced).

## Left

- 3.1 online numbers after the decision; 3.2 `ЛОКАЛЬНІ-ЗМІНИ.md` and the README sentence; 3.3 final checks.
