"""THORChain's Midgard API (spec thorchain-swaps, add-thorchain-swaps decision 1).

Keyless. The default is Liquify's public gateway — Nine Realms' and
midgard.thorchain.network no longer resolve, and THORSwap's Midgard answers
with a browser challenge, which ChainRecon does not bypass.
`CHAINRECON_MIDGARD_URL` replaces it (an own Midgard or another public one);
its path and query count as secrets in error text (`config.ENDPOINT_VARS`).

What is sent: a transaction hash (`actions?txid=`), or — only from
`chainrecon thorchain ADDRESS`, at the user's request — an address
(`actions?address=`). No key, no other identifier.
"""
import time
from typing import Dict, List, Optional
from urllib.parse import urlparse

import requests

from chainrecon import config
from chainrecon.fetchers import http

DEFAULT_URL = "https://gateway.liquify.com/chain/thorchain_midgard/v2"
PAGE = 50                     # Midgard's largest page
RETRY_STATUS = (502, 503, 504)


class MidgardError(RuntimeError):
    pass


def base_url() -> str:
    return (config.env("CHAINRECON_MIDGARD_URL") or DEFAULT_URL).rstrip("/")


def host() -> str:
    return urlparse(base_url()).netloc or base_url()


def _failure(e: Exception) -> str:
    """Short cause naming Midgard; never a URL or query string."""
    if isinstance(e, http.RateLimited):
        return "Midgard: rate limit"
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"Midgard: {e.response.status_code}"
    if isinstance(e, requests.Timeout):
        return "Midgard: timed out"
    if isinstance(e, requests.ConnectionError):
        return "Midgard: unreachable"
    if isinstance(e, ValueError):
        return "Midgard: answer is not JSON"
    return config.redact(f"Midgard: {e}")[:120]


def _get(path: str, params: Dict, cache: bool) -> Dict:
    url = f"{base_url()}/{path}"
    delay = 1.0
    for attempt in range(3):
        try:
            data = http.request_json(url, params, cache=cache, timeout=30)
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else None
            if code in RETRY_STATUS and attempt < 2:
                time.sleep(delay)
                delay *= 2
                continue
            raise MidgardError(_failure(e))
        except (http.RateLimited, requests.RequestException, ValueError) as e:
            raise MidgardError(_failure(e))
        if not isinstance(data, dict):
            raise MidgardError("Midgard: unexpected answer")
        if "__status__" in data:
            raise MidgardError(f"Midgard: {data['__status__']}")
        return data
    raise MidgardError("Midgard: unavailable")


def actions_by_txid(txid: str) -> List[Dict]:
    """Midgard's actions for one inbound or outbound transaction hash (not cached
    here: thorchain.py keeps them in the thorchain_swaps table)."""
    data = _get("actions", {"txid": txid}, cache=False)
    return [a for a in data.get("actions") or [] if isinstance(a, dict)]


def actions_by_address(address: str, pages: int) -> Dict:
    """Actions where `address` sent or received, newest first, at most `pages` pages.

    Returns {actions, more}; `more` is True when Midgard has a further page.
    Each page goes through cache.sqlite for an hour."""
    out: List[Dict] = []
    token: Optional[str] = None
    more = False
    for i in range(max(1, pages)):
        params = {"address": address, "limit": PAGE}
        if token:
            params["nextPageToken"] = token
        data = _get("actions", params, cache=True)
        batch = [a for a in data.get("actions") or [] if isinstance(a, dict)]
        out.extend(batch)
        token = (data.get("meta") or {}).get("nextPageToken") or None
        if len(batch) < PAGE or not token:
            more = False
            break
        more = True
    return {"actions": out, "more": more}
