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
# xrplcluster.com meters "units": 2,000 per 10 s, 10,000 per 60 s, 500,000 per hour
# (RateLimit-Policy header), and account_tx costs about 7 units per transaction
# (measured 2026-11-29: 10 rows 47 units, 200 rows 1,364). On it a page is 200
# transactions and pages start PUBLIC_TX_GAP seconds apart, which keeps a read
# under the per-minute quota; an own server (CHAINRECON_XRPL_URL) takes 1,000 a page.
PUBLIC_TX_PAGE = 200
PUBLIC_TX_GAP = 9.0
_last_tx_page = [0.0]
LINES_PAGE = 400      # account_lines page size
INTERVAL = 0.5        # seconds between requests to one host
LAST_PAGES = 0        # pages the last account_tx read took


class XrplError(RuntimeError):
    pass


class XrplNotFound(XrplError):
    """The account is not on the validated ledger: never funded, or deleted."""


def url() -> str:
    return config.env("CHAINRECON_XRPL_URL") or DEFAULT_URL


def _pace(u: str) -> None:
    host = urlparse(u).netloc
    http.MIN_INTERVAL.setdefault(host, INTERVAL)


# xrplcluster.com meters requests in "units" (10,000 per 60 s, seen 2026-11-29) and
# answers `tooBusy` with "retry in ~66977ms" once they are spent: wait that long
# (said on stderr) and ask again, at most QUOTA_RETRIES times and QUOTA_WAIT_MAX each.
QUOTA_RETRIES = 2
QUOTA_WAIT_MAX = 90.0
_RETRY_IN = __import__("re").compile(r"retry in ~?(\d+)\s*ms")
sleep = __import__("time").sleep          # patched by the self-test


def rpc(method: str, params: dict, cache: bool = True, ttl: int = 3600) -> dict:
    """One JSON-RPC call; the `result` object, or XrplError. `actNotFound` is
    XrplNotFound, so a caller can tell "no such account" from "0 XRP". A spent
    server quota is waited out (QUOTA_RETRIES, QUOTA_WAIT_MAX)."""
    for attempt in range(QUOTA_RETRIES + 1):
        try:
            return _rpc_once(method, params, cache, ttl)
        except _QuotaSpent as e:
            if attempt == QUOTA_RETRIES or e.wait > QUOTA_WAIT_MAX:
                raise XrplError(f"{e} (tip: wait a minute, or set CHAINRECON_XRPL_URL to another "
                                "XRP Ledger server)") from None
            import sys
            print(f"XRP Ledger server quota reached; waiting {e.wait:.0f} s before asking again",
                  file=sys.stderr)
            sleep(e.wait)
    raise XrplError("XRP Ledger request not answered")


class _QuotaSpent(XrplError):
    def __init__(self, text: str, wait: float):
        super().__init__(text)
        self.wait = wait


def _rpc_once(method: str, params: dict, cache: bool, ttl: int) -> dict:
    import json as _json
    u = url()
    _pace(u)
    p = dict(params, api_version=2)
    body = {"method": method, "params": [p]}
    key = f"xrpl-result:{method}:{_json.dumps(p, sort_keys=True, default=str)}"
    # only answers that are not errors are cached: a spent quota must not be replayed
    hit = None if (http.FRESH or not cache) else http.cache_get(key, ttl)
    if hit is not None:
        return hit
    if method == "account_tx" and u == DEFAULT_URL:
        import time as _time            # pages spaced to stay under the public quota
        wait = PUBLIC_TX_GAP - (_time.time() - _last_tx_page[0])
        if 0 < wait <= PUBLIC_TX_GAP:
            sleep(wait)
        _last_tx_page[0] = _time.time()
    try:
        data = http.request_json(u, body=body, cache_key=key, ttl=ttl, cache=False, timeout=40)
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
        m = _RETRY_IN.search(str(res.get("error_message") or ""))
        if err in ("tooBusy", "slowDown") and m:
            raise _QuotaSpent(f"XRP Ledger error {err}: server quota spent", int(m.group(1)) / 1000 + 1)
        raise XrplError(f"XRP Ledger error {err or 'unknown'}"
                        + (f": {str(res.get('error_message'))[:200]}" if res.get("error_message") else ""))
    if cache:
        http.cache_put(key, res)
    return res


def info_cache_key(account: str) -> str:
    """The cache key of an account_info answer (read offline by chains.shared_deposit)."""
    import json as _json
    p = {"account": account, "ledger_index": "validated", "api_version": 2}
    return f"xrpl-result:account_info:{_json.dumps(p, sort_keys=True, default=str)}"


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
    `forward`), at most `pages` pages of up to `limit` (a server may send fewer per
    page). Returns (transactions, more), `more` true when the history went on past
    the last page read; LAST_PAGES says how many pages that took."""
    global LAST_PAGES
    out: List[dict] = []
    marker = None
    LAST_PAGES = 0
    public = url() == DEFAULT_URL
    if public:
        limit = min(limit, PUBLIC_TX_PAGE)
    for _ in range(max(1, pages)):
        LAST_PAGES += 1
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


def activated_by(account: str) -> Optional[dict]:
    """{funder, value, timestamp, hash} of the transaction whose metadata creates the
    account's AccountRoot (add-xrp-chain decision 6), or None when the oldest
    transaction does not create it (history not reaching back, or not a payment)."""
    t = activation(account)
    if not t:
        return None
    meta = t.get("meta") or {}
    created = any(kind == "CreatedNode" and etype == "AccountRoot"
                  and (body.get("NewFields") or {}).get("Account") == account
                  for kind, etype, body in _nodes(meta))
    if not created:
        return None
    tx = t.get("tx_json") or t.get("tx") or {}
    got = deltas(meta, account).get("", 0.0)
    return {"funder": tx.get("Account", ""), "value": got, "timestamp": str(_ts(t)),
            "hash": t.get("hash", ""), "activated": True, "type": tx.get("TransactionType", "")}


def balance_moves(account: str, txs: List[dict]) -> Dict[str, float]:
    """XRP balance changes of `account` over `txs` from their metadata: `total` (what
    the history explains of the balance), `fees` paid by the account (failed
    transactions included). Rows are what moved between owners; the rest of `total`
    is escrows, offers, AMM and the like."""
    total = fees = 0.0
    for t in txs:
        if not t.get("validated"):
            continue
        meta = t.get("meta") or {}
        tx = t.get("tx_json") or t.get("tx") or {}
        total += deltas(meta, account).get("", 0.0)
        if tx.get("Account") == account:
            fees += int(tx.get("Fee") or 0) / DROPS
    return {"total": round(total, 6), "fees": round(fees, 6)}


# ---------------------------------------------------------------- rows
# design.md decisions 2–4: rows from validated tesSUCCESS transactions; what
# arrived is `delivered_amount`, never Amount/DeliverMax; what a sender lost is its
# own balance change in the metadata (minus the fee for XRP). Issued tokens are
# `<issuer>.<currency>`; DEX and AMM trades are `dex` rows, never a counterparty.

RIPPLE_EPOCH = 946684800
PARTIAL = 0x00020000                 # tfPartialPayment
DEX = "xrpl-dex"                     # the other side of a DEX/AMM trade row
TRANSFER_TYPES = {"Payment", "AccountDelete", "CheckCash", "EscrowFinish", "PaymentChannelClaim"}
DEX_NODES = {"Offer", "AMM"}
DEX_TYPES = {"OfferCreate", "AMMDeposit", "AMMWithdraw", "AMMCreate", "AMMBid", "AMMClawback"}


def currency_symbol(code: str) -> str:
    """A 3-character code as is; a 40-hex code decoded when it is printable ASCII
    (RLUSD is 524C5553440…), else the hex."""
    c = str(code or "")
    if len(c) == 40 and all(ch in "0123456789abcdefABCDEF" for ch in c):
        raw = bytes.fromhex(c)
        if raw[:1] == b"\x00" and raw[12:15].isascii() and raw[12:15].strip(b"\x00"):
            text = raw[12:15].decode("ascii", "replace")         # standard code in a 160-bit field
        else:
            text = raw.rstrip(b"\x00").decode("ascii", "replace")
        return text if text and all(32 < ord(ch) < 127 for ch in text) else c.upper()
    return c


def token_contract(issuer: str, currency: str) -> str:
    return f"{issuer}.{currency}"


def parse_amount(a) -> Optional[Tuple[str, float]]:
    """("", XRP) for drops, ("<issuer>.<currency>", value) for an issued token,
    None for anything else (MPTs, malformed)."""
    try:
        if isinstance(a, (str, int)):
            return "", int(a) / DROPS
        if isinstance(a, dict) and a.get("currency") and a.get("issuer"):
            if a["currency"] == "XRP":
                return None
            return token_contract(a["issuer"], a["currency"]), float(a["value"])
    except (TypeError, ValueError):
        return None
    return None


def _nodes(meta: dict):
    for n in meta.get("AffectedNodes") or []:
        for kind, body in n.items():
            yield kind, body.get("LedgerEntryType"), body


def deltas(meta: dict, me: str) -> Dict[str, float]:
    """Balance changes of `me` in one transaction: "" XRP (fee included), else
    `<issuer>.<currency>` for a trust line (positive: `me` holds more)."""
    out: Dict[str, float] = {}
    for kind, etype, body in _nodes(meta):
        new = body.get("FinalFields") or body.get("NewFields") or {}
        old = body.get("PreviousFields") or {}
        if etype == "AccountRoot" and new.get("Account") == me:
            if kind == "CreatedNode":
                before, after = 0, int(new.get("Balance", 0))
            elif "Balance" not in old:
                continue                       # touched, balance unchanged
            else:
                before = int(old["Balance"])
                after = 0 if kind == "DeletedNode" else int(new.get("Balance", 0))
            if after != before:
                out[""] = out.get("", 0.0) + (after - before) / DROPS
        elif etype == "RippleState":
            low = (new.get("LowLimit") or {}).get("issuer")
            high = (new.get("HighLimit") or {}).get("issuer")
            if me not in (low, high):
                continue
            nb = new.get("Balance") or {}
            ob = old.get("Balance") if "Balance" in old else (None if kind != "CreatedNode" else {"value": "0"})
            if kind == "DeletedNode" and "Balance" not in old:
                continue
            if ob is None:
                continue
            try:
                after = 0.0 if kind == "DeletedNode" else float(nb.get("value", 0))
                before = float(ob.get("value", 0))
            except (TypeError, ValueError):
                continue
            sign = 1 if me == low else -1          # Balance is from the low account's side
            # the issuer is the side that owes: `me` when its holding is negative
            issuer = me if min(sign * after, sign * before) < 0 else (high if me == low else low)
            d = sign * (after - before)
            if d:
                k = token_contract(issuer, nb.get("currency") or ob.get("currency") or "")
                out[k] = out.get(k, 0.0) + d
    return {k: round(v, 15) for k, v in out.items() if abs(v) > 1e-15}


def _ts(t: dict) -> int:
    iso = t.get("close_time_iso")
    if iso:
        from datetime import datetime
        try:
            return int(datetime.strptime(iso, "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=__import__("datetime").timezone.utc).timestamp())
        except ValueError:
            pass
    d = (t.get("tx_json") or {}).get("date")
    return int(d) + RIPPLE_EPOCH if isinstance(d, int) else 0


def _memo(tx: dict) -> str:
    """The first memo's data as text, when it is printable (THORChain memos, notes)."""
    for m in tx.get("Memos") or []:
        data = (m.get("Memo") or {}).get("MemoData")
        if not data:
            continue
        try:
            text = bytes.fromhex(data).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            continue
        text = "".join(ch for ch in text if ch.isprintable())[:200]
        if text:
            return text
    return ""


def _parties(tx: dict, meta: dict) -> Tuple[str, str]:
    """(sender, receiver) of a value-moving transaction."""
    typ = tx.get("TransactionType")
    if typ in ("Payment", "AccountDelete"):
        return tx.get("Account", ""), tx.get("Destination", "")
    want = {"CheckCash": "Check", "EscrowFinish": "Escrow", "PaymentChannelClaim": "PayChannel"}[typ]
    for _kind, etype, body in _nodes(meta):
        if etype == want:
            f = body.get("FinalFields") or {}
            if f.get("Account"):
                return f["Account"], f.get("Destination", "")
    if typ == "EscrowFinish":
        return tx.get("Owner", ""), ""
    return "", tx.get("Account", "")


def _symbol(contract: str) -> str:
    return currency_symbol(contract.split(".", 1)[1]) if contract else "XRP"


def _row(frm: str, to: str, contract: str, value: float, t: dict, tx: dict, **extra) -> Dict:
    r = {"from": frm, "to": to, "value": value, "timestamp": _ts(t), "hash": t.get("hash", ""),
         "symbol": _symbol(contract)}
    if contract:
        r["contract"] = contract
    if tx.get("DestinationTag") is not None:
        r["dest_tag"] = int(tx["DestinationTag"])
    if tx.get("SourceTag") is not None:
        r["source_tag"] = int(tx["SourceTag"])
    memo = _memo(tx)
    if memo:
        r["memo"] = memo
        from chainrecon import thorchain          # a swap in or out of THORChain (spec thorchain-swaps)
        kind = thorchain.memo_kind(memo)
        if kind:
            r["thorchain"] = kind
    r.update({k: v for k, v in extra.items() if v not in (None, "", False)})
    from chainrecon import axelar                 # Axelar's memos, kept while they are at hand
    if axelar.XRPL_ACCOUNT in (frm, to):
        axelar.note_xrpl(t)
    return r


def rows_for(me: str, t: dict) -> List[Dict]:
    """Rows of one `account_tx` entry, seen from account `me`."""
    tx, meta = t.get("tx_json") or t.get("tx") or {}, t.get("meta") or {}
    if not t.get("validated") or meta.get("TransactionResult") != "tesSUCCESS":
        return []                     # a failed transaction moved nothing but its fee
    typ = tx.get("TransactionType")
    d = deltas(meta, me)
    fee = int(tx.get("Fee") or 0) / DROPS if tx.get("Account") == me else 0.0
    if "" in d and fee:
        d[""] = round(d[""] + fee, 15)       # what moved, not what was burned
        if abs(d[""]) < 1e-15:
            del d[""]
    out: List[Dict] = []
    if typ in TRANSFER_TYPES:
        frm, to = _parties(tx, meta)
        if frm == to == me or not (frm and to):
            if frm == to == me:              # a payment to oneself converts through the DEX
                return _dex_rows(me, d, t, tx)
            return []
        delivered = parse_amount(meta.get("delivered_amount")) if "delivered_amount" in meta \
            else parse_amount(meta.get("DeliveredAmount"))
        partial = typ == "Payment" and bool(int(tx.get("Flags") or 0) & PARTIAL)
        if to == me:
            if delivered:
                out.append(_row(frm, me, delivered[0], delivered[1], t, tx, partial=partial))
            else:
                out += [_row(frm, me, k, v, t, tx) for k, v in d.items() if v > 0]
        elif frm == me:
            paid = {k: -v for k, v in d.items() if v < 0}
            got = f"{delivered[1]:g} {_symbol(delivered[0])}" if delivered else ""
            for k, v in paid.items():
                cross = bool(delivered) and delivered[0] != k
                out.append(_row(me, to, k, v, t, tx, partial=partial,
                                delivered=got if cross else ""))
            if not paid and delivered:
                out.append(_row(me, to, delivered[0], delivered[1], t, tx, partial=partial))
        else:
            # `me` was a step on someone's payment path (rippling): balances moved
            # through it, nothing was sent or received in its own name
            return _dex_rows(me, d, t, tx) if _touches_dex(meta) else []
        return out
    if typ in DEX_TYPES or _touches_dex(meta):
        return _dex_rows(me, d, t, tx)
    return []


def _touches_dex(meta: dict) -> bool:
    return any(etype in DEX_NODES for _k, etype, _b in _nodes(meta))


def _dex_rows(me: str, d: Dict[str, float], t: dict, tx: dict) -> List[Dict]:
    """A DEX or AMM trade: one `dex` row per asset that moved, never a counterparty."""
    return [_row(me, DEX, k, -v, t, tx, kind="dex") if v < 0 else _row(DEX, me, k, v, t, tx, kind="dex")
            for k, v in d.items()]


def transfers(me: str, txs: List[dict]) -> List[Dict]:
    """All rows of a list of `account_tx` entries, seen from `me`, newest first."""
    rows: List[Dict] = []
    for t in txs:
        rows += rows_for(me, t)
    rows.sort(key=lambda r: r.get("timestamp", 0), reverse=True)
    return rows
