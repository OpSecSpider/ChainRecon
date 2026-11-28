# Proposal

## Why

`chainrecon --offline tokens 0xd8da6bf26964af9d7eed9e03e53415d37aa96045 --chain eth` took about 75 s on 2026-11-27, the same as online. A cProfile showed `render.holdings_table` → `prices.token_price` → `prices._get_json` making 752 HTTP requests, one per non-junk token the address holds. `--offline` promises answers from local data only, and the tokens table sent the address's whole token list to a third party anyway.

What `prices.py` does today (read on `main` 9b18cd4):

- Prices come from api.coingecko.com (`/simple/price` for native coins, `/simple/token_price/{platform}` by contract).
- `_get_json` calls `requests.get` directly. It bypasses `fetchers/http.py`, so prices are never in `cache.sqlite`, are not paced, get no 429 retry, and ignore both `chains.OFFLINE` and `--fresh`. The only cache is a dict that lives for one process.
- Every failure (no network, HTTP 429, bad JSON) becomes `None` without a word. The table shows "—" and the Total leaves the token out, so a rate-limited run looks like a wallet worth less.
- One contract per request. Checked live on 2026-11-27: keyless CoinGecko refuses more than one (`HTTP 400`, `error_code 10012`, "exceeds the allowed limit of 1 contract address"); the 515 on its reference page is the paid limit. So 752 tokens cost 752 requests, and the old code finished in 75 s only because most came back 429 and were shown as "—".
- DefiLlama's keyless price API (`coins.llama.fi/prices/current/{chain}:{contract},…`) answers several coins in one request; checked the same day for every token chain ChainRecon prices (eth, bsc, polygon, arbitrum, optimism, base, tron, sol, ton, including TON's raw `0:…` form).

The `network-access` spec allows the offline leak ("Balances, prices and explorer-tag enrichment … MAY still contact the network") and `openspec/docs/security.md` lists it as a known gap. This change closes the gap for prices only.

## What Changes

- **Offline means no price request.** With `--offline`, native and token prices come from `cache.sqlite` only, at any age. A price that is not there is unknown. No request goes to api.coingecko.com or coins.llama.fi.
- **Prices through the shared HTTP layer.** Price requests use `fetchers/http.py`: one-hour cache in `cache.sqlite` (one entry per coin, so batched and single lookups share it), pacing per host, 429 retries with `Retry-After`, and `--fresh` reads fresh prices. A "no price for this coin" answer is a valid answer and is cached like any other. Errors are not cached.
- **Token prices from DefiLlama, in batches.** `token_price` and the new `token_prices` ask coins.llama.fi, up to 100 contracts per request (`TOKEN_PRICE_BATCH`), at most 2,000 tokens per command (`TOKEN_PRICE_CAP`), so at most 20 requests. Tokens past the cap show "—" and the caption says "not priced: over the 2,000-token cap". A refused batch is split in halves down to single contracts. Native coin prices stay on CoinGecko (one request per command).
- **Output says why a price is missing.** Each command that shows USD says when prices were not fetched or could not be read:
  - `tokens`: a caption line counting unpriced tokens by reason ("not fetched, working offline", "DefiLlama has no price", "price lookup failed (DefiLlama rate limit / unreachable …)"), and the Total is labelled as the total of priced tokens only. With `--offline` and cached prices, the caption gives the date of the oldest cached price used.
  - `investigate`, `profile`, `trace`, `report` (Markdown and HTML) and `/api/profile`: when the native or asset price is unknown because of `--offline` or a failed lookup, a one-line note says so (JSON: `price_note`). Unknown USD stays "—" / `null`, never 0.
- **Other callers checked.** Every `prices.*` caller was read: `trace.build` / `build_graph` (used by `trace`, `graph`, `report`, `investigate`, case files and the web trace routes), `cli.investigate`, `cli.profile` and `webapp /api/profile` call `native_price` or `token_price` once per command. They get the same offline and cache rules through `prices.py`. `watch` uses no prices.

Not in scope: balances (`chains.balance`) and tonapi/Tronscan enrichment under `--offline` (still the known gap, now without prices); historical prices at transfer time; a CoinGecko API key; moving native prices to DefiLlama.

**Affected:** CLI `tokens`, `investigate`, `profile`, `trace`, `graph`, `report`, `case` commands that show USD; web route `/api/profile` (new `price_note` field, shown in the profile card) and trace routes through `trace.build_graph`; report Markdown/HTML/JSON (`price_note`). Modules: `prices.py`, `fetchers/http.py` (pacing entries, a `cache=False` flag, `cache_entry`), `render.py`, `cli.py`, `webapp.py`, `report.py`, `investigate.py`, `web/index.html`. Docs: `openspec/docs/architecture.md` (global modes, other hosts), `openspec/docs/security.md` (privacy, known gap), README, `ЛОКАЛЬНІ-ЗМІНИ.md`.

**Network, keys, dependencies, files:** one new host, **coins.llama.fi** (DefiLlama prices), for token prices only: keyless CoinGecko cannot price more than one token per request, which makes a large wallet cost hundreds of requests; DefiLlama prices up to 100 per request without a key. It receives `{chain}:{contract}` pairs of tokens the investigated address holds, the same data CoinGecko receives today; never the address itself and no key. api.coingecko.com is no longer asked for token prices. No API key, no dependency, no new file under `~/.chainrecon`. Prices now land in the existing `cache.sqlite` (about 100 bytes per coin). Online, fewer requests go out; offline, none.

**Caps:** `TOKEN_PRICE_BATCH = 100` contracts per request, `TOKEN_PRICE_CAP = 2,000` tokens priced per command; both module constants, no CLI option. Reaching the cap is said in the `tokens` caption. Cache: one hour online, any age offline.
