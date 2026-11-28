# Tasks

## 1. Price path

- [x] 1.1 Prices through `fetchers/http.py` (decision 1): per-coin cache keys, `ttl=3600`, `--fresh` honoured, `MIN_INTERVAL["api.coingecko.com"]`, `_get_json` removed. Verify: selftest with a stubbed `requests.get` — a second `native_price` / `token_price` in a new process (in-memory cache cleared) makes no request; `http.FRESH` makes one; an HTTP 502 answer is not cached; a `{}` answer is cached as no price.
- [x] 1.2 Offline (decision 2): `http.cache_entry` (any age); offline never calls `request_json`. Verify: selftest with `chains.OFFLINE = True` and a `requests.get` stub that fails the test if called — `native_price`, `token_price`, `token_prices` return cached values of any age, `None` otherwise; `--offline --fresh` still makes no request.
- [x] 1.3 Reasons (decision 3): `prices.STATUS`, `reset_status()`, `token_reason()`, `native_reason()`, `price_note()`, `oldest_cached()`; reset at each CLI command and web request. Verify: selftest — offline miss → `offline`; `{}` → `no_price`; `RateLimited` / connection error → `failed` naming CoinGecko without the URL query.

## 2. Batching and outputs

- [x] 2.1 `prices.token_prices` with `TOKEN_PRICE_BATCH = 100`, `TOKEN_PRICE_CAP = 2000`, halving on refusal, stop on rate limit (decision 5); `holdings_table` uses it. Verify: selftest — 250 uncached contracts → 3 requests; 150 cached + 100 not → 1; a stub that answers 400 above 10 contracts still prices all; 2,005 holdings → 5 marked over the cap; a rate limit on chunk 2 makes no chunk-3 request and marks the rest `failed`.
- [x] 2.2 `tokens` caption and total label (decision 4). Verify: selftest renders the table offline (cache empty: every non-junk token "—", caption "not fetched, working offline", "Total (priced tokens)"), offline with cached prices (oldest date shown), online with mixed reasons.
- [x] 2.3 Notes in `investigate`, `profile`, `trace`, `report` Markdown/HTML and `/api/profile` `price_note` (decisions 4, 6). Verify: selftest — `--offline report` on the stored fixture says prices were not fetched and has no USD figure of 0; `/api/profile` under offline has `balance_usd: null` and a `price_note`; existing report/trace checks still pass.
- [ ] 2.4 Token prices from DefiLlama (decision 1a, chosen by the owner 2026-11-27 after keyless CoinGecko refused more than one contract per request): coins.llama.fi with `{chain}:{contract}`, chain map, case kept in the request, `price:llama:` cache keys, pacing 1.0 s; the CoinGecko batch-limit handling and the 400-body passing in `http.py` from b85556f removed. Verify: selftest — requests go to coins.llama.fi with up to 100 coins, answers matched case-insensitively (Tron base58), missing coins cached as no price with "DefiLlama has no price", a chain without a map entry asks nothing; sections 196–198 pass with the DefiLlama answer shape.

## 3. Live, docs, checks

- [ ] 3.1 Live on the owner's machine: `chainrecon tokens 0xd8da6bf26964af9d7eed9e03e53415d37aa96045 --chain eth` online twice (requests counted, time; second run 0 price requests), then with `--offline` (0 requests, time); confirm DefiLlama accepts a batch of 100. Verify: numbers in HANDOFF.md.
- [ ] 3.2 Docs: `openspec/docs/architecture.md` (global modes: prices offline from cache; other hosts: CoinGecko batched, cached), `openspec/docs/security.md` (known gap now balances and enrichment only), README, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: no doc says prices are fetched under `--offline`.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no keys, 0 failed), `openspec validate fix-offline-prices --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive and merge `fix/offline-prices` into `main` when the owner asks.
- Balances and tonapi/Tronscan enrichment under `--offline` stay a known gap: a separate change if wanted.
