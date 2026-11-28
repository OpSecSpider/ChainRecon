"""USD price lookups from CoinGecko (keyless), cached, paced, and silent offline.

Stablecoins on their real contract are pinned to $1. Everything else comes from
api.coingecko.com through the shared HTTP layer (fetchers/http.py): one cache
entry per coin in cache.sqlite for an hour, the host's pacing and 429 retries,
and `--fresh` reads again. Token prices are asked in batches (`token_prices`).

With `--offline` (chains.OFFLINE) no price request is sent: a price comes from
cache.sqlite at any age or is unknown. An unknown price is None, shown as '—'
and never counted as 0; why it is unknown is kept per command (`reason`,
`price_note`) so the output can say it (change fix-offline-prices).
"""
import math
import re
import time
from typing import Dict, Iterable, List, Optional, Tuple

import requests

from chainrecon import assets
from chainrecon.fetchers import http

BASE = "https://api.coingecko.com/api/v3"
TTL = 3600                      # seconds a price is reused online
TOKEN_PRICE_BATCH = 100         # contracts per token_price request (CoinGecko: up to 515)
TOKEN_PRICE_CAP = 2000          # tokens priced per command; the rest are said to be over it

# symbols treated as ~$1
_STABLE = {"usdt", "usdc", "dai", "busd", "tusd", "usdp", "gusd", "frax", "lusd"}

# CoinGecko platform id per chain
_PLATFORM = {"eth": "ethereum", "bsc": "binance-smart-chain", "polygon": "polygon-pos",
             "arbitrum": "arbitrum-one", "optimism": "optimistic-ethereum", "base": "base",
             "tron": "tron", "sol": "solana", "ton": "the-open-network"}
_COINGECKO_NATIVE = {"eth": "ethereum", "bsc": "binancecoin", "polygon": "matic-network",
                     "arbitrum": "ethereum", "optimism": "ethereum", "base": "ethereum",
                     "btc": "bitcoin", "ltc": "litecoin", "doge": "dogecoin",
                     "tron": "tron", "sol": "solana", "ton": "the-open-network"}

# reasons a price is unknown
OFFLINE, NO_PRICE, FAILED, OVER_CAP = "offline", "no_price", "failed", "over_cap"

# in-process first level: cache key -> (stored_at, price); only real answers
_cache: Dict[str, Tuple[float, Optional[float]]] = {}
# per command: cache key -> (reason, detail)
STATUS: Dict[str, Tuple[str, str]] = {}
_state = {"blocked": None, "oldest": None}   # failure that stops further requests; oldest offline hit
# contracts per request CoinGecko said it allows (keyless: 1, checked 2026-11-27); kept for the process
_learned = {"batch": None}
_LIMIT_RE = re.compile(r"allowed limit of (\d+) contract")


def reset_status() -> None:
    """Start a new command or web request: forget reasons and a past failure."""
    STATUS.clear()
    _state["blocked"] = None
    _state["oldest"] = None


def _offline() -> bool:
    from chainrecon import chains
    return bool(chains.OFFLINE)


def _fresh() -> bool:
    from chainrecon import chains
    return bool(http.FRESH or chains.FORCE_FRESH)


def _native_key(cid: str) -> str:
    return f"price:native:{cid}"


def _token_key(chain: str, contract: str) -> str:
    return f"price:token:{_PLATFORM.get(chain, 'ethereum')}:{(contract or '').lower()}"


def _number(v) -> Optional[float]:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = float(v)
    return v if math.isfinite(v) and v >= 0 else None


def _note(key: str, reason: str, detail: str = "") -> None:
    STATUS[key] = (reason, detail)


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


def _failure(e: Exception) -> str:
    """Short cause naming CoinGecko; never a URL or query string."""
    if isinstance(e, http.RateLimited):
        return "CoinGecko rate limit"
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"CoinGecko HTTP {e.response.status_code}"
    if isinstance(e, requests.Timeout):
        return "CoinGecko timed out"
    if isinstance(e, requests.ConnectionError):
        return "CoinGecko unreachable"
    if isinstance(e, ValueError):
        return "CoinGecko answered with something that is not JSON"
    return "CoinGecko request failed"


def _get(url: str, params: dict):
    """One paced request; None and the command blocked from further requests on failure."""
    try:
        return http.request_json(url, params, cache=False, timeout=15)
    except (http.RateLimited, requests.RequestException, ValueError) as e:
        _state["blocked"] = _failure(e)
        return None


def native_price(chain: str = "eth") -> Optional[float]:
    """USD price of the chain's native coin (ETH, BTC, TRX, SOL, …).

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
    if _state["blocked"]:
        _note(key, FAILED, _state["blocked"])
        return None
    data = _get(f"{BASE}/simple/price", {"ids": cid, "vs_currencies": "usd"})
    if data is None or "__status__" in data or not isinstance(data, dict):
        _note(key, FAILED, _state["blocked"] or "CoinGecko refused the request")
        return None
    entry = data.get(cid)
    _store(key, _number(entry.get("usd")) if isinstance(entry, dict) else None)
    return _cache[key][1]


_NOT_STABLE = object()


def _stable(contract: str, chain: str, symbol: str):
    """1.0 for a real stablecoin, None for a stable symbol on another contract,
    _NOT_STABLE otherwise. A "USDT" anyone can mint is not worth a dollar."""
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


def token_prices(items: Iterable[dict], chain: str = "eth") -> Dict[str, Optional[float]]:
    """{contract.lower(): price or None} for items {"contract", "symbol"}.

    Stablecoins answer without a request. Of the rest, the first TOKEN_PRICE_CAP
    distinct contracts are priced: cached answers first, then (online only)
    TOKEN_PRICE_BATCH contracts per request; a refused batch is split in halves.
    After a failed request (rate limit, no connection) no further request is sent
    in this command."""
    out: Dict[str, Optional[float]] = {}
    todo: List[str] = []
    for it in items:
        contract = it.get("contract") or ""
        low = contract.lower()
        if low in out or low in todo:
            continue
        s = _stable(contract, chain, it.get("symbol", ""))
        if s is _NOT_STABLE:
            todo.append(low)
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
    if _offline():
        for low in ask:
            _note(_token_key(chain, low), OFFLINE)
        return out
    platform = _PLATFORM.get(chain, "ethereum")
    while ask:
        n = min(TOKEN_PRICE_BATCH, _learned["batch"] or TOKEN_PRICE_BATCH)
        chunk, ask = ask[:n], ask[n:]
        _ask_batch(platform, chain, chunk, out)
    return out


def _stated_limit(data) -> Optional[int]:
    """The per-request contract limit CoinGecko names when it refuses a batch."""
    if isinstance(data, dict) and "__body__" in data:
        data = data["__body__"]
    status = data.get("status") if isinstance(data, dict) else None
    m = _LIMIT_RE.search(str(status.get("error_message", ""))) if isinstance(status, dict) else None
    return int(m.group(1)) if m and int(m.group(1)) >= 1 else None


def _ask_batch(platform: str, chain: str, chunk: List[str], out: dict) -> None:
    if _state["blocked"]:
        for low in chunk:
            _note(_token_key(chain, low), FAILED, _state["blocked"])
        return
    data = _get(f"{BASE}/simple/token_price/{platform}",
                {"contract_addresses": ",".join(chunk), "vs_currencies": "usd"})
    if data is None:
        for low in chunk:
            _note(_token_key(chain, low), FAILED, _state["blocked"])
        return
    refused = not isinstance(data, dict) or "__status__" in data or "error" in data \
        or isinstance(data.get("status"), dict)
    if refused:
        limit = _stated_limit(data)
        if limit and limit < len(chunk):
            _learned["batch"] = limit           # ask in the size it allows from now on
            for i in range(0, len(chunk), limit):
                _ask_batch(platform, chain, chunk[i:i + limit], out)
            return
        if len(chunk) > 1:
            half = len(chunk) // 2
            _ask_batch(platform, chain, chunk[:half], out)
            _ask_batch(platform, chain, chunk[half:], out)
            return
        if isinstance(data, dict) and data.get("__status__") == 404:
            _store(_token_key(chain, chunk[0]), None)        # CoinGecko knows no such token
        else:
            _note(_token_key(chain, chunk[0]), FAILED, "CoinGecko refused the request")
        return
    answers = {str(k).lower(): v for k, v in data.items()}
    for low in chunk:
        entry = answers.get(low)
        price = _number(entry.get("usd")) if isinstance(entry, dict) else None
        _store(_token_key(chain, low), price)
        out[low] = price


# ------------------------------------------------------------- why unknown

_WORDS = {OFFLINE: "not fetched, working offline",
          NO_PRICE: "CoinGecko has no price"}


def _words(reason: str, detail: str) -> str:
    if reason == FAILED:
        return f"price lookup failed ({detail or 'CoinGecko request failed'})"
    if reason == OVER_CAP:
        return f"over the {TOKEN_PRICE_CAP:,}-token cap"
    return _WORDS.get(reason, reason)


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
