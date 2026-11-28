# Design

## Context

- `prices.py` (101 lines): `native_price(chain)` → `GET api.coingecko.com/api/v3/simple/price?ids=…`; `token_price(contract, chain, symbol)` → `GET /simple/token_price/{platform}?contract_addresses=…`. Stablecoin symbols on their real registry contract short-circuit to $1 with no request; a stable symbol on another contract is `None`. Results go into a process-wide dict `_cache`. `_get_json` uses `requests.get` and turns every error into `None`.
- `fetchers/http.py`: `request_json(url, params, cache_key=, ttl=)` with `cache.sqlite` (`cache(key, ts, payload)`), per-host pacing (`MIN_INTERVAL`, default 0.25 s), 429 retries with doubling delay and `Retry-After`, `RateLimited` after the retries, `{"__status__": 400|404}` for those statuses, `FRESH` skips cached reads. It has no offline switch; offline checks live in `chains.py`.
- Callers: `render.holdings_table` (one `token_price` per non-junk holding: 752 for the owner's address), `trace.build` / `build_graph` (one native or token price per trace), `cli.investigate`, `cli.profile`, `webapp /api/profile` (one native price each).
- CoinGecko reference page for `simple/token_price` (read 2026-11-27): "Maximum of 515 contract addresses per request". The page does not give a keyless rate limit or a separate keyless batch size, and does not say whether keyless calls still work; the live check (task 3.1) settles the batch size and pacing.

## Goals / Non-Goals

**Goals:** no price request under `--offline`; prices cached and paced like every other answer; unknown prices said, never counted as 0; `tokens` online in a handful of requests.

**Non-Goals:** balances and explorer tags offline; historical prices; another price source; a key.

## Decisions

### 1. One price path through `fetchers/http.py`

`prices._get_json` is removed. `prices._get` calls `http.request_json(..., cache=False)` (a new flag: the response cache is neither read nor written, because `prices` stores the answer per coin under its own key with `http.cache_put`, `TTL = 3600`):

- native: `price:native:{coingecko_id}`
- token: `price:token:{platform}:{contract_lower}`

A batched answer is split and each requested contract is written with `http.cache_put` under its key, including contracts the answer leaves out (stored as `{"usd": null}`: CoinGecko knows no price). So a later single lookup hits the same entry, and a batch only asks for contracts not cached. The in-process `_cache` dict stays as a first level.

`MIN_INTERVAL["api.coingecko.com"]` is set; 2.5 s proposed (keyless CoinGecko has been about 5–30 calls a minute), fixed after the live check. With batching, 8 requests take about 20 s of pacing on a cold cache instead of 752 unpaced calls.

### 2. Offline

`prices` reads `chains.OFFLINE` at call time. Offline, it only reads `http.cache_entry(key)` (new: the stored time and payload at any age; online callers keep `cache_get` with their TTL) and never `request_json`. A miss records reason `offline`. `--offline --fresh` together: offline wins, as for transfers.

Why any age: an offline run re-reads an old investigation; a week-old price with its date is more useful than none, and the date is shown (decision 4). Online the one-hour TTL is unchanged.

### 3. Reasons, not silence

`prices` keeps a per-command record (`prices.STATUS`, reset by `prices.reset_status()` at the start of each CLI command and web request, the way `bitcoin.WARNINGS` is):

- `offline`: not fetched, working offline
- `no_price`: CoinGecko answered without a price
- `failed`: `RateLimited`, connection error, timeout, HTTP error (one short reason, the service named, no URL query)
- `over_cap`: past `TOKEN_PRICE_CAP`
- `oldest_cached`: oldest cache timestamp used under `--offline`

Public functions keep returning `Optional[float]`; the reason is looked up with `prices.token_reason(chain, contract)` / `prices.native_reason(chain)` (reason, words), `prices.price_note(chain, asset)` (the one-line note for offline and failed) and `prices.oldest_cached()`. Errors still never raise out of `prices`: a missing price must not stop a trace, but it is now said.

### 4. Words in output

- `tokens` caption, one line per present reason, after the existing "N spam … hidden" line: "12 token(s) without a price: not fetched, working offline", "3 … CoinGecko has no price", "40 … price lookup failed (CoinGecko rate limit)", "not priced: over the 2,000-token cap (N tokens)". Offline with cached prices: "prices from local cache, oldest 2026-11-27 14:05 UTC". The total row reads "Total (priced tokens)" whenever any non-junk token is unpriced.
- `investigate` / `profile` / `trace` / `report`: when the price behind USD figures is unknown for reason `offline` or `failed`, a dim line "USD not shown: prices not fetched (working offline)" or "… price lookup failed (CoinGecko …)". Report HTML puts it next to "Parts that could not be read"; Markdown under the findings table.
- `/api/profile`: `price_note` (string or `null`); `balance_usd` stays `null` when unknown.

All text is ChainRecon's own; no token symbol or name enters these notes, so no new untrusted text reaches output.

### 5. Batching and caps

`prices.token_prices(items, chain) -> {contract: price}`; `holdings_table` calls it once with the non-junk holdings (in table order, the order `token_holdings` returns), then reads the dict. Steps:

1. Stablecoin short-circuit as today (no request).
2. First `TOKEN_PRICE_CAP = 2000` remaining contracts; the rest marked `over_cap`.
3. Cache hits removed (any age offline, one hour online).
4. Offline: the rest marked `offline`. Online: chunks of `TOKEN_PRICE_BATCH = 100`, comma-joined. Answer `{"__status__": 400}` or an error body about too many addresses → split the chunk in half and retry, down to one; a single contract that still fails is `failed`.
5. `RateLimited` after the http retries → that chunk and all later chunks are `failed` (rate limit), no more requests this command.

Largest structure in memory: the dict of at most 2,000 contract → price. Cache table: existing `cache.sqlite`, one row per coin. Incremental: only uncached contracts are asked. `--fresh`: `http.FRESH` skips cached reads and rewrites the rows. `--offline`: cache only, no request.

Data sent to api.coingecko.com is unchanged in kind: contract addresses of tokens the investigated address holds (which already reveal it through Etherscan) and native coin ids; never the address itself, never a key. Batching sends the same contracts in fewer requests.

### 6. Other callers

`trace.build` / `build_graph`, `cli.investigate`, `cli.profile`, `webapp /api/profile` keep calling `native_price` / `token_price`; the offline and cache rules live in those functions, so they follow without caller changes except reading the reason for the note (decision 4). Selftest stubs that replace `prices.native_price` keep working.

## Risks / Trade-offs

- **Stale offline prices.** Shown with the oldest date, so the reader can judge.
- **Keyless batch limit unknown.** The halving fallback keeps it correct if CoinGecko caps keyless batches below 100; the live check sets the constant.
- **Rate limit still possible on a cold cache** for very large holdings; it is now said instead of hidden.
- **Old cache rows:** none exist for prices today, so no migration.
