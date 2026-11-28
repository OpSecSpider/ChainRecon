# Proposal

## Why

`chainrecon --offline tokens 0xd8da6bf26964af9d7eed9e03e53415d37aa96045 --chain eth` took about 75 s on 2026-11-27, the same as online. A cProfile showed `render.holdings_table` → `prices.token_price` → `prices._get_json` making 752 HTTP requests, one per non-junk token the address holds. `--offline` promises answers from local data only, and the tokens table sent the address's whole token list to a third party anyway.

What `prices.py` does today (read on `main` 9b18cd4):

- Prices come from api.coingecko.com (`/simple/price` for native coins, `/simple/token_price/{platform}` by contract). The task note named DefiLlama; the code has never used it.
- `_get_json` calls `requests.get` directly. It bypasses `fetchers/http.py`, so prices are never in `cache.sqlite`, are not paced, get no 429 retry, and ignore both `chains.OFFLINE` and `--fresh`. The only cache is a dict that lives for one process.
- Every failure (no network, HTTP 429, bad JSON) becomes `None` without a word. The table shows "—" and the Total leaves the token out, so a rate-limited run looks like a wallet worth less.
- One contract per request. CoinGecko's `token_price` takes a comma-separated list (its reference page says up to 515 per request).

The `network-access` spec allows this ("Balances, prices and explorer-tag enrichment … MAY still contact the network") and `openspec/docs/security.md` lists it as a known gap. This change closes the gap for prices only.

## What Changes

- **Offline means no price request.** With `--offline`, native and token prices come from `cache.sqlite` only, at any age. A price that is not there is unknown. No request goes to api.coingecko.com.
- **Prices through the shared HTTP layer.** Price requests use `fetchers/http.py`: one-hour cache in `cache.sqlite` (one entry per coin, so batched and single lookups share it), pacing for api.coingecko.com, 429 retries with `Retry-After`, and `--fresh` reads fresh prices. A "no price for this contract" answer is a valid answer and is cached like any other. Errors are not cached.
- **Output says why a price is missing.** Each command that shows USD says when prices were not fetched or could not be read:
  - `tokens`: a caption line counting unpriced tokens by reason ("not fetched: working offline", "CoinGecko has no price", "lookup failed: rate limit / no connection"), and the Total is labelled as the total of priced tokens only. With `--offline` and cached prices, the caption gives the date of the oldest cached price used.
  - `investigate`, `profile`, `trace`, `report` (Markdown and HTML) and `/api/profile`: when the native or asset price is unknown because of `--offline` or a failed lookup, a one-line note says so (JSON: `price_note`). Unknown USD stays "—" / `null`, never 0.
- **Token prices in batches.** `tokens` looks up all prices it needs before drawing the table: up to 100 contracts per request (`TOKEN_PRICE_BATCH`), at most 2,000 tokens per command (`TOKEN_PRICE_CAP`), so at most 20 requests. Tokens past the cap show "—" and the caption says "not priced: over the 2,000-token cap". If CoinGecko refuses a batch (HTTP 400, or a size limit for keyless use), the batch is split in halves down to single contracts. The owner's address: 752 requests → 8 on a cold cache, 0 within the hour.
- **Other callers checked.** Every `prices.*` caller was read: `trace.build` / `build_graph` (used by `trace`, `graph`, `report`, `investigate`, case files and the web trace routes), `cli.investigate`, `cli.profile` and `webapp /api/profile` call `native_price` or `token_price` once per command. They get the same offline and cache rules through `prices.py`; no other module calls CoinGecko. `watch` uses no prices.

Not in scope: balances (`chains.balance`) and tonapi/Tronscan enrichment under `--offline` (still the known gap, now without prices); historical prices at transfer time; a second price source; a CoinGecko API key.

**Affected:** CLI `tokens`, `investigate`, `profile`, `trace`, `graph`, `report`, `case` commands that show USD; web route `/api/profile` (new `price_note` field) and trace routes through `trace.build_graph`; report Markdown/HTML. Modules: `prices.py`, `fetchers/http.py` (pacing entry), `render.py`, `cli.py`, `webapp.py`, `report.py`. Docs: `openspec/docs/architecture.md` (global modes, other hosts), `openspec/docs/security.md` (known gap), README, `ЛОКАЛЬНІ-ЗМІНИ.md`.

**Network, keys, dependencies, files:** no new host (api.coingecko.com is already listed), no API key, no dependency, no new file under `~/.chainrecon`. Prices now land in the existing `cache.sqlite` (about 100 bytes per coin). Online, fewer requests go out; offline, none.

**Caps:** `TOKEN_PRICE_BATCH = 100` contracts per request, `TOKEN_PRICE_CAP = 2,000` tokens priced per command; both module constants, no CLI option. Reaching the cap is said in the `tokens` caption. Cache: one hour online, any age offline.
