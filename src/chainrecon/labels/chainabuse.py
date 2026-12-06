"""Chainabuse victim reports — asked only on request, kept on this machine.

Chainabuse (TRM Labs) collects reports from people who say an address or a
domain scammed them: category, losses, date, whether the reporter is a trusted
contributor. Its free key allows 10 calls a month and its terms allow personal,
non-commercial use only (add-chainabuse-reports proposal), so:

  * only `lookup()` touches the network, called by `chainrecon chainabuse` and
    the web UI's POST /api/chainabuse; every other reader uses `stored()`;
  * calls are counted per UTC calendar month in the same SQLite file, and no
    request is sent once the month's budget is used; a failed call is never
    retried (a retry would spend the budget twice);
  * answers stay in ~/.chainrecon/chainabuse.sqlite until --refresh or --forget;
    the key goes only to api.chainabuse.com, in the Basic authorization header,
    and is never written to the file.
"""
import calendar
import datetime as dt
import json
import re
import sqlite3
import time
from collections import Counter
from typing import Dict, List, Optional

import requests

from chainrecon import config
from chainrecon.fetchers import http

API = "https://api.chainabuse.com/v0/reports"
HOST = "api.chainabuse.com"
REPORT_URL = "https://www.chainabuse.com/report/{}"
DATASET = "chainabuse"
PER_PAGE = 50                   # the API's largest page
DEFAULT_MONTHLY = 10            # a standard (free) key's calls a month
http.MIN_INTERVAL[HOST] = 1.0   # at most one request a second (network-access spec)
_EVM = re.compile(r"^0x[0-9a-fA-F]{40}$")
_keys_cache: Optional[set] = None     # stored queries, so label lookups skip SQLite for the rest
SEEN: set = set()                     # addresses looked up since the last clear (trace text output)
_SUPPRESS = [0]                       # >0 while graph exports are written (decision 6)


class ChainabuseError(RuntimeError):
    """A lookup that could not be answered: no key, budget used, a refused or failed call."""


def key() -> Optional[str]:
    return config.env("CHAINABUSE_KEY") or None


def monthly_limit() -> int:
    try:
        return max(0, int(config.env("CHAINRECON_CHAINABUSE_MONTHLY", str(DEFAULT_MONTHLY))))
    except ValueError:
        return DEFAULT_MONTHLY


def db_path():
    return config.DATA_DIR / "chainabuse.sqlite"


def _db() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE IF NOT EXISTS answers (query TEXT PRIMARY KEY, kind TEXT, "
                 "asked_at INTEGER, count INTEGER, json TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS calls (at INTEGER, status INTEGER)")
    return conn


def query_key(address: Optional[str] = None, domain: Optional[str] = None) -> str:
    """The stored answer's key: an EVM address lower-cased (it is the same on every EVM
    chain), other addresses exactly as given, a domain as `domain:<host>`."""
    if domain:
        return "domain:" + domain.strip().lower().rstrip(".")
    a = (address or "").strip()
    return a.lower() if _EVM.match(a) else a


# ---------------------------------------------------------------- budget

def _month_bounds(now: Optional[float] = None):
    t = dt.datetime.fromtimestamp(now if now is not None else time.time(), dt.timezone.utc)
    start = dt.datetime(t.year, t.month, 1, tzinfo=dt.timezone.utc)
    days = calendar.monthrange(t.year, t.month)[1]
    return int(start.timestamp()), (start + dt.timedelta(days=days)).date()


def used(now: Optional[float] = None) -> int:
    """Calls counted this UTC month. A quota answer from Chainabuse (HTTP 429) sets the
    count to the limit: the server's own count wins over ours."""
    start, _ = _month_bounds(now)
    try:
        with _db() as conn:
            n, capped = conn.execute("SELECT COUNT(*), SUM(status = 429) FROM calls WHERE at >= ?",
                                     (start,)).fetchone()
    except sqlite3.Error:
        return 0
    return max(n, monthly_limit()) if capped else n


def left(now: Optional[float] = None) -> int:
    return max(0, monthly_limit() - used(now))


def reset_date(now: Optional[float] = None) -> str:
    return _month_bounds(now)[1].isoformat()


def budget(now: Optional[float] = None) -> Optional[dict]:
    """{left, limit, resets} for the UI, or None without a key."""
    if not key():
        return None
    return {"left": left(now), "limit": monthly_limit(), "resets": reset_date(now)}


def _count_call(status: int) -> None:
    with _db() as conn:
        conn.execute("INSERT INTO calls (at, status) VALUES (?, ?)", (int(time.time()), status))


# ---------------------------------------------------------------- stored answers

def stored_keys() -> set:
    """Every stored query key (cached; reset when an answer is stored or forgotten)."""
    global _keys_cache
    if _keys_cache is None:
        try:
            with _db() as conn:
                _keys_cache = {r[0] for r in conn.execute("SELECT query FROM answers")}
        except sqlite3.Error:
            _keys_cache = set()
    return _keys_cache


def has(address: str) -> bool:
    return bool(address) and query_key(address) in stored_keys()


def seen_with_answers() -> List[str]:
    """Addresses looked up since SEEN was cleared that have a stored answer, in order."""
    keys = stored_keys()
    return [a for a in dict.fromkeys(query_key(x) for x in SEEN) if a in keys]


class suppressed:
    """While active, stored reports give no label: graph exports carry nothing from
    Chainabuse (design decision 6)."""

    def __enter__(self):
        _SUPPRESS[0] += 1

    def __exit__(self, *exc):
        _SUPPRESS[0] -= 1


def stored(address: Optional[str] = None, domain: Optional[str] = None) -> Optional[dict]:
    """The stored answer for an address or domain, or None. Never uses the network."""
    q = query_key(address, domain)
    if not q:
        return None
    try:
        with _db() as conn:
            row = conn.execute("SELECT query, kind, asked_at, count, json FROM answers WHERE query = ?",
                               (q,)).fetchone()
    except sqlite3.Error:
        return None
    if not row:
        return None
    try:
        reports = json.loads(row[4])
    except ValueError:
        reports = []
    return {"query": row[0], "kind": row[1], "asked_at": row[2], "count": row[3],
            "reports": reports if isinstance(reports, list) else []}


def forget(address: Optional[str] = None, domain: Optional[str] = None) -> bool:
    global _keys_cache
    _keys_cache = None
    with _db() as conn:
        return conn.execute("DELETE FROM answers WHERE query = ?",
                            (query_key(address, domain),)).rowcount > 0


def _store(q: str, kind: str, count: int, reports: List[dict]) -> dict:
    global _keys_cache
    _keys_cache = None
    now = int(time.time())
    with _db() as conn:
        conn.execute("INSERT OR REPLACE INTO answers (query, kind, asked_at, count, json) VALUES (?,?,?,?,?)",
                     (q, kind, now, count, json.dumps(reports, ensure_ascii=False)))
    return {"query": q, "kind": kind, "asked_at": now, "count": count, "reports": reports}


# ---------------------------------------------------------------- the one network call

def _reason(r) -> str:
    try:
        body = r.json()
    except ValueError:
        body = None
    if isinstance(body, dict):
        msg = body.get("reason") or body.get("message") or body.get("error")
        if msg:
            return config.redact(str(msg))[:300]
    return f"HTTP {r.status_code}"


def _call(params: dict) -> dict:
    """One counted request. Checks the budget first; never retries."""
    k = key()
    if not k:
        raise ChainabuseError("CHAINABUSE_KEY is not set: Chainabuse is asked only with your own key "
                              "(free at chainabuse.com → API; 10 calls a month). No request was sent.")
    if left() <= 0:
        raise ChainabuseError(f"Chainabuse budget for this month is used ({used()} of {monthly_limit()}); "
                              f"it resets on {reset_date()}. No request was sent.")
    http._throttle(HOST)
    try:
        r = requests.get(API, params=params, auth=(k, ""), timeout=30,
                         headers={"Accept": "application/json"})
    except requests.RequestException as e:
        # nothing reached Chainabuse's counter that we can know of; not counted
        raise ChainabuseError("Chainabuse could not be reached: " + config.redact(str(e))[:300]) from None
    if r.status_code == 429 or (r.status_code in (400, 403) and re.search(r"quota|limit", _reason(r), re.I)):
        _count_call(429)
        raise ChainabuseError(f"Chainabuse refused the call: {_reason(r)}. "
                              f"Treated as this month's budget used; it resets on {reset_date()}.")
    _count_call(r.status_code)
    if r.status_code >= 400:
        raise ChainabuseError(f"Chainabuse refused the call ({r.status_code}): {_reason(r)}. "
                              f"The call was counted; nothing was stored.")
    try:
        data = r.json()
    except ValueError:
        raise ChainabuseError("Chainabuse answered with something other than JSON; nothing was stored.") from None
    if not isinstance(data, dict) or not isinstance(data.get("reports"), list):
        raise ChainabuseError("Chainabuse's answer has no report list; nothing was stored.")
    return data


def lookup(address: Optional[str] = None, domain: Optional[str] = None,
           refresh: bool = False, all_pages: bool = False) -> dict:
    """The answer for an address or domain: the stored one unless `refresh`, else one call
    (more with `all_pages`, each counted). Adds `from_store` and `left`."""
    q = query_key(address, domain)
    if not q or q == "domain:":
        raise ChainabuseError("Give an address or a domain.")
    kind = "domain" if domain else "address"
    have = None if refresh else stored(address, domain)
    if have and not (all_pages and len(have["reports"]) < (have["count"] or 0)):
        return dict(have, from_store=True, left=left() if key() else None)
    base = {"domain": domain.strip()} if domain else {"address": address.strip()}
    page = 1
    if have and all_pages:
        reports, count = list(have["reports"]), have["count"]
        page = len(reports) // PER_PAGE + 1
    else:
        data = _call(dict(base, perPage=PER_PAGE, page=1))
        reports, count = list(data["reports"]), int(data.get("count") or len(data["reports"]))
        page = 2
    answer = _store(q, kind, count, reports)
    while all_pages and len(reports) < count:
        try:
            data = _call(dict(base, perPage=PER_PAGE, page=page))
        except ChainabuseError as e:
            # keep what was read; the caller sees "N of M", why it stopped and the budget left
            answer = dict(answer, stopped=str(e))
            break
        if not data["reports"]:
            break
        reports.extend(data["reports"])
        page += 1
        answer = _store(q, kind, count, reports)
    return dict(answer, from_store=False, left=left())


# ---------------------------------------------------------------- reading an answer

def category_name(cat) -> str:
    """PHISHING → phishing, RUG_PULL → rug pull."""
    text = str(cat or "").strip().replace("_", " ").replace("-", " ").lower()
    return text or "uncategorised"


def _day(value) -> str:
    return str(value or "")[:10]


def summary(answer: Optional[dict]) -> Optional[dict]:
    """Count, categories, trusted/checked counts, losses per asset, dates and report links
    of a stored answer. Descriptions are left out: they are the reporters' own words, for
    the user's reading in `chainrecon chainabuse` only."""
    if not answer:
        return None
    reports = [r for r in answer.get("reports") or [] if isinstance(r, dict)]
    cats = Counter(category_name(r.get("scamCategory")) for r in reports)
    losses: Dict[str, float] = {}
    for r in reports:
        for loss in r.get("losses") or []:
            if not isinstance(loss, dict):
                continue
            try:
                amount = float(loss.get("amount"))
            except (TypeError, ValueError):
                continue
            asset = str(loss.get("asset") or "").strip().upper() or "?"
            losses[asset] = losses.get(asset, 0.0) + amount
    days = sorted(d for d in (_day(r.get("createdAt")) for r in reports) if d)
    return {
        "query": answer.get("query"), "kind": answer.get("kind"), "asked_at": answer.get("asked_at"),
        "count": int(answer.get("count") or 0), "shown": len(reports),
        "categories": cats.most_common(),
        "trusted": sum(1 for r in reports if r.get("trusted")),
        "checked": sum(1 for r in reports if r.get("checked")),
        "losses": sorted(losses.items(), key=lambda kv: -kv[1]),
        "first": days[0] if days else "", "last": days[-1] if days else "",
        "links": [REPORT_URL.format(r["id"]) for r in reports if r.get("id")],
        "chains": sorted({str(a.get("chain")) for r in reports for a in (r.get("addresses") or [])
                          if isinstance(a, dict) and a.get("chain")}),
    }


def fact_line(s: Optional[dict]) -> str:
    """'Reported to Chainabuse: 3 reports — phishing ×2, rug pull; 1 by a trusted contributor'."""
    if not s:
        return ""
    if not s["count"]:
        return f"Chainabuse: no reports (asked {_asked(s)})"
    n = s["count"]
    cats = ", ".join(c if k == 1 else f"{c} ×{k}" for c, k in s["categories"])
    text = f"Reported to Chainabuse: {n} report{'s' if n != 1 else ''}"
    if cats:
        text += f" — {cats}"
    if s["shown"] < n:
        text += f" (first {s['shown']} of {n} read)"
    text += f"; {s['trusted']} by a trusted contributor" if s["trusted"] else "; none by a trusted contributor"
    return text


def _asked(s: dict) -> str:
    at = s.get("asked_at")
    return time.strftime("%Y-%m-%d", time.gmtime(at)) if at else "?"


def fact(address: str) -> Optional[dict]:
    """The stored answer's summary plus its fact line, for text output, profile and case
    files. None when nothing is stored. No network."""
    if not has(address):
        return None
    s = summary(stored(address))
    if s is None:
        return None
    return dict(s, line=fact_line(s), asked=_asked(s))


def label(address: str) -> Optional[dict]:
    """A `community` scam label when a stored report comes from a trusted contributor
    (design decision 5), unless the user hid the dataset for this address. The caller
    asks only when no stronger source labels the address."""
    if _SUPPRESS[0] or not has(address):
        return None
    s = summary(stored(address))
    if not s or not s["trusted"]:
        return None
    from chainrecon.labels import bulk
    if bulk.hidden_entry(address, DATASET):
        return None
    top = s["categories"][0][0] if s["categories"] else "scam"
    return {"name": f"Reported to Chainabuse (trusted): {top}", "type": "scam",
            "source_kind": "community", "dataset": DATASET, "strength": 1, "kind": "attribution",
            "source": f"Chainabuse reports (chainabuse.com), {s['trusted']} by a trusted contributor, "
                      f"asked {_asked(s)}; personal, non-commercial use",
            "entity": None}
