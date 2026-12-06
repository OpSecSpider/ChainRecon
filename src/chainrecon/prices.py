"""USD price lookups, cached, paced, and silent offline.

Stablecoins on their real contract are pinned to $1. Native coins are priced by
CoinGecko (api.coingecko.com, keyless), tokens by DefiLlama (coins.llama.fi,
keyless, many coins per request: keyless CoinGecko takes one contract per
request). Both go through the shared HTTP layer (fetchers/http.py): one cache
entry per coin in cache.sqlite for an hour, per-host pacing and 429 retries,
and `--fresh` reads again.

With `--offline` (chains.OFFLINE) no price request is sent: a price comes from
cache.sqlite at any age or is unknown. An unknown price is None, shown as '—'
and never counted as 0; why it is unknown is kept per command (`token_reason`,
`native_reason`, `price_note`) so the output can say it (change fix-offline-prices).
"""
import math
import time
from typing import Dict, Iterable, List, Optional, Tuple

import requests

from chainrecon import assets
from chainrecon.fetchers import http

COINGECKO = "https://api.coingecko.com/api/v3"
LLAMA = "https://coins.llama.fi/prices/current"
TTL = 3600                      # seconds a price is reused online
TOKEN_PRICE_BATCH = 100         # token contracts per DefiLlama request
TOKEN_PRICE_CAP = 2000          # tokens priced per command; the rest are said to be over it

# symbols treated as ~$1
_STABLE = {"usdt", "usdc", "dai", "busd", "tusd", "usdp", "gusd", "frax", "lusd"}

# DefiLlama chain id per chain (checked live 2026-11-27, TON in raw and friendly form)
_LLAMA_CHAIN = {"eth": "ethereum", "bsc": "bsc", "polygon": "polygon", "arbitrum": "arbitrum",
                "optimism": "optimism", "base": "base", "tron": "tron", "sol": "solana", "ton": "ton",
                # checked live 2026-11-29 (USDC on each)
                "linea": "linea", "mantle": "mantle", "sonic": "sonic", "unichain": "unichain",
                "celo": "celo",
                # checked live 2026-11-30 (USDC/USDT on each); DefiLlama's own names
                "abstract": "abstract", "berachain": "berachain", "worldchain": "wc", "sei": "sei",
                "hyperevm": "hyperliquid", "monad": "monad", "plasma": "plasma", "stable": "stable",
                # add-avalanche-chain, checked live 2026-12-01 (USDC 0xB97E…a6E)
                "avalanche": "avax",
                # add-xrpl-evm-axelar, checked live 2026-12-02 (XRP 0xEeee…EEeE)
                "xrplevm": "xrplevm",
                # add-blockscout-fallback (DefiLlama's id for Gnosis)
                "gnosis": "xdai"}
_COINGECKO_NATIVE = {"eth": "ethereum", "bsc": "binancecoin", "polygon": "matic-network",
                     "arbitrum": "ethereum", "optimism": "ethereum", "base": "ethereum",
                     "btc": "bitcoin", "ltc": "litecoin", "doge": "dogecoin", "bch": "bitcoin-cash",
                     "tron": "tron", "sol": "solana", "ton": "the-open-network", "xrp": "ripple",
                     "linea": "ethereum", "unichain": "ethereum", "mantle": "mantle",
                     "sonic": "sonic-3", "celo": "celo",
                     "abstract": "ethereum", "worldchain": "ethereum", "berachain": "berachain-bera",
                     "sei": "sei-network", "hyperevm": "hyperliquid", "monad": "monad",
                     "plasma": "plasma", "stable": "usdt0",
                     "avalanche": "avalanche-2", "xrplevm": "ripple",
                     "gnosis": "xdai"}

# reasons a price is unknown
OFFLINE, NO_PRICE, FAILED, OVER_CAP = "offline", "no_price", "failed", "over_cap"

# in-process first level: cache key -> (stored_at, price); only real answers
_cache: Dict[str, Tuple[float, Optional[float]]] = {}
# per command: cache key -> (reason, detail)
STATUS: Dict[str, Tuple[str, str]] = {}
# per command: service -> failure that stops further requests to it; oldest offline hit
_state = {"blocked": {}, "oldest": None}


def reset_status() -> None:
    """Start a new command or web request: forget reasons and past failures."""
    STATUS.clear()
    _state["blocked"] = {}
    _state["oldest"] = None
    HIST.update(over_cap=0, failed=None, offline=0, requests=0)


def _offline() -> bool:
    from chainrecon import chains
    return bool(chains.OFFLINE)


def _fresh() -> bool:
    from chainrecon import chains
    return bool(http.FRESH or chains.FORCE_FRESH)


def _native_key(cid: str) -> str:
    return f"price:native:{cid}"


def _token_key(chain: str, contract: str) -> str:
    return f"price:llama:{_LLAMA_CHAIN.get(chain, chain)}:{(contract or '').lower()}"


def _source(key: str) -> str:
    return "CoinGecko" if key.startswith("price:native:") else "DefiLlama"


def _number(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) and v >= 0 else None


def _note(key: str, reason: str, detail: str = "") -> None:
    STATUS[key] = (reason, detail or _source(key))


def _cached(key: str) -> Tuple[bool, Optional[float]]:
    """(hit, price) from memory or cache.sqlite; offline any age, online within TTL."""
    offline = _offline()
    if _fresh() and not offline:
        return False, None
    now = time.time()
    ts_price = _cache.get(key)
    if ts_price is None:
        entry = http.cache_entry(key)
        if entry is not None and isinstance(entry[1], dict):
            ts_price = (entry[0], _number(entry[1].get("usd")))
    if ts_price is None or (not offline and now - ts_price[0] > TTL):
        return False, None
    _cache[key] = ts_price
    if offline and ts_price[1] is not None:
        old = _state["oldest"]
        _state["oldest"] = ts_price[0] if old is None else min(old, ts_price[0])
    if ts_price[1] is None:
        _note(key, NO_PRICE)
    else:
        STATUS.pop(key, None)
    return True, ts_price[1]


def _store(key: str, price: Optional[float]) -> None:
    _cache[key] = (time.time(), price)
    http.cache_put(key, {"usd": price})
    if price is None:
        _note(key, NO_PRICE)
    else:
        STATUS.pop(key, None)


def _failure(e: Exception, service: str) -> str:
    """Short cause naming the service; never a URL or query string."""
    if isinstance(e, http.RateLimited):
        return f"{service} rate limit"
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"{service} HTTP {e.response.status_code}"
    if isinstance(e, requests.Timeout):
        return f"{service} timed out"
    if isinstance(e, requests.ConnectionError):
        return f"{service} unreachable"
    if isinstance(e, ValueError):
        return f"{service} answered with something that is not JSON"
    return f"{service} request failed"


def _get(service: str, url: str, params: Optional[dict] = None):
    """One paced request; None, and no further request to the service this command, on failure."""
    try:
        return http.request_json(url, params, cache=False, timeout=15)
    except (http.RateLimited, requests.RequestException, ValueError) as e:
        _state["blocked"][service] = _failure(e, service)
        return None


def native_price(chain: str = "eth") -> Optional[float]:
    """USD price of the chain's native coin (ETH, BTC, TRX, SOL, …) from CoinGecko.

    Unknown chains return None rather than guessing — pricing a BTC balance with
    ETH's price would silently corrupt an investigation.
    """
    cid = _COINGECKO_NATIVE.get(chain)
    if cid is None:
        return None
    key = _native_key(cid)
    hit, price = _cached(key)
    if hit:
        return price
    if _offline():
        _note(key, OFFLINE)
        return None
    if "CoinGecko" in _state["blocked"]:
        _note(key, FAILED, _state["blocked"]["CoinGecko"])
        return None
    data = _get("CoinGecko", f"{COINGECKO}/simple/price", {"ids": cid, "vs_currencies": "usd"})
    if not isinstance(data, dict) or "__status__" in data:
        _note(key, FAILED, _state["blocked"].get("CoinGecko") or "CoinGecko refused the request")
        return None
    entry = data.get(cid)
    _store(key, _number(entry.get("usd")) if isinstance(entry, dict) else None)
    return _cache[key][1]


_NOT_STABLE = object()


def _stable(contract: str, chain: str, symbol: str):
    """1.0 for a real stablecoin, None for a stable symbol on another contract,
    _NOT_STABLE otherwise. A "USDT" anyone can mint is not worth a dollar."""
    if any(t.get("stable") and t["contract"].lower() == (contract or "").lower()
           for t in assets.tokens_for(chain).values()):
        return 1.0                      # a listed stablecoin (RLUSD on the XRP Ledger)
    if (symbol or "").lower() not in _STABLE:
        return _NOT_STABLE
    if not assets.tokens_for(chain):
        return 1.0                      # no registry for this chain: trust the symbol
    real = {t["symbol"].lower(): t["contract"].lower()
            for t in assets.tokens_for(chain).values() if t.get("stable")}
    if (contract or "").lower() == real.get(symbol.lower()):
        return 1.0
    return None


def token_price(contract: str, chain: str = "eth", symbol: str = "") -> Optional[float]:
    """USD price of a token by contract (see token_prices)."""
    return token_prices([{"contract": contract, "symbol": symbol}], chain).get((contract or "").lower())


def token_prices(items: Iterable[dict], chain: str = "eth", asking: bool = True) -> Dict[str, Optional[float]]:
    """{contract.lower(): price or None} for items {"contract", "symbol"}.

    Stablecoins answer without a request. Of the rest, the first TOKEN_PRICE_CAP
    distinct contracts are priced: cached answers first, then (online only)
    TOKEN_PRICE_BATCH contracts per DefiLlama request; a refused batch is split
    in halves. After a failed request (rate limit, no connection) no further
    token price request is sent in this command. With `asking=False` only stablecoins and
    cached prices answer and nothing is sent (Overview's flows,
    add-panel-overview-flows decision 3)."""
    out: Dict[str, Optional[float]] = {}
    todo: List[str] = []
    original: Dict[str, str] = {}       # base58 and TON addresses are sent as stored
    for it in items:
        contract = it.get("contract") or ""
        low = contract.lower()
        if low in out:
            continue
        if low.startswith("ibc/"):
            # an IBC denom on XRPL EVM's Cosmos side: not a contract, never sent to a price
            # API (add-xrpl-evm-cosmos-side decision 6)
            out[low] = None
            _note(_token_key(chain, low), NO_PRICE)
            continue
        s = _stable(contract, chain, it.get("symbol", ""))
        if s is _NOT_STABLE:
            todo.append(low)
            original[low] = contract
            out[low] = None
        else:
            out[low] = s
            if s is None:
                _note(_token_key(chain, low), NO_PRICE)
    for low in todo[TOKEN_PRICE_CAP:]:
        _note(_token_key(chain, low), OVER_CAP)
    ask: List[str] = []
    for low in todo[:TOKEN_PRICE_CAP]:
        hit, price = _cached(_token_key(chain, low))
        if hit:
            out[low] = price
        else:
            ask.append(low)
    if not asking:
        return out
    if _offline():
        for low in ask:
            _note(_token_key(chain, low), OFFLINE)
        return out
    if chain not in _LLAMA_CHAIN:
        for low in ask:
            _note(_token_key(chain, low), NO_PRICE)
        return out
    for i in range(0, len(ask), TOKEN_PRICE_BATCH):
        _ask_batch(chain, ask[i:i + TOKEN_PRICE_BATCH], original, out)
    return out


def _ask_batch(chain: str, chunk: List[str], original: Dict[str, str], out: dict) -> None:
    blocked = _state["blocked"].get("DefiLlama")
    if blocked:
        for low in chunk:
            _note(_token_key(chain, low), FAILED, blocked)
        return
    lc = _LLAMA_CHAIN[chain]
    data = _get("DefiLlama", f"{LLAMA}/" + ",".join(f"{lc}:{original[low]}" for low in chunk))
    if data is None:
        for low in chunk:
            _note(_token_key(chain, low), FAILED, _state["blocked"].get("DefiLlama"))
        return
    coins = data.get("coins") if isinstance(data, dict) else None
    if not isinstance(coins, dict):
        if len(chunk) > 1:
            half = len(chunk) // 2
            _ask_batch(chain, chunk[:half], original, out)
            _ask_batch(chain, chunk[half:], original, out)
            return
        _note(_token_key(chain, chunk[0]), FAILED, "DefiLlama refused the request")
        return
    answers = {str(k).lower(): v for k, v in coins.items()}
    for low in chunk:
        entry = answers.get(f"{lc}:{low}")
        price = _number(entry.get("price")) if isinstance(entry, dict) else None
        _store(_token_key(chain, low), price)
        out[low] = price


# ------------------------------------------------------------- prices on a day
# add-historical-usd: USD on a transfer's UTC day from DefiLlama's batchHistorical,
# asked only when the user picks "on the date". Only coin keys and day timestamps
# leave the machine (decision 2); answers stay in cache.sqlite `day_prices`.

HIST_URL = "https://coins.llama.fi/batchHistorical"
DAY = 86400
HIST_BATCH = 100                # coin-day pairs per request
HIST_REQUESTS = 10              # requests per listing (CHAINRECON_HIST_PRICE_REQUESTS, 1–50)
HIST_WIDTH = 600                # seconds around midnight DefiLlama may search first
HIST_WIDE = 6 * 3600            # second, wider ask for days the first missed (marked ≈)
HIST_RETRY = 24 * 3600          # a day DefiLlama had no price for is asked again after this
HIST_CONFIDENT = 0.9            # below: marked approximate

# per command: days left unpriced by the request cap, failure that stopped asking, offline misses
HIST = {"over_cap": 0, "failed": None, "offline": 0, "requests": 0}


def hist_cap() -> int:
    import os
    try:
        n = int(os.environ.get("CHAINRECON_HIST_PRICE_REQUESTS", HIST_REQUESTS))
    except ValueError:
        return HIST_REQUESTS
    return min(max(n, 1), 50)


def day_of(ts) -> int:
    """UTC midnight of a Unix time."""
    return int(ts or 0) // DAY * DAY


def _day_db():
    import sqlite3
    from chainrecon import config
    conn = sqlite3.connect(config.CACHE_DB)
    conn.execute("CREATE TABLE IF NOT EXISTS day_prices (coin TEXT, day INTEGER, price REAL, "
                 "confidence REAL, approx INTEGER NOT NULL DEFAULT 0, asked_at INTEGER, "
                 "PRIMARY KEY(coin, day)) WITHOUT ROWID")
    return conn


def _day_read(pairs: List[Tuple[str, int]]) -> Dict[Tuple[str, int], tuple]:
    """{(coin, day): (price, approx, asked_at)} of the kept answers among `pairs`."""
    import sqlite3
    out: Dict[Tuple[str, int], tuple] = {}
    by_coin: Dict[str, List[int]] = {}
    for c, d in pairs:
        by_coin.setdefault(c, []).append(d)
    try:
        conn = _day_db()
        for c, days in by_coin.items():
            for i in range(0, len(days), 500):
                part = days[i:i + 500]
                q = ("SELECT day, price, approx, asked_at FROM day_prices WHERE coin=? AND day IN (%s)"
                     % ",".join("?" * len(part)))
                for d, p, a, t in conn.execute(q, (c, *part)):
                    out[(c, d)] = (p, bool(a), t or 0)
        conn.close()
    except sqlite3.Error:
        pass
    return out


def _day_write(rows: List[tuple]) -> None:
    """rows of (coin, day, price, confidence, approx)."""
    import sqlite3
    if not rows:
        return
    now = int(time.time())
    try:
        conn = _day_db()
        conn.executemany("INSERT OR REPLACE INTO day_prices(coin, day, price, confidence, approx, asked_at) "
                         "VALUES (?,?,?,?,?,?)", [(*r, now) for r in rows])
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass


def _hist_coin(chain: str, contract: str, symbol: str = ""):
    """DefiLlama coin key of an asset, 1.0 for a real stablecoin, None when not priced."""
    if not contract:
        cid = _COINGECKO_NATIVE.get(chain)
        return f"coingecko:{cid}" if cid else None
    if contract.lower().startswith("ibc/"):
        return None
    s = _stable(contract, chain, symbol)
    if s is not _NOT_STABLE:
        return s
    if chain not in _LLAMA_CHAIN:
        return None
    c = contract.lower() if contract.lower().startswith("0x") else contract
    return f"{_LLAMA_CHAIN[chain]}:{c}"


def _ask_days(batch: List[Tuple[str, int]], width: int) -> Optional[Dict[Tuple[str, int], tuple]]:
    """One batchHistorical request: {(coin, day): (price, confidence)} found within
    `width` of the asked midnight, or None when the request failed or was refused."""
    import json
    if "DefiLlama" in _state["blocked"]:
        return None
    coins: Dict[str, List[int]] = {}
    for c, d in batch:
        coins.setdefault(c, []).append(d)
    HIST["requests"] += 1
    data = _get("DefiLlama", HIST_URL, {"coins": json.dumps(coins, separators=(",", ":")),
                                        "searchWidth": str(width)})
    got = data.get("coins") if isinstance(data, dict) else None
    if not isinstance(got, dict):
        if data is not None and "DefiLlama" not in _state["blocked"]:
            HIST["failed"] = "DefiLlama refused the request"
        return None
    answers = {str(k).lower(): v for k, v in got.items()}
    out: Dict[Tuple[str, int], tuple] = {}
    for c, days in coins.items():
        entry = answers.get(c.lower())
        pts = entry.get("prices") if isinstance(entry, dict) else None
        if not isinstance(pts, list):
            continue
        for d in days:
            best = None
            for p in pts:
                ts = p.get("timestamp") if isinstance(p, dict) else None
                price = _number(p.get("price")) if isinstance(p, dict) else None
                if not isinstance(ts, (int, float)) or price is None or abs(ts - d) > width:
                    continue
                if best is None or abs(ts - d) < abs(best[0] - d):
                    conf = p.get("confidence")
                    best = (ts, price, conf if isinstance(conf, (int, float)) else None)
            if best:
                out[(c, d)] = best[1:]
    return out


def day_prices(chain: str, items: Iterable[Tuple[str, int]], symbols: Optional[Dict[str, str]] = None
               ) -> Dict[Tuple[str, int], Tuple[Optional[float], bool]]:
    """{(contract.lower(), day): (price or None, approximate)} for (contract, day)
    pairs, "" for the native coin, `day` a UTC midnight.

    Kept answers come from cache.sqlite (also with --fresh: they are history); a day
    DefiLlama had no price for is asked again after 24 h. Online, the rest go to
    batchHistorical, newest days first, HIST_BATCH pairs a request and at most
    hist_cap() requests; days a 600 s search missed are asked once more 6 h wide and
    marked approximate. Offline nothing is sent. Why days stayed unpriced is in HIST."""
    symbols = symbols or {}
    out: Dict[Tuple[str, int], Tuple[Optional[float], bool]] = {}
    want: Dict[Tuple[str, int], List[Tuple[str, int]]] = {}
    for contract, day in items:
        low = (contract or "").lower()
        if (low, day) in out:
            continue
        coin = _hist_coin(chain, contract or "", symbols.get(low, ""))
        if coin is None or isinstance(coin, float):
            out[(low, day)] = (coin, False)
            continue
        out[(low, day)] = (None, False)
        want.setdefault((coin, day), []).append((low, day))
    if not want:
        return out
    kept = _day_read(list(want))
    now = time.time()
    offline = _offline()
    ask: List[Tuple[str, int]] = []
    for pair, keys in want.items():
        k = kept.get(pair)
        if k is not None and (k[0] is not None or offline or now - k[2] < HIST_RETRY):
            for key in keys:
                out[key] = (k[0], k[1])
        elif offline:
            HIST["offline"] += 1
        else:
            ask.append(pair)
    if not ask:
        return out
    ask.sort(key=lambda p: (-p[1], p[0]))
    cap = hist_cap()
    store: List[tuple] = []
    missed: List[Tuple[str, int]] = []
    left: List[Tuple[str, int]] = []

    def put(pair, price, conf, approx):
        approx = approx or (conf is not None and conf < HIST_CONFIDENT)
        store.append((pair[0], pair[1], price, conf, int(bool(approx))))
        for key in want[pair]:
            out[key] = (price, bool(approx) if price is not None else False)

    for i in range(0, len(ask), HIST_BATCH):
        batch = ask[i:i + HIST_BATCH]
        if HIST["requests"] >= cap or "DefiLlama" in _state["blocked"]:
            left.extend(batch)
            continue
        got = _ask_days(batch, HIST_WIDTH)
        if got is None:
            left.extend(batch)
            continue
        for pair in batch:
            if pair in got:
                put(pair, got[pair][0], got[pair][1], False)
            else:
                missed.append(pair)
    for i in range(0, len(missed), HIST_BATCH):
        batch = missed[i:i + HIST_BATCH]
        if HIST["requests"] >= cap or "DefiLlama" in _state["blocked"]:
            left.extend(batch)
            continue
        got = _ask_days(batch, HIST_WIDE)
        if got is None:
            left.extend(batch)
            continue
        for pair in batch:
            if pair in got:
                put(pair, got[pair][0], got[pair][1], True)
            else:
                put(pair, None, None, False)        # no price on that day: asked again after 24 h
    _day_write(store)
    if "DefiLlama" in _state["blocked"]:
        HIST["failed"] = _state["blocked"]["DefiLlama"]
    HIST["over_cap"] += len(left)       # not asked: the cap, or a failure that stopped asking
    return out


def hist_note() -> Optional[str]:
    """One line on days left without a price on the date in this command, or None."""
    if HIST["failed"] and HIST["over_cap"]:
        return f"USD on the date: {HIST['over_cap']:,} days not priced ({HIST['failed']})"
    if HIST["over_cap"]:
        return f"USD on the date: {HIST['over_cap']:,} days not priced (request cap) — ask again to price the next ones"
    if HIST["offline"]:
        return f"USD on the date: {HIST['offline']:,} days not priced (working offline, not kept)"
    return None


# ------------------------------------------------------------- why unknown

def _words(reason: str, detail: str) -> str:
    if reason == FAILED:
        return f"price lookup failed ({detail})"
    if reason == OVER_CAP:
        return f"over the {TOKEN_PRICE_CAP:,}-token cap"
    if reason == OFFLINE:
        return "not fetched, working offline"
    if reason == NO_PRICE:
        return f"{detail} has no price"
    return reason


def token_reason(chain: str, contract: str) -> Optional[Tuple[str, str]]:
    """(reason, words) for a token whose price is unknown in this command, else None."""
    r = STATUS.get(_token_key(chain, contract))
    return (r[0], _words(*r)) if r else None


def native_reason(chain: str) -> Optional[Tuple[str, str]]:
    cid = _COINGECKO_NATIVE.get(chain)
    r = STATUS.get(_native_key(cid)) if cid else None
    return (r[0], _words(*r)) if r else None


def price_note(chain: str, asset: Optional[dict] = None) -> Optional[str]:
    """One line when USD values are missing because prices were not fetched
    (offline) or the lookup failed; None when they are shown or simply unknown."""
    r = token_reason(chain, asset.get("contract", "")) if asset else native_reason(chain)
    if not r:
        return None
    if r[0] == OFFLINE:
        return "USD not shown: prices not fetched (working offline)"
    if r[0] == FAILED:
        return f"USD not shown: {r[1]}"
    return None


def oldest_cached() -> Optional[float]:
    """Unix time of the oldest cached price used offline in this command, or None."""
    return _state["oldest"]


def usd(amount: float, price: Optional[float]) -> Optional[float]:
    if price is None:
        return None
    return amount * price


def fmt_usd(value: Optional[float]) -> str:
    """Human-friendly USD string: $1.2M, $340.5K, $12.34, or '—'."""
    if value is None:
        return "—"
    a = abs(value)
    if a >= 1_000_000:
        return f"${value/1_000_000:.2f}M"
    if a >= 1_000:
        return f"${value/1_000:.1f}K"
    return f"${value:.2f}"
