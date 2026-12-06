# Design

## Decisions

### 1. DefiLlama batchHistorical

`GET https://coins.llama.fi/batchHistorical?coins={"coingecko:ethereum":[t1,t2],"ethereum:0xdac…":[t3]}&searchWidth=600` (JSON in the query, URL-encoded). Keys: native coins by `prices._COINGECKO_NATIVE` (`coingecko:<id>`), tokens by `prices._LLAMA_CHAIN` (`<chain>:<contract>`); stablecoins on their real contract stay $1 without asking. Timestamps are UTC midnights. `searchWidth` 600 s first; days without an answer are asked once more with a wider width (6 h) and marked "≈".

### 2. What is sent (security)

Only coin keys and day timestamps. No address, no hash, no key. Up to 1,000 days per listing, rounded to the day and mixed with the other coins of the listing in each batch. The shared HTTP layer paces the host and handles 429 as today.

### 3. Cache table

`cache.sqlite`: `day_prices(coin TEXT, day INTEGER, price REAL NULL, confidence REAL, approx INTEGER, asked_at INTEGER, PRIMARY KEY(coin, day)) WITHOUT ROWID` (`approx` set when the 6 h ask found it or confidence < 0.9, so the ≈ mark survives offline). Largest structure: one row per (coin, day) asked — a busy year of one coin is 365 rows. A `NULL` price is retried after 24 h. `--fresh` leaves kept prices (they are fixed history); `--offline` reads only.

### 4. Caps

Per listing: ≤ 1,000 rows (unchanged), ≤ 100 pairs per request, ≤ 10 requests (`CHAINRECON_HIST_PRICE_REQUESTS`, 1–50). Reaching the cap: the remaining days are `null` and the response's `price_note` says "N days not priced (request cap)". The listing's next request asks the next days, so paging through a large listing fills the cache gradually.

### 5. Sorting

`usd_*` sorts use `usd_at` when `usd=historical`, `usd` otherwise; `null` last. The panel's switch is kept like the sort choice.
