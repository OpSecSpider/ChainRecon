"""XRP Ledger fetcher via the public JSON-RPC API — no API key required.

XRP is account-based like Tron, with three things the other chains lack:
exchanges take deposits on one shared account and tell customers apart by a
destination tag; a payment's `Amount` is not what arrived (a partial payment
delivers less, which is a known fake-deposit trick), so only the metadata's
`delivered_amount` counts; and a reserve locks part of every balance.

By default this reads xrplcluster.com, a non-commercial full-history cluster
listed on xrpl.org (Ripple's own s1/s2 servers ask not to be used for sustained
use). CHAINRECON_XRPL_URL points at your own rippled/Clio or another server;
its path and query are kept out of error text like an API key.
"""
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from chainrecon import config
from chainrecon.config import redact
from chainrecon.fetchers import http

DEFAULT_URL = "https://xrplcluster.com/"
DROPS = 1_000_000
TX_PAGE = 1000        # the most account_tx returns per page (checked live 2026-11-29)
LINES_PAGE = 400      # account_lines page size
INTERVAL = 0.5        # seconds between requests to one host


class XrplError(RuntimeError):
    pass


class XrplNotFound(XrplError):
    """The account is not on the validated ledger: never funded, or deleted."""


def url() -> str:
    return config.env("CHAINRECON_XRPL_URL") or DEFAULT_URL


def _pace(u: str) -> None:
    host = urlparse(u).netloc
    http.MIN_INTERVAL.setdefault(host, INTERVAL)


def rpc(method: str, params: dict, cache: bool = True, ttl: int = 3600) -> dict:
    """One JSON-RPC call; the `result` object, or XrplError. `actNotFound` is
    XrplNotFound, so a caller can tell "no such account" from "0 XRP"."""
    import json as _json
    u = url()
    _pace(u)
    p = dict(params, api_version=2)
    body = {"method": method, "params": [p]}
    key = f"xrpl:{method}:{_json.dumps(p, sort_keys=True, default=str)}"
    try:
        data = http.request_json(u, body=body, cache_key=key, ttl=ttl, cache=cache, timeout=40)
    except http.RateLimited as e:
        raise XrplError(str(e) + " (tip: set CHAINRECON_XRPL_URL to another XRP Ledger server)")
    except requests.RequestException as e:
        raise XrplError(redact(f"XRP Ledger request failed: {e}")) from None
    except ValueError as e:
        raise XrplError(redact(f"bad response from the XRP Ledger server: {e}")) from None
    if isinstance(data, dict) and "__status__" in data:
        raise XrplError(f"XRP Ledger server answered HTTP {data['__status__']}")
    res = data.get("result") if isinstance(data, dict) else None
    if not isinstance(res, dict):
        raise XrplError("XRP Ledger server sent no result")
    err = res.get("error")
    if err or res.get("status") == "error":
        if err == "actNotFound":
            raise XrplNotFound(f"account {params.get('account')} does not exist on the XRP Ledger "
                               "(never funded, or deleted)")
        raise XrplError(f"XRP Ledger error {err or 'unknown'}"
                        + (f": {str(res.get('error_message'))[:200]}" if res.get("error_message") else ""))
    return res


def account_info(account: str) -> dict:
    """`account_data` (Balance in drops, Flags, OwnerCount…) and `account_flags` of
    the validated ledger. Raises XrplNotFound for an account that does not exist."""
    res = rpc("account_info", {"account": account, "ledger_index": "validated"}, ttl=300)
    if not res.get("validated", True):
        raise XrplError("XRP Ledger server answered from an unvalidated ledger")
    return {"account_data": res.get("account_data") or {}, "account_flags": res.get("account_flags") or {}}


def balance(account: str) -> float:
    """XRP balance of the validated ledger, reserve included."""
    return int((account_info(account)["account_data"]).get("Balance") or 0) / DROPS


def requires_tag(account: str) -> Optional[bool]:
    """Does the account require a destination tag? None when it does not exist."""
    try:
        return bool(account_info(account)["account_flags"].get("requireDestinationTag"))
    except XrplNotFound:
        return None


def account_lines(account: str, max_pages: int = 5) -> List[dict]:
    """Trust lines (issued-token balances) of the account."""
    lines: List[dict] = []
    marker = None
    for _ in range(max_pages):
        p = {"account": account, "ledger_index": "validated", "limit": LINES_PAGE}
        if marker is not None:
            p["marker"] = marker
        res = rpc("account_lines", p, ttl=300)
        lines += res.get("lines") or []
        marker = res.get("marker")
        if marker is None:
            break
    return lines


def reserve() -> Tuple[float, float]:
    """(base reserve, owner reserve per object) in XRP from the validated ledger;
    (1.0, 0.2) — the values since 2024-12 — when the server does not say."""
    try:
        v = (rpc("server_info", {}, ttl=3600).get("info") or {}).get("validated_ledger") or {}
        return float(v.get("reserve_base_xrp", 1.0)), float(v.get("reserve_inc_xrp", 0.2))
    except (XrplError, TypeError, ValueError):
        return 1.0, 0.2


def account_tx(account: str, pages: int = 5, ledger_min: Optional[int] = None,
               forward: bool = False, limit: int = TX_PAGE) -> Tuple[List[dict], bool]:
    """Validated transactions of the account, newest first (oldest first with
    `forward`), at most `pages` pages of `limit`. Returns (transactions, more),
    `more` true when the history went on past the last page read."""
    out: List[dict] = []
    marker = None
    for _ in range(max(1, pages)):
        p: Dict = {"account": account, "limit": limit, "forward": forward,
                   "ledger_index_min": ledger_min if ledger_min is not None else -1,
                   "ledger_index_max": -1}
        if marker is not None:
            p["marker"] = marker
        # newest page of a live account changes; later pages and old ranges do not
        res = rpc("account_tx", p, ttl=60 if marker is None else 3600)
        out += [t for t in res.get("transactions") or [] if t.get("validated")]
        marker = res.get("marker")
        if marker is None:
            return out, False
    return out, True


def activation(account: str) -> Optional[dict]:
    """The account's first transaction (oldest first, one row): the payment that
    created it, when the server's history reaches back that far."""
    txs, _ = account_tx(account, pages=1, forward=True, limit=1)
    return txs[0] if txs else None
