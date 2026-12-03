"""Tron fetcher via TronGrid — no API key required for basic use.

Tron matters for victim cases: a very large share of everyday scams (romance
scams, fake investment platforms, "pig butchering") move USDT-TRC20 on Tron
because fees are near zero.

Tron uses an account model like EVM, but the API returns addresses in hex
(41-prefixed) for native transfers, so they're converted to the familiar base58
"T..." form here.
"""
import hashlib
from typing import List, Dict, Optional, Tuple

import requests

from chainrecon.config import redact

BASE = "https://api.trongrid.io"
SUN = 1_000_000  # 1 TRX
_B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class TronError(RuntimeError):
    pass


def hex_to_base58(h: str) -> str:
    """Convert a Tron hex address (41…) to base58check (T…)."""
    if not h:
        return ""
    if h.startswith("T"):  # already base58
        return h
    if h.startswith("0x"):
        h = h[2:]
    try:
        b = bytes.fromhex(h)
    except ValueError:
        return h
    if len(b) == 20:
        b = b"\x41" + b
    chk = hashlib.sha256(hashlib.sha256(b).digest()).digest()[:4]
    b = b + chk
    n = int.from_bytes(b, "big")
    s = ""
    while n > 0:
        n, r = divmod(n, 58)
        s = _B58[r] + s
    pad = 0
    for c in b:
        if c == 0:
            pad += 1
        else:
            break
    return "1" * pad + s


def _get(path: str, params: dict = None, timeout: int = 30):
    """Cached, throttled GET. Set TRONGRID_API_KEY for a higher rate limit."""
    import os
    from chainrecon.fetchers import http
    headers = {}
    key = os.environ.get("TRONGRID_API_KEY")
    if key:
        headers["TRON-PRO-API-KEY"] = key
    try:
        data = http.request_json(f"{BASE}{path}", params or {},
                                 timeout=timeout, headers=headers or None)
    except http.RateLimited as e:
        raise TronError(str(e))
    except requests.RequestException as e:
        raise TronError(redact(f"TronGrid request failed: {e}")) from None
    except ValueError as e:
        raise TronError(redact(f"bad response from TronGrid: {e}")) from None
    if isinstance(data, dict) and "__status__" in data:
        return {"data": []}
    return data


def balance(address: str) -> float:
    d = _get(f"/v1/accounts/{address}")
    data = d.get("data") or []
    if not data:
        return 0.0
    return (data[0].get("balance") or 0) / SUN


PAGE = 200    # TronGrid's page size


def _pages(path: str, limit: int, oldest: bool = False) -> List[Dict]:
    """Up to `limit` items, following TronGrid's fingerprint cursor page by page;
    the latest ones, or with `oldest` the first ones.

    One page (200 items) used to be all we read, so a busy wallet's history
    ended a few days back and older transfers were simply invisible."""
    items: List[Dict] = []
    params = {"limit": min(limit, PAGE)}
    if oldest:
        params["order_by"] = "block_timestamp,asc"
    while len(items) < limit:
        d = _get(path, dict(params))
        page = d.get("data", []) or []
        items += page
        cursor = (d.get("meta") or {}).get("fingerprint")
        if len(page) < params["limit"] or not cursor:
            break
        params["fingerprint"] = cursor
    return items[:limit]


def trx_row(tx: Dict) -> Optional[Dict]:
    """One normalised native row from a `/transactions` item, or None for an item
    that moved no TRX: another contract type (a USDT call, a vote, a freeze), a zero
    or unreadable amount. Addresses are converted from hex to base58."""
    try:
        c = (tx.get("raw_data", {}).get("contract") or [])[0]
        if c.get("type") != "TransferContract":
            return None
        v = c["parameter"]["value"]
        frm = hex_to_base58(v.get("owner_address", ""))
        to = hex_to_base58(v.get("to_address", ""))
        amt = (v.get("amount") or 0) / SUN
    except (KeyError, IndexError, TypeError, AttributeError):
        return None
    if amt <= 0:
        return None
    row = {"from": frm, "to": to, "value": amt,
           "timestamp": int((tx.get("block_timestamp") or 0) / 1000),
           "hash": tx.get("txID", ""), "symbol": "TRX"}
    memo = memo_text(tx)
    if memo:
        from chainrecon import thorchain          # a swap in or out of THORChain (add-thorchain-tron-solana)
        row["memo"] = memo
        kind = thorchain.memo_kind(memo)
        if kind:
            row["thorchain"] = kind
    return row


def memo_text(tx: Dict) -> str:
    """The transaction's note (`raw_data.data`, hex) as text cut to 200 characters; ''
    when there is none or it is not text. THORChain writes its memos there."""
    try:
        raw = bytes.fromhex(str((tx.get("raw_data") or {}).get("data") or ""))
    except (ValueError, AttributeError):
        return ""
    text = " ".join(raw.decode("utf-8", errors="replace").split())
    if not text or "\ufffd" in text:
        return ""
    return text[:200]


def item_mark(tx: Dict) -> Optional[Tuple[str, str]]:
    """(tx hash, deposit|payout|other) for any `/transactions` item whose note is a
    THORChain memo — also a USDT call, which makes no TRX row; else None."""
    memo = memo_text(tx)
    if not memo or not tx.get("txID"):
        return None
    from chainrecon import thorchain
    kind = thorchain.memo_kind(memo)
    return (str(tx["txID"]).lower(), kind) if kind else None


def tx_memo(tx_hash: str) -> Optional[str]:
    """The note of one transaction, read with TronGrid's gettransactionbyid ('' when it
    has none); None when TronGrid does not know the hash. Only the hash is sent."""
    d = _get("/wallet/gettransactionbyid", {"value": (tx_hash or "").lower()})
    if not isinstance(d, dict) or not d.get("raw_data"):
        return None
    return memo_text(d)


def native_page(address: str, *, fingerprint: Optional[str] = None,
                size: int = PAGE, min_timestamp: Optional[int] = None) -> Tuple[List[Dict], Optional[str]]:
    """One request of an address's transactions (every type), newest first: the raw
    items and the cursor of the next request (None when TronGrid gives none).
    Without `fingerprint` the parameters are the first request ChainRecon always
    made, so cached reads stay valid. `min_timestamp` (ms) asks only for items
    from then on — the increment of a stale stored record."""
    params = {"limit": max(1, min(int(size), PAGE))}
    if min_timestamp is not None:
        params["min_timestamp"] = int(min_timestamp)
    if fingerprint:
        params["fingerprint"] = fingerprint
    d = _get(f"/v1/accounts/{address}/transactions", params)
    return d.get("data", []) or [], (d.get("meta") or {}).get("fingerprint") or None


def _native(address: str, limit: int, oldest: bool = False) -> List[Dict]:
    # the endpoint lists every transaction type; TRX transfers are a subset of it
    rows = []
    for tx in _pages(f"/v1/accounts/{address}/transactions", limit, oldest):
        row = trx_row(tx)
        if row:
            rows.append(row)
    return rows


def trc20_row(t: Dict) -> Optional[Dict]:
    """One normalised TRC-20 row, or None for an Approval event (its "value" is an
    allowance, often 2**256-1, not money that moved) or an amount that cannot be read.
    Addresses stay base58 as TronGrid gives them; the contract is lower-cased."""
    if t.get("type", "Transfer") != "Transfer":
        return None
    info = t.get("token_info") or {}
    try:
        dec = int(info.get("decimals") or 6)
        val = int(t.get("value") or 0) / (10 ** dec)
    except (ValueError, TypeError):
        return None
    return {"from": t.get("from", ""), "to": t.get("to", ""), "value": val,
            "timestamp": int((t.get("block_timestamp") or 0) / 1000),
            "hash": t.get("transaction_id", ""),
            "symbol": info.get("symbol", "TRC20"), "name": info.get("name", ""),
            "contract": (info.get("address") or "").lower()}


def token_page(address: str, *, contract: Optional[str] = None,
               fingerprint: Optional[str] = None, size: int = PAGE,
               min_timestamp: Optional[int] = None) -> Tuple[List[Dict], Optional[str]]:
    """One request of an address's TRC-20 history, newest first: the raw items and
    the cursor of the next request (None when TronGrid gives none).

    `contract` (base58, case kept — TronGrid does not match a lower-cased one) asks
    for that token only. Without `contract` and `fingerprint` the parameters are the
    first request ChainRecon always made, so cached all-token reads stay valid.
    `min_timestamp` (ms) asks only for items from then on, as in `native_page`."""
    params = {"limit": max(1, min(int(size), PAGE))}
    if contract:
        params["contract_address"] = contract
    if min_timestamp is not None:
        params["min_timestamp"] = int(min_timestamp)
    if fingerprint:
        params["fingerprint"] = fingerprint
    d = _get(f"/v1/accounts/{address}/transactions/trc20", params)
    return d.get("data", []) or [], (d.get("meta") or {}).get("fingerprint")


def token_transfers(address: str, limit: int = 200) -> List[Dict]:
    """TRC20 transfers (USDT and friends) — already base58 in the API. The latest
    `limit` items of every token, Approval events dropped."""
    rows = []
    for t in _pages(f"/v1/accounts/{address}/transactions/trc20", limit):
        row = trc20_row(t)
        if row is not None:
            rows.append(row)
    return rows


def transfers(address: str, limit: int = 200, oldest: bool = False) -> List[Dict]:
    """Native TRX transfers (use token_transfers for USDT-TRC20); the latest
    `limit`, or with `oldest` the first."""
    return _native(address, limit, oldest)
