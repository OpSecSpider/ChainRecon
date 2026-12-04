"""Axelarscan's GMP search (spec axelar-bridge, add-axelarscan-legs).

`POST https://api.axelarscan.io/gmp/searchGMP` with a JSON body `{"txHash": …}` or
`{"messageId": …}` answers the Axelar messages of that transaction (source call,
hub execution, destination execution). Keyless; docs.axelarscan.io calls its routes
"public routes" and states no limit, so requests are spaced 0.5 s apart.

What is sent: a transaction hash or an Axelar message id that ChainRecon already
found in chain data. Never an address search, never a key. An error is raised naming
the host and is never cached (the caller stores final answers itself).
"""
from typing import Dict, List
from urllib.parse import urlparse

import requests

from chainrecon import config
from chainrecon.fetchers import http

URL = "https://api.axelarscan.io/gmp/searchGMP"
HOST = urlparse(URL).netloc
INTERVAL = 0.5
SIZE = 10


class AxelarscanError(RuntimeError):
    pass


def search(**body) -> List[Dict]:
    """The messages Axelarscan holds for `txHash=` or `messageId=` (a list, maybe empty).
    Raises AxelarscanError naming the host on any failure."""
    keys = set(body) - {"txHash", "messageId"}
    if keys or len(body) != 1 or not str(next(iter(body.values())) or "").strip():
        raise ValueError("searchGMP is asked by one txHash or messageId only")
    http.MIN_INTERVAL.setdefault(HOST, INTERVAL)
    try:
        data = http.request_json(URL, body=dict(body, size=SIZE), cache=False, timeout=30, retries=2)
    except http.RateLimited:
        raise AxelarscanError(f"{HOST} rate limit reached; the Axelar record could not be read now") from None
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        raise AxelarscanError(f"{HOST} answered HTTP {code}") from None
    except (requests.RequestException, ValueError) as e:
        raise AxelarscanError(config.redact(f"{HOST} request failed: {type(e).__name__}")) from None
    if not isinstance(data, dict) or "__status__" in data:
        raise AxelarscanError(f"{HOST} answered HTTP {(data or {}).get('__status__', '?') if isinstance(data, dict) else '?'}")
    if data.get("error") or not isinstance(data.get("data"), list):
        raise AxelarscanError(f"{HOST} answered without a message list"
                              + (f": {str(data.get('error'))[:120]}" if data.get("error") else ""))
    return [m for m in data["data"] if isinstance(m, dict)]
