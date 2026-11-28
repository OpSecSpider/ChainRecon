# Design

## Context

- `prices.py` (101 lines): `native_price(chain)` → `GET api.coingecko.com/api/v3/simple/price?ids=…`; `token_price(contract, chain, symbol)` → `GET /simple/token_price/{platform}?contract_addresses=…`. Stablecoin symbols on their real registry contract short-circuit to $1 with no request; a stable symbol on another contract is `None`. Results go into a process-wide dict `_cache`. `_get_json` uses `requests.get` and turns every error into `None`.
- `fetchers/http.py`: `request_json(url, params, cache_key=, ttl=)` with `cache.sqlite` (`cache(key, ts, payload)`), per-host pacing (`MIN_INTERVAL`, default 0.25 s), 429 retries with doubling delay and `Retry-After`, `RateLimited` after the retries, `{"__status__": 400|404}` for those statuses, `FRESH` skips cached reads. It has no offline switch; offline checks live in `chains.py`.
- Callers: `render.holdings_table` (one `token_price` per non-junk holding: 752 for the owner's address), `trace.build` / `build_graph` (one native or token price per trace), `cli.investigate`, `cli.profile`, `webapp /api/profile` (one native price each).
- CoinGecko reference page for `simple/token_price` (read 2026-11-27): "Maximum of 515 contract addresses per request". Live the same day, keyless: a request with two contracts → `HTTP 400 {"error_code":10012,"status":{"error_message":"Number of contract addresses in the request exceeds the allowed limit of 1 contract address. …"}}`. Keyless CoinGecko therefore prices one token per request.
- DefiLlama, `GET https://coins.llama.fi/prices/current/{coins}` with `coins` a comma list of `{chain}:{contract}` (and `coingecko:{id}`): keyless, answers `{"coins": {"{chain}:{contract}": {"price", "symbol", "decimals", "timestamp", "confidence"}}}` and leaves out coins it does not know. Checked live 2026-11-27 on `ethereum`, `bsc`, `polygon`, `arbitrum`, `optimism`, `base`, `tron` (base58), `solana` and `ton` (both the friendly `EQ…` and the raw `0:…` form).

## Goals / Non-Goals

**Goals:** no price request under `--offline`; prices cached and paced like every other answer; unknown prices said, never counted as 0; `tokens` online in a handful of requests.

**Non-Goals:** balances and explorer tags offline; historical prices; a key; moving native prices off CoinGecko.

## Decisions

### 1. One price path through `fetchers/http.py`

`prices._get_json` is removed. `prices._get` calls `http.request_json(..., cache=False)` (a new flag: the response cache is neither read nor written, because `prices` stores the answer per coin under its own key with `http.cache_put`, `TTL = 3600`):

- native (CoinGecko): `price:native:{coingecko_id}`
- token (DefiLlama): `price:llama:{llama_chain}:{contract_lower}`; a new prefix, so the few `price:token:…` rows the first build stored from CoinGecko are never read

A batched answer is split and each requested contract is written with `http.cache_put` under its key, including contracts the answer leaves out (stored as `{"usd": null}`: DefiLlama knows no price). So a later single lookup hits the same entry, and a batch only asks for contracts not cached. The in-process `_cache` dict stays as a first level.

Pacing: `MIN_INTERVAL["api.coingecko.com"] = 2.5` s (one native price per command), `MIN_INTERVAL["coins.llama.fi"] = 1.0` s (DefiLlama publishes no keyless limit; 8 requests for the owner's wallet take under 10 s).

### 1a. Token prices from DefiLlama

Token prices move from CoinGecko to coins.llama.fi because keyless CoinGecko prices one contract per request (Context). Chain ids: eth `ethereum`, bsc `bsc`, polygon `polygon`, arbitrum `arbitrum`, optimism `optimism`, base `base`, tron `tron`, sol `solana`, ton `ton`; a chain not in the map gets no token price (no request). The contract is sent as stored (base58 and TON addresses are case-sensitive) and answers are matched case-insensitively. A price is taken only if it is a finite number ≥ 0; `confidence` is not used to drop prices (junk tokens are already left unpriced by `spam.verdict`).

Sent to coins.llama.fi: `{chain}:{contract}` of tokens the investigated address holds, at most 100 per request; never the address, never a key. That is what CoinGecko received before, one per request.

### 2. Offline

`prices` reads `chains.OFFLINE` at call time. Offline, it only reads `http.cache_entry(key)` (new: the stored time and payload at any age; online callers keep `cache_get` with their TTL) and never `request_json`. A miss records reason `offline`. `--offline --fresh` together: offline wins, as for transfers.

Why any age: an offline run re-reads an old investigation; a week-old price with its date is more useful than none, and the date is shown (decision 4). Online the one-hour TTL is unchanged.

### 3. Reasons, not silence

`prices` keeps a per-command record (`prices.STATUS`, reset by `prices.reset_status()` at the start of each CLI command and web request, the way `bitcoin.WARNINGS` is):

- `offline`: not fetched, working offline
- `no_price`: the price source answered without a price
- `failed`: `RateLimited`, connection error, timeout, HTTP error (one short reason, the service named, no URL query)
- `over_cap`: past `TOKEN_PRICE_CAP`
- `oldest_cached`: oldest cache timestamp used under `--offline`

Public functions keep returning `Optional[float]`; the reason is looked up with `prices.token_reason(chain, contract)` / `prices.native_reason(chain)` (reason, words), `prices.price_note(chain, asset)` (the one-line note for offline and failed) and `prices.oldest_cached()`. Errors still never raise out of `prices`: a missing price must not stop a trace, but it is now said.

### 4. Words in output

- `tokens` caption, one line per present reason, after the existing "N spam … hidden" line: "12 token(s) without a price: not fetched, working offline", "3 … DefiLlama has no price", "40 … price lookup failed (DefiLlama rate limit)", "not priced: over the 2,000-token cap (N tokens)". Offline with cached prices: "prices from local cache, oldest 2026-11-27 14:05 UTC". The total row reads "Total (priced tokens)" whenever any non-junk token is unpriced.
- `investigate` / `profile` / `trace` / `report`: when the price behind USD figures is unknown for reason `offline` or `failed`, a dim line "USD not shown: prices not fetched (working offline)" or "… price lookup failed (CoinGecko …)" (native) or "(DefiLlama …)" (token asset). Report HTML puts it next to "Parts that could not be read"; Markdown under the findings table.
- `/api/profile`: `price_note` (string or `null`); `balance_usd` stays `null` when unknown.

All text is ChainRecon's own; no token symbol or name enters these notes, so no new untrusted text reaches output.

### 5. Batching and caps

`prices.token_prices(items, chain) -> {contract: price}`; `holdings_table` calls it once with the non-junk holdings (in table order, the order `token_holdings` returns), then reads the dict. Steps:

1. Stablecoin short-circuit as today (no request).
2. First `TOKEN_PRICE_CAP = 2000` remaining contracts; the rest marked `over_cap`.
3. Cache hits removed (any age offline, one hour online).
4. Offline: the rest marked `offline`. Online: chunks of `TOKEN_PRICE_BATCH = 100`, comma-joined. An answer `{"__status__": 400|404}` or without a `coins` object → split the chunk in half and retry, down to one; a single contract that still fails is `failed`.
5. `RateLimited` after the http retries → that chunk and all later chunks are `failed` (rate limit), no more requests this command.

Largest structure in memory: the dict of at most 2,000 contract → price. Cache table: existing `cache.sqlite`, one row per coin. Incremental: only uncached contracts are asked. `--fresh`: `http.FRESH` skips cached reads and rewrites the rows. `--offline`: cache only, no request.

Data sent: native coin ids to api.coingecko.com, token contracts to coins.llama.fi (decision 1a); never the address itself, never a key.

### 6. Other callers

`trace.build` / `build_graph`, `cli.investigate`, `cli.profile`, `webapp /api/profile` keep calling `native_price` / `token_price`; the offline and cache rules live in those functions, so they follow without caller changes except reading the reason for the note (decision 4). Selftest stubs that replace `prices.native_price` keep working.

## Risks / Trade-offs

- **Stale offline prices.** Shown with the oldest date, so the reader can judge.
- **A new host.** coins.llama.fi sees the token list of each investigated wallet, as CoinGecko did; said in security.md. Its keyless limits are not published; the halving fallback and the stop after a rate limit keep a refusal visible.
- **DefiLlama prices thin-market tokens too.** A junk token with a pool can get a price; tokens judged junk are never priced, and the rest are shown with their amounts so the reader can judge.
- **Rate limit still possible on a cold cache** for very large holdings; it is now said instead of hidden.
- **Old cache rows:** before this change no price was cached; the first build's CoinGecko token rows use another key prefix and are ignored, so no migration.
