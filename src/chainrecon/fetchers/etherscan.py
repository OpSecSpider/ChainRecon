"""Etherscan (v2 multichain) fetcher with a small SQLite cache.

The blockchain is public: every transaction is queryable. This module wraps the
Etherscan API and caches responses so repeated traces don't re-hit the API.

Etherscan's free plan does not cover every chain: BNB Chain, Base and Optimism
need a paid plan. Etherscan says so in an error, which used to pass for an
empty history — a wallet there looked untouched. Now any error Etherscan
returns is raised (and never cached); only "No transactions found" is empty.

Avalanche (Routescan) and XRPL EVM (its Blockscout explorer) are read from keyless
Etherscan-compatible APIs instead (config.KEYLESS_EVM_APIS, add-avalanche-chain,
add-xrpl-evm-axelar): same parameters, same answers, no chainid and no key sent,
each host paced on its own clock.

Optimism is read from Blockscout instead (config.BLOCKSCOUT_API, add-blockscout-fallback)
when there is no Etherscan key or Etherscan answers that the chain needs a paid
plan: api.blockscout.com with chain_id and BLOCKSCOUT_API_KEY when that key is set,
else the chain's keyless public instance. Gnosis has no keyless instance: it is
read from api.blockscout.com only with that key (decision 11). Same parameters,
same answers.
"""
import json
import sqlite3
import re
import time
from datetime import datetime, timezone
from typing import List, Dict, Optional

import requests

from chainrecon import config


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(config.CACHE_DB)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS cache ("
        "  key TEXT PRIMARY KEY,"
        "  ts INTEGER,"
        "  payload TEXT)"
    )
    return conn


def _cache_get(key: str, max_age: int = 3600) -> Optional[dict]:
    conn = _db()
    row = conn.execute("SELECT ts, payload FROM cache WHERE key=?", (key,)).fetchone()
    conn.close()
    if not row:
        return None
    ts, payload = row
    if time.time() - ts > max_age:
        return None
    return json.loads(payload)


def _cache_put(key: str, payload: dict) -> None:
    conn = _db()
    conn.execute(
        "INSERT OR REPLACE INTO cache(key, ts, payload) VALUES (?,?,?)",
        (key, int(time.time()), json.dumps(payload)),
    )
    conn.commit()
    conn.close()


class EtherscanError(RuntimeError):
    pass


def _empty(data: dict) -> bool:
    """A valid answer with nothing in it ("No transactions found") — not an error."""
    return str(data.get("message", "")).startswith("No ") or isinstance(data.get("result"), list)


def _failed(data: dict) -> bool:
    return str(data.get("status")) == "0" and not _empty(data)


MIN_INTERVAL = 0.22        # the free plan allows 5 calls a second
_last_call = 0.0
MIN_INTERVAL_ROUTESCAN = config.KEYLESS_EVM_APIS["avalanche"]["interval"]  # 2 calls a second
_last_keyless: Dict[str, float] = {}      # host URL -> time of its last request
RETRIES = 4
TIMEOUT_RETRIES = 2        # Blockscout read timeouts asked again (2.1 live)


def _daily_limit(text: str) -> bool:
    t = text.lower()
    return any(w in t for w in ("daily", "per day", "/day", "day limit", "calls/day"))


def _wait_header(headers) -> float:
    """Seconds a 429 asks to wait: Retry-After, else Blockscout's x-ratelimit-reset
    (milliseconds); at most 60."""
    headers = headers or {}
    try:
        after = float(headers.get("Retry-After", 0) or 0)
    except ValueError:
        after = 0.0
    if not after:
        try:
            after = float(headers.get("x-ratelimit-reset", 0) or 0) / 1000
        except ValueError:
            after = 0.0
    return min(after, 60.0)


def _keyless(chain: str, params: Dict[str, str], cache_age: int, cache: bool,
             _tries: int = 0) -> dict:
    """One request to a keyless Etherscan-compatible host (add-avalanche-chain decisions
    2-3, add-xrpl-evm-axelar decisions 2-3): the Etherscan params without chainid or key.
    429 and "rate limit" answers are retried; a daily limit is raised at once; a
    Blockscout status "2" (internal transactions not yet indexed) is an error. Errors
    are never cached."""
    api = config.KEYLESS_EVM_APIS[chain]
    url = api["url"]
    where = source_name(chain)
    key = f"{chain}:" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    from chainrecon.fetchers import http
    cached = None if (http.FRESH or not cache) else _cache_get(key, cache_age)
    if cached is not None and not _failed(cached):
        return cached

    def spent() -> EtherscanError:
        return EtherscanError(
            f"{where} daily limit for keyless use is spent ({api.get('daily') or 'its daily allowance'}). Wait for "
            f"it to refill; ChainRecon cannot read {chain} until then — it is not that the "
            "wallet is empty.")

    wait = api["interval"] - (time.time() - _last_keyless.get(url, 0.0))
    if wait > 0:
        time.sleep(wait)
    _last_keyless[url] = time.time()
    try:
        resp = requests.get(url, params=params, timeout=30)
        code = getattr(resp, "status_code", 200)
        if code == 429:
            text = getattr(resp, "text", "") or ""
            if api.get("daily") and _daily_limit(text):
                raise spent()
            if _tries < RETRIES:
                time.sleep(max(_wait_header(getattr(resp, "headers", None)), 1 + _tries))
                return _keyless(chain, params, cache_age, cache, _tries + 1)
            raise EtherscanError(
                f"{where} rate limit reached (HTTP 429 after {RETRIES} retries). Wait a little, "
                f"or lower --depth/--branching; the wallet on {chain} is not empty.")
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as e:
        raise EtherscanError(config.redact(f"{where} request failed: {e}")) from None
    if str(data.get("status")) == "2":
        raise EtherscanError(
            f"{where} has not indexed this address's internal transactions yet "
            f"({str(data.get('message') or '')[:120]}). Try again later; the list on {chain} "
            "is not empty for that reason.")
    if _failed(data):
        said = str(data.get("result") or data.get("message") or "")
        if api.get("daily") and _daily_limit(said):
            raise spent()
        if "rate limit" in said.lower() and _tries < RETRIES:
            time.sleep(1 + _tries)
            return _keyless(chain, params, cache_age, cache, _tries + 1)
        raise EtherscanError(f"{where} answered: {said}")
    if cache:
        _cache_put(key, data)
    return data

MIN_INTERVAL_BLOCKSCOUT = 0.25     # keyless public instance
MIN_INTERVAL_BLOCKSCOUT_KEY = 0.22 # api.blockscout.com, free key: 5 a second
_last_blockscout = 0.0
_switched = set()          # chains moved to Blockscout in this run after Etherscan's paid-plan answer
RETRIES = 4


def _host(url: str) -> str:
    return url.split("//", 1)[-1].split("/", 1)[0]


def has_blockscout(chain: str) -> bool:
    """Whether Blockscout can serve `chain` in this run: a keyless instance, or
    api.blockscout.com with BLOCKSCOUT_API_KEY (Gnosis: only the latter, decision 11)."""
    return chain in config.BLOCKSCOUT_API or (
        bool(config.BLOCKSCOUT_API_KEY) and chain in config.BLOCKSCOUT_CHAIN_ID)


def uses_blockscout(chain: str) -> bool:
    """Whether `chain` is read from Blockscout in this run."""
    return has_blockscout(chain) and (not config.ETHERSCAN_API_KEY or chain in _switched)


def _no_source(chain: str) -> str:
    """The stop for a chain Blockscout could serve only with its key (Gnosis)."""
    return (f"{chain} needs BLOCKSCOUT_API_KEY (free, https://dev.blockscout.com; then run: "
            "export BLOCKSCOUT_API_KEY=xxxx) or a paid Etherscan API plan "
            f"(https://etherscan.io/apis). Without either, ChainRecon cannot read {chain} — "
            "it is not that the wallet is empty.")


def _blockscout_url(chain: str) -> str:
    """api.blockscout.com with BLOCKSCOUT_API_KEY, else the chain's public instance."""
    return config.BLOCKSCOUT_PRO if config.BLOCKSCOUT_API_KEY else config.BLOCKSCOUT_API[chain]


def source_name(chain: str) -> str:
    """The service a chain's EVM data comes from in this run, for notes and errors."""
    api = config.KEYLESS_EVM_APIS.get(chain)
    if api:
        return api["name"]
    if uses_blockscout(chain):
        return f"Blockscout ({_host(_blockscout_url(chain))})"
    return "Etherscan"


def _reset_minutes(resp) -> Optional[int]:
    """Minutes until a Blockscout limit resets (x-ratelimit-reset, milliseconds), or None."""
    try:
        ms = int(str((getattr(resp, "headers", None) or {}).get("x-ratelimit-reset", "")))
    except ValueError:
        return None
    return max(1, -(-ms // 60_000)) if ms > 0 else None


def _blockscout(chain: str, params: Dict[str, str], cache_age: int, cache: bool,
                _tries: int = 0) -> dict:
    """One Blockscout request: with BLOCKSCOUT_API_KEY to api.blockscout.com with
    chain_id and the key, without it to the chain's public instance with neither
    (decision 9). status "2" (rows, but some not yet indexed) is a valid answer,
    never cached, marked `_incomplete` (decision 4). Keyless 429 is not retried."""
    keyed = bool(config.BLOCKSCOUT_API_KEY)
    url = _blockscout_url(chain)
    key = f"blockscout:{chain}:" + "&".join(f"{k}={v}" for k, v in sorted(params.items()))
    q = dict(params)
    if keyed:
        q["chain_id"] = str(config.BLOCKSCOUT_CHAIN_ID[chain])
        q["apikey"] = config.BLOCKSCOUT_API_KEY
    from chainrecon.fetchers import http
    cached = None if (http.FRESH or not cache) else _cache_get(key, cache_age)
    if cached is not None and not _failed(cached) and str(cached.get("status")) != "2":
        return cached
    where = f"Blockscout ({_host(url)})"

    global _last_blockscout
    interval = MIN_INTERVAL_BLOCKSCOUT_KEY if keyed else MIN_INTERVAL_BLOCKSCOUT
    wait = interval - (time.time() - _last_blockscout)
    if wait > 0:
        time.sleep(wait)
    _last_blockscout = time.time()
    try:
        resp = requests.get(url, params=q, timeout=30)
        code = getattr(resp, "status_code", 200)
        if code == 429 and not keyed:
            mins = _reset_minutes(resp)
            when = f" about {mins} min until it resets." if mins else ""
            raise EtherscanError(
                f"{where} limit reached: the public instance allows few requests without a key;"
                f"{when} A free BLOCKSCOUT_API_KEY (https://dev.blockscout.com) lifts it, "
                "then run: export BLOCKSCOUT_API_KEY=xxxx")
        if code == 429 and _tries < RETRIES:
            time.sleep(1 + _tries)
            return _blockscout(chain, params, cache_age, cache, _tries + 1)
        if code in (401, 402, 403) and keyed:
            raise EtherscanError(
                f"{where} refused the request (HTTP {code}): check BLOCKSCOUT_API_KEY, "
                f"or {chain} needs a paid Blockscout plan.")
        resp.raise_for_status()
        data = resp.json()
    except requests.Timeout as e:
        # a heavy address's internal list can take over 30 s cold and seconds once warm
        # (api.blockscout.com, seen live 2026-12-05): ask again before giving up
        if _tries < TIMEOUT_RETRIES:
            return _blockscout(chain, params, cache_age, cache, _tries + 1)
        hint = "" if keyed else (" The public instance is slow and limited without a key; a free "
                                 "BLOCKSCOUT_API_KEY (https://dev.blockscout.com) reads from "
                                 "api.blockscout.com instead.")
        raise EtherscanError(config.redact(f"{where} request failed: {e}.{hint}")) from None
    except (requests.RequestException, ValueError) as e:
        raise EtherscanError(config.redact(f"{where} request failed: {e}")) from None
    if str(data.get("status")) == "2":
        data["_incomplete"] = True
        return data
    if _failed(data):
        said = str(data.get("result") or data.get("message") or "")
        if "rate limit" in said.lower() and _tries < RETRIES:
            time.sleep(1 + _tries)
            return _blockscout(chain, params, cache_age, cache, _tries + 1)
        raise EtherscanError(f"{where} answered: {said}")
    if cache:
        _cache_put(key, data)
    return data


def _switch(chain: str) -> None:
    import sys
    _switched.add(chain)
    how = "with BLOCKSCOUT_API_KEY" if config.BLOCKSCOUT_API_KEY else "no key sent"
    print(f"Etherscan's free plan does not cover {chain}; reading it from "
          f"{_host(_blockscout_url(chain))} (Blockscout), {how}.", file=sys.stderr)


def _call(chain: str, params: Dict[str, str], cache_age: int = 3600, _tries: int = 0,
          cache: bool = True) -> dict:
    """One Etherscan request. cache=False neither reads nor writes the HTTP cache
    (pool event pages: large, and stored in their own table instead)."""
    if chain not in config.CHAINS:
        raise EtherscanError(f"unsupported chain '{chain}'. Options: {list(config.CHAINS)}")
    if chain in config.KEYLESS_EVM_APIS:
        return _keyless(chain, params, cache_age, cache)
    if uses_blockscout(chain):
        return _blockscout(chain, params, cache_age, cache)
    if not config.ETHERSCAN_API_KEY and chain in config.BLOCKSCOUT_CHAIN_ID:
        raise EtherscanError(_no_source(chain))
    if not config.ETHERSCAN_API_KEY:
        raise EtherscanError(
            "No API key. Get a free one at https://etherscan.io/myapikey "
            "then run: export ETHERSCAN_API_KEY=xxxx"
        )
    q = {
        "chainid": config.CHAINS[chain],
        "apikey": config.ETHERSCAN_API_KEY,
        **params,
    }
    key = f"{chain}:" + "&".join(f"{k}={v}" for k, v in sorted(q.items()) if k != "apikey")
    from chainrecon.fetchers import http
    cached = None if (http.FRESH or not cache) else _cache_get(key, cache_age)
    if cached is not None and not _failed(cached):      # older versions cached errors too
        return cached

    global _last_call
    wait = MIN_INTERVAL - (time.time() - _last_call)
    if wait > 0:
        time.sleep(wait)
    _last_call = time.time()
    try:
        resp = requests.get(config.ETHERSCAN_BASE, params=q, timeout=30)
        resp.raise_for_status()
        data = resp.json()
    except (requests.RequestException, ValueError) as e:
        # the error text carries the URL, and the URL carries apikey=…
        raise EtherscanError(config.redact(f"Etherscan request failed: {e}")) from None
    if _failed(data):
        said = str(data.get("result") or data.get("message") or "")
        if "rate limit" in said.lower() and _tries < RETRIES:
            time.sleep(1 + _tries)
            return _call(chain, params, cache_age, _tries + 1, cache)
        if "free api limit reached" in said.lower():
            # a shared daily allowance for every free key on this chain; it does not
            # clear in seconds, so no retry (add-free-evm-chains decision 5)
            m = re.search(r"Resets\s+(\d{4}-\d\d-\d\d)[ T](\d\d:\d\d)(?::\d\d)?\s*UTC", said)
            until = "until Etherscan's next daily reset"
            if m:
                at = f"{m.group(1)} {m.group(2)} UTC"
                try:
                    when = datetime.strptime(at, "%Y-%m-%d %H:%M UTC").replace(tzinfo=timezone.utc)
                except ValueError:
                    when = None
                # the named reset can lie in the past: the allowance refilled and was
                # spent again by other free keys (seen live 2026-11-30)
                until = (f"until {at}" if when is None or when > datetime.now(timezone.utc)
                         else f"again since its reset at {at}, until Etherscan's next daily reset")
            raise EtherscanError(
                f"Etherscan's shared free quota for {chain} is spent {until}: every free key "
                f"shares one daily allowance on {chain}. Wait for the reset or use a paid "
                "Etherscan API plan (https://etherscan.io/apis). ChainRecon cannot read "
                f"{chain} until then — it is not that the wallet is empty.")
        if "not supported for this chain" in said:
            if has_blockscout(chain):
                _switch(chain)
                return _blockscout(chain, params, cache_age, cache)
            if chain in config.BLOCKSCOUT_CHAIN_ID:
                raise EtherscanError(_no_source(chain))
            raise EtherscanError(
                f"Etherscan's free plan does not cover {chain}: its history needs a paid "
                "Etherscan API plan (https://etherscan.io/apis). Without one, ChainRecon "
                f"cannot read {chain} — it is not that the wallet is empty. No keyless "
                f"source is available for {chain}.")
        raise EtherscanError(f"Etherscan answered: {said}")
    if cache:
        _cache_put(key, data)
    return data


def _rpc_balance(url: str, address: str, chain: str) -> float:
    """eth_getBalance from a chain's own JSON-RPC (not cached: a balance is "now")."""
    wait = config.KEYLESS_EVM_APIS[chain]["interval"] - (time.time() - _last_keyless.get(url, 0.0))
    if wait > 0:
        time.sleep(wait)
    _last_keyless[url] = time.time()
    try:
        resp = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": "eth_getBalance",
                                        "params": [address, "latest"]}, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        return int(str(data["result"]), 16) / config.WEI
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        raise EtherscanError(config.redact(f"{chain} JSON-RPC ({url}) balance request failed: {e}")) from None


def get_balance(address: str, chain: str = "eth") -> float:
    rpc = (config.KEYLESS_EVM_APIS.get(chain) or {}).get("balance_rpc")
    if rpc:
        return _rpc_balance(rpc, address, chain)
    data = _call(chain, {"module": "account", "action": "balance",
                         "address": address, "tag": "latest"})
    try:
        return int(data["result"]) / config.WEI
    except (KeyError, ValueError):
        return 0.0


# Etherscan's largest page: txlist and tokentx return at most 1,000 rows a call
# whatever `offset` asks (checked live 2026-11-27 with offset=10000), so a page of
# 1,000 rows is full and paging goes on (fix-etherscan-page-size decision 1).
MAX_OFFSET = 1_000


def maybe_full(n: int, asked: int) -> bool:
    """Whether a page of `n` rows, `asked` for, may have more after it. Etherscan can
    return a few rows fewer than asked although the list goes on (998 of 1,000 for
    Binance 14's txlist, 2026-11-27), so a page with at least 90 % of the rows asked
    is read on from; only a clearly short page ends a list (fix-etherscan-page-size
    decision 5)."""
    asked = max(1, int(asked))
    return n >= asked or n * 10 >= asked * 9


class Rows(list):
    """A page of a list. `incomplete`: the explorer said some entries in the range are
    not yet indexed (Blockscout status "2"), so the page may lack recent rows."""
    incomplete = False


OPEN_END = "9999999999"     # no block bound: above every chain's height (Sei is near 250M)


def _history(action: str, address: str, chain: str, limit: int, sort: str,
             startblock: Optional[int], endblock: Optional[int],
             contract: Optional[str] = None, cache: bool = True) -> List[dict]:
    """One page of an account list. With no block bounds the query is the same
    every time (endblock OPEN_END), so HTTP-cache keys stay valid between reads;
    later pages narrow the block range instead of asking for page 2 (the cursor
    survives any number of pages, Etherscan's page×offset cap does not).
    contract (token lists only) adds Etherscan's contractaddress filter."""
    params = {
        "module": "account", "action": action, "address": address,
        "startblock": str(int(startblock)) if startblock is not None else "0",
        # an open end: 99,999,999 used to be, but Mantle is past block 103M and Etherscan
        # applies the bound there, so a newer history answered "No transactions found"
        # (add-free-evm-chains 3.1, seen live 2026-11-30)
        "endblock": str(int(endblock)) if endblock is not None else OPEN_END,
        "page": "1", "offset": str(max(1, min(int(limit), MAX_OFFSET))), "sort": sort,
    }
    if contract:
        params["contractaddress"] = str(contract)
    data = _call(chain, params, cache=cache)
    result = data.get("result")
    rows = Rows(result if isinstance(result, list) else [])
    rows.incomplete = bool(data.get("_incomplete"))
    return rows


def get_txs(address: str, chain: str = "eth", limit: int = 1000,
            sort: str = "desc", *, startblock: Optional[int] = None,
            endblock: Optional[int] = None, cache: bool = True) -> List[dict]:
    """Normal (native-coin) transactions. sort='desc' (newest first) or 'asc' (oldest first).
    startblock/endblock (inclusive) bound the block range — the paging cursor.
    cache=False skips the HTTP cache (large pages stored elsewhere)."""
    return _history("txlist", address, chain, limit, sort, startblock, endblock, cache=cache)


def get_internal_txs(address: str, chain: str = "eth", limit: int = 1000,
                     sort: str = "desc", *, startblock: Optional[int] = None,
                     endblock: Optional[int] = None) -> List[dict]:
    """Internal transactions: the native coin a contract sent or received as part of a call
    (a mixer or exchange withdrawal, ETH back from a DEX swap, a multisig payout).
    startblock/endblock as in get_txs."""
    return _history("txlistinternal", address, chain, limit, sort, startblock, endblock)


def get_token_txs(address: str, chain: str = "eth", limit: int = 1000,
                  sort: str = "desc", *, contract: Optional[str] = None,
                  startblock: Optional[int] = None,
                  endblock: Optional[int] = None) -> List[dict]:
    """ERC-20 token transfers, newest first. contract narrows the list to one token
    on Etherscan's side (contractaddress) — fake tokens never fill the page;
    startblock/endblock as in get_txs. With none of them the query is the one
    ChainRecon always sent."""
    return _history("tokentx", address, chain, limit, sort, startblock, endblock, contract)


LOGS_PAGE = 1000            # getLogs returns at most 1,000 rows a call
EMPTY_RETRY_WAIT = 2.0      # seconds before asking an empty page again


def get_logs(address: str, chain: str = "eth", *, from_block: int, to_block: Optional[int] = None,
             topic0: Optional[str] = None, page: int = 1, cache: bool = False) -> List[dict]:
    """One page of a contract's event logs, oldest first, as Etherscan returns them
    (hex fields; no transaction sender). Not cached by default: callers store them."""
    params = {"module": "logs", "action": "getLogs", "address": address,
              "fromBlock": str(int(from_block)),
              "toBlock": "latest" if to_block is None else str(int(to_block)),
              "page": str(int(page)), "offset": str(LOGS_PAGE)}
    if topic0:
        params["topic0"] = topic0
    data = _call(chain, params, cache=cache)
    result = data.get("result")
    return result if isinstance(result, list) else []


def _block(row: dict) -> int:
    v = str(row.get("blockNumber", "0") or "0")
    if v.startswith("0x"):
        return int(v, 16) if len(v) > 2 else 0      # Etherscan writes zero as '0x'
    return int(v)


TX_CACHE_AGE = 30 * 24 * 3600      # a mined transaction does not change


def get_tx(tx_hash: str, chain: str = "eth") -> Optional[dict]:
    """One transaction's sender, receiver, input and value (add-xrpl-evm-axelar decisions
    4, 8): Etherscan's `proxy eth_getTransactionByHash`, or Blockscout's
    `transaction gettxinfo` on a Blockscout host (also Optimism and Gnosis when read from
    Blockscout: it has no `proxy` module, "Unknown module", seen live 2026-12-05). Values
    are ints; None when the host does not know the hash."""
    api = config.KEYLESS_EVM_APIS.get(chain) or {}
    if api.get("blockscout") or uses_blockscout(chain):
        data = _call(chain, {"module": "transaction", "action": "gettxinfo", "txhash": tx_hash},
                     cache_age=TX_CACHE_AGE)
        r = data.get("result")
        if not isinstance(r, dict):
            return None
        value = int(str(r.get("value") or "0"))
    else:
        data = _call(chain, {"module": "proxy", "action": "eth_getTransactionByHash", "txhash": tx_hash},
                     cache_age=TX_CACHE_AGE)
        r = data.get("result")
        if not isinstance(r, dict):
            return None
        v = str(r.get("value") or "0x0")
        value = int(v, 16) if v.startswith("0x") else int(v)
    return {"hash": (r.get("hash") or tx_hash), "from": (r.get("from") or "").lower(),
            "to": (r.get("to") or "").lower(), "input": (r.get("input") or "0x").lower(),
            "value": value}


def head_block(chain: str = "eth") -> int:
    """The chain's newest block number (not cached)."""
    data = _call(chain, {"module": "proxy", "action": "eth_blockNumber"}, cache=False)
    try:
        return int(str(data.get("result")), 16)
    except ValueError:
        raise EtherscanError(f"Etherscan answered: {str(data.get('result'))[:200]}") from None


def log_pages(address: str, chain: str = "eth", *, from_block: int, to_block: Optional[int] = None,
              topic0: Optional[str] = None, on_request=None):
    """Yield (rows, next_from_block) oldest first over whole blocks only.

    A full page (1,000 rows, or at least 90 % of them: see maybe_full) ends inside
    its last block; that block's rows are dropped and read again as the start of
    the next page, so a block is never split and no row is read twice or lost. A block with 1,000 or more logs is
    read alone, page by page. next_from_block is None after the last page.
    on_request() is called before every request (a cap raises from it). An empty
    page is asked again once, EMPTY_RETRY_WAIT seconds later, before it ends the list."""
    frm = int(from_block)
    tick = on_request or (lambda: None)
    while True:
        tick()
        rows = get_logs(address, chain, from_block=frm, to_block=to_block, topic0=topic0)
        if not rows:
            # Etherscan has answered an empty page for a range that holds logs (2026-11-27,
            # the 10 ETH pool from block 26,444,094): ask once more before taking it as the end
            time.sleep(EMPTY_RETRY_WAIT)
            tick()
            rows = get_logs(address, chain, from_block=frm, to_block=to_block, topic0=topic0)
        if not maybe_full(len(rows), LOGS_PAGE):     # a nearly full page is not the end
            yield rows, None
            return
        top = _block(rows[-1])
        keep = [r for r in rows if _block(r) < top]
        if keep:
            yield keep, top
            frm = top
            continue
        # one block fills the page: read that block alone, page by page
        whole, page = [], 1
        while True:
            tick()
            part = get_logs(address, chain, from_block=top, to_block=top, topic0=topic0, page=page)
            whole.extend(part)
            if not maybe_full(len(part), LOGS_PAGE):
                break
            page += 1
        nxt = top + 1
        done = to_block is not None and nxt > int(to_block)
        yield whole, None if done else nxt
        if done:
            return
        frm = nxt
