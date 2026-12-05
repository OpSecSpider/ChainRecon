"""THORChain's and MAYAChain's Midgard API (specs thorchain-swaps, mayachain-swaps).

MAYAChain (a THORChain fork) runs the same Midgard API at its own host,
midgard.mayachain.info (keyless; Liquify's gateway does not serve it);
`CHAINRECON_MAYA_MIDGARD_URL` replaces it. Every function takes the protocol.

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
MAYA_URL = "https://midgard.mayachain.info/v2"
# protocol -> (default base URL, env variable replacing it, name in error text)
ENDPOINTS = {
    "thorchain": (DEFAULT_URL, "CHAINRECON_MIDGARD_URL", "Midgard"),
    "mayachain": (MAYA_URL, "CHAINRECON_MAYA_MIDGARD_URL", "MAYAChain Midgard"),
}
PAGE = 50                     # Midgard's largest page
RETRY_STATUS = (502, 503, 504)


class MidgardError(RuntimeError):
    pass


def _endpoint(protocol: str):
    return ENDPOINTS.get(protocol) or ENDPOINTS["thorchain"]


def base_url(protocol: str = "thorchain") -> str:
    default, var, _ = _endpoint(protocol)
    return (config.env(var) or default).rstrip("/")


def host(protocol: str = "thorchain") -> str:
    u = base_url(protocol)
    return urlparse(u).netloc or u


def _failure(e: Exception, who: str = "Midgard") -> str:
    """Short cause naming the Midgard; never a URL or query string."""
    if isinstance(e, http.RateLimited):
        return f"{who}: rate limit"
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"{who}: {e.response.status_code}"
    if isinstance(e, requests.Timeout):
        return f"{who}: timed out"
    if isinstance(e, requests.ConnectionError):
        return f"{who}: unreachable"
    if isinstance(e, ValueError):
        return f"{who}: answer is not JSON"
    return config.redact(f"{who}: {e}")[:120]


def _get(path: str, params: Dict, cache: bool, protocol: str = "thorchain") -> Dict:
    who = _endpoint(protocol)[2]
    url = f"{base_url(protocol)}/{path}"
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
            raise MidgardError(_failure(e, who))
        except (http.RateLimited, requests.RequestException, ValueError) as e:
            raise MidgardError(_failure(e, who))
        if not isinstance(data, dict):
            raise MidgardError(f"{who}: unexpected answer")
        if "__status__" in data:
            raise MidgardError(f"{who}: {data['__status__']}")
        return data
    raise MidgardError(f"{who}: unavailable")


def actions_by_txid(txid: str, protocol: str = "thorchain") -> List[Dict]:
    """Midgard's actions for one inbound or outbound transaction hash (not cached
    here: thorchain.py keeps them in the thorchain_swaps table)."""
    data = _get("actions", {"txid": txid}, cache=False, protocol=protocol)
    return [a for a in data.get("actions") or [] if isinstance(a, dict)]


def actions_by_address(address: str, pages: int, protocol: str = "thorchain") -> Dict:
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
        data = _get("actions", params, cache=True, protocol=protocol)
        batch = [a for a in data.get("actions") or [] if isinstance(a, dict)]
        out.extend(batch)
        token = (data.get("meta") or {}).get("nextPageToken") or None
        if len(batch) < PAGE or not token:
            more = False
            break
        more = True
    return {"actions": out, "more": more}
