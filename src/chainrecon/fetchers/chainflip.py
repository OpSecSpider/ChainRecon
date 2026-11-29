"""Chainflip's swap status API (spec chainflip-swaps).

`GET {base}/v2/swaps/{id}` — the backend of Chainflip's SDK `getStatusV2`. Keyless.
`{id}` may be a swap id, a deposit channel id or a deposit transaction hash (EVM
with 0x, Tron and Bitcoin as 64 hex); a payout hash is not found (checked live
2026-11-28). `CHAINRECON_CHAINFLIP_URL` replaces the default base; its path and
query count as secrets in error text (`config.ENDPOINT_VARS`).

The host sits behind Cloudflare with a strict, unpublished limit: about 45
requests in a burst got 429 for about 12 minutes, one every 4 s was fine. So
requests are spaced `CHAINRECON_CHAINFLIP_PACE` seconds apart (default 4,
minimum 1), never retried, and the caller stops asking after the first failure.

What is sent: the id in the path. Never an address (the API has no address
search), never a key.
"""
from typing import Dict, Optional
from urllib.parse import urlparse, quote

import requests

from chainrecon import config
from chainrecon.fetchers import http

DEFAULT_URL = "https://chainflip-swap.chainflip.io"
ENV_URL, ENV_PACE = "CHAINRECON_CHAINFLIP_URL", "CHAINRECON_CHAINFLIP_PACE"
DEFAULT_PACE, MIN_PACE = 4.0, 1.0
WHO = "Chainflip status API"


class ChainflipError(RuntimeError):
    pass


def base_url() -> str:
    return (config.env(ENV_URL) or DEFAULT_URL).rstrip("/")


def host() -> str:
    u = base_url()
    return urlparse(u).netloc or u


def pace() -> float:
    try:
        p = float(config.env(ENV_PACE) or DEFAULT_PACE)
    except ValueError:
        p = DEFAULT_PACE
    return max(MIN_PACE, p)


def _failure(e: Exception) -> str:
    """Short cause; never a URL."""
    if isinstance(e, http.RateLimited):
        return "rate-limited"
    if isinstance(e, requests.HTTPError) and e.response is not None:
        return f"{WHO}: {e.response.status_code}"
    if isinstance(e, requests.Timeout):
        return f"{WHO}: timed out"
    if isinstance(e, requests.ConnectionError):
        return f"{WHO}: unreachable"
    if isinstance(e, ValueError):
        return f"{WHO}: answer is not JSON"
    return config.redact(f"{WHO}: {e}")[:120]


def swap(ident: str) -> Optional[Dict]:
    """The status answer for one id, None when Chainflip has no record of it.

    Raises ChainflipError (rate-limited, unreachable, …) — the caller stops asking."""
    h = host()
    http.MIN_INTERVAL[h] = pace()          # spaced per host by the shared HTTP layer
    url = f"{base_url()}/v2/swaps/{quote(ident, safe='-')}"
    try:
        data = http.request_json(url, None, cache=False, retries=0, timeout=30,
                                 headers={"Accept": "application/json"})
    except (http.RateLimited, requests.RequestException, ValueError) as e:
        raise ChainflipError(_failure(e))
    if not isinstance(data, dict):
        raise ChainflipError(f"{WHO}: unexpected answer")
    if data.get("__status__") in (400, 404):
        return None
    if "__status__" in data:
        raise ChainflipError(f"{WHO}: {data['__status__']}")
    if not data.get("swapId") and not data.get("state"):
        raise ChainflipError(f"{WHO}: unexpected answer")
    return data
