"""Known phishing domains (add-phishing-domains, phase-4 item 4.21).

Victims report a phishing case as a website ("I connected my wallet on
claim-x.app"), not as an address. MetaMask keeps the list of sites its wallet
blocks in github.com/MetaMask/eth-phishing-detect (src/config.json, DBAD
licence: free to use, credit the source). `update-labels` downloads it into the
labels database; everything here then answers offline — no domain is ever sent
anywhere.

The rules are MetaMask's own (@metamask/phishing-controller PhishingDetector,
read 2026-11-27): allowlist (the host or a parent) first, then blocklist (the
host or a parent), then a look-alike check of the host without its TLD against
a few fuzzy targets. Path entries ("sites.google.com/view/…") are matched by
ChainRecon (design.md decision 4a).

A verdict is a fact about a website with its source. It never labels an address
and never changes a risk score.
"""
import datetime as dt
import json
import re
import sqlite3
from typing import Dict, List, Optional

import requests

from chainrecon import config, untrusted
from chainrecon.labels import bulk

SOURCE = "metamask-eth-phishing-detect"
TITLE = "MetaMask eth-phishing-detect"
URL = "https://raw.githubusercontent.com/MetaMask/eth-phishing-detect/main/src/config.json"
REPO = "github.com/MetaMask/eth-phishing-detect"
LICENCE = "DBAD-1.2"

MAX_BYTES = 50 * 1024 * 1024        # decision 6: a larger body is refused
MIN_BLOCKED = 10_000                # decision 6: fewer means a truncated or replaced file
MAX_INPUTS = 1_000                  # `domain check` inputs per run
MAX_CASE_DOMAINS = 200              # domains listed from a case's notes
MAX_TEXT_DOMAINS = 20               # domains taken from one piece of text
STALE_DAYS = 30

LISTS = ("block", "path", "allow", "fuzzy")

_DOMAINS_SQL = ("CREATE TABLE IF NOT EXISTS phishing_domains (source TEXT NOT NULL, "
                "list TEXT NOT NULL, domain TEXT NOT NULL, "
                "PRIMARY KEY (source, list, domain)) WITHOUT ROWID")
_SOURCES_SQL = ("CREATE TABLE IF NOT EXISTS phishing_sources (source TEXT PRIMARY KEY, "
                "title TEXT, url TEXT, licence TEXT, count INTEGER, skipped INTEGER, "
                "imported_at TEXT, version TEXT)")
SOURCE_COLS = ("source", "title", "url", "licence", "count", "skipped", "imported_at", "version")

_LABEL = re.compile(r"[a-z0-9_-]{1,63}")
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*://")


class NotADomain(ValueError):
    pass


# ---------------------------------------------------------------- normalising

def _idna(host: str) -> str:
    """Each non-ASCII label as punycode; ASCII labels as they are."""
    out = []
    for label in host.split("."):
        if label.isascii():
            out.append(label)
        else:
            try:
                out.append(label.encode("idna").decode("ascii"))
            except UnicodeError as e:
                raise NotADomain(f"not a domain ({e})") from None
    return ".".join(out)


def _valid_host(host: str) -> bool:
    return bool(host) and all(_LABEL.fullmatch(p) for p in host.split("."))


def split(text: str) -> tuple:
    """(host, path) of a domain or URL as typed: lower case, no scheme, userinfo,
    port, query, fragment or trailing dot. Raises NotADomain."""
    t = untrusted.plain(text or "").strip().lower()
    t = _SCHEME.sub("", t)
    t = re.split(r"[?#]", t, maxsplit=1)[0]
    host, _, path = t.partition("/")
    host = host.rsplit("@", 1)[-1]
    if host.startswith("["):
        raise NotADomain("not a domain (IPv6 addresses are not on the list)")
    host = host.split(":", 1)[0].rstrip(".")
    path = path.strip("/")
    if not host or host.startswith(".") or ".." in host:
        raise NotADomain("not a domain")
    return host, path


def normalise(text: str) -> dict:
    """The forms a domain or URL is checked in (design.md decision 3).

    `host` is the host as typed (non-ASCII labels as punycode), `plain` the host
    after replacing look-alike letters with the Latin ones they imitate ('' when
    that changes nothing), `path` the URL path. Raises NotADomain.
    """
    from chainrecon import spam
    host, path = split(text)
    typed = _idna(host)
    if not _valid_host(typed):
        raise NotADomain("not a domain")
    latin = spam.plain(host)
    plain = ""
    if latin != host:
        try:
            plain = _idna(latin)
        except NotADomain:
            plain = ""
        if plain == typed or not _valid_host(plain):
            plain = ""
    return {"host": typed, "plain": plain, "path": path}


def _entry(raw) -> Optional[tuple]:
    """A list entry as (list, value), or None when it is not a host or host/path."""
    if not isinstance(raw, str):
        return None
    t = raw.strip().lower().rstrip(".")
    host, _, path = t.partition("/")
    try:
        host = _idna(host)
    except NotADomain:
        return None
    if not _valid_host(host):
        return None
    path = path.strip("/")
    return ("path", f"{host}/{path}") if path else ("block", host)


# ---------------------------------------------------------------- the list

def parse(cfg) -> dict:
    """Check a downloaded config.json (decision 6) and return its lists.

    Returns {"block", "path", "allow", "fuzzy": set, "tolerance", "version",
    "skipped"}. Raises ValueError with the reason a config is refused.
    """
    if not isinstance(cfg, dict):
        raise ValueError("not a JSON object")
    if cfg.get("version") != 2:
        raise ValueError(f"format changed upstream (version {cfg.get('version')!r}, expected 2)")
    tol = cfg.get("tolerance")
    if not isinstance(tol, int) or isinstance(tol, bool) or not 0 <= tol <= 3:
        raise ValueError(f"tolerance {tol!r} is not an integer 0-3")
    for key in ("blacklist", "whitelist", "fuzzylist"):
        if not isinstance(cfg.get(key), list):
            raise ValueError(f"'{key}' is not a list")
    if len(cfg["blacklist"]) < MIN_BLOCKED:
        raise ValueError(f"too short: {len(cfg['blacklist'])} blocked domains "
                         f"(fewer than {MIN_BLOCKED:,}: truncated or replaced)")
    out = {k: set() for k in LISTS}
    skipped = 0
    for key, want in (("blacklist", None), ("whitelist", "allow"), ("fuzzylist", "fuzzy")):
        for raw in cfg[key]:
            e = _entry(raw)
            if e is None or (want and e[0] == "path"):
                skipped += 1
                continue
            out[want or e[0]].add(e[1])
    out.update(tolerance=tol, version=str(cfg["version"]), skipped=skipped)
    return out


def store(parsed: dict, imported_at: str, version: str = "") -> int:
    """Replace the stored list in one transaction; returns the blocked count."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(bulk.DB_PATH)
    count = len(parsed["block"]) + len(parsed["path"])
    try:
        with c:
            c.execute(_DOMAINS_SQL)
            c.execute(_SOURCES_SQL)
            c.execute("DELETE FROM phishing_domains WHERE source = ?", (SOURCE,))
            for lst in LISTS:
                c.executemany("INSERT OR IGNORE INTO phishing_domains VALUES (?, ?, ?)",
                              [(SOURCE, lst, d) for d in sorted(parsed[lst])])
            c.execute(f"INSERT OR REPLACE INTO phishing_sources VALUES "
                      f"({','.join('?' * len(SOURCE_COLS))})",
                      (SOURCE, TITLE, URL, LICENCE, count, parsed.get("skipped", 0), imported_at,
                       version or f"{parsed['version']}; tolerance {parsed['tolerance']}"))
    finally:
        c.close()
    _reset()
    return count


def stored() -> Optional[dict]:
    """The stored list's metadata, or None when it was never downloaded."""
    if not bulk.DB_PATH.exists():
        return None
    c = sqlite3.connect(bulk.DB_PATH)
    try:
        if not bulk._has_table(c, "phishing_sources"):
            return None
        r = c.execute(f"SELECT {', '.join(SOURCE_COLS)} FROM phishing_sources WHERE source = ?",
                      (SOURCE,)).fetchone()
        return dict(zip(SOURCE_COLS, r)) if r else None
    finally:
        c.close()


def _kept() -> str:
    try:
        prev = stored()
    except sqlite3.Error:
        prev = None
    if prev and prev.get("count"):
        return (f"kept the previous copy ({prev['count']} blocked domains, "
                f"downloaded {prev.get('imported_at') or 'on an unknown date'})")
    return "no previous copy to keep"


def update(timeout: int = 30) -> tuple:
    """Download the list and store it. Returns (name, count, error, note) like
    labels.update(); a failure leaves the previous copy in place."""
    name = f"{TITLE} — phishing domains"
    today = dt.date.today().isoformat()
    try:
        resp = requests.get(URL, timeout=timeout, stream=True)
        resp.raise_for_status()
        body = bytearray()
        for chunk in resp.iter_content(1 << 16):
            body += chunk
            if len(body) > MAX_BYTES:
                resp.close()
                raise ValueError(f"larger than {MAX_BYTES // (1024 * 1024)} MB: refused")
        cfg = json.loads(bytes(body).decode("utf-8"))
    except Exception as e:      # noqa: BLE001 — any failed download keeps the old copy
        return name, 0, f"{e or type(e).__name__}; {_kept()}", ""
    try:
        parsed = parse(cfg)
    except ValueError as e:
        return name, 0, f"refused: {e}; {_kept()}", ""
    try:
        n = store(parsed, today)
    except sqlite3.Error as e:
        return name, 0, f"could not store the list: {e}; {_kept()}", ""
    note = f"licence: {LICENCE} ({REPO}); {len(parsed['path'])} of them are pages (host/path)"
    if parsed["skipped"]:
        note += f"; skipped {parsed['skipped']} entries that are not domains"
    return name, n, None, note


# ---------------------------------------------------------------- lookup

_cache: Optional[dict] = None


def _reset() -> None:
    global _cache
    _cache = None


def _load() -> Optional[dict]:
    """The stored lists as in-memory sets, loaded once per process."""
    global _cache
    if _cache is None:
        meta = None
        try:
            meta = stored()
        except sqlite3.Error:
            meta = None
        if not meta:
            _cache = {}             # no list: remembered until the next store()
            return None
        lists = {k: set() for k in LISTS}
        c = sqlite3.connect(bulk.DB_PATH)
        try:
            for lst, d in c.execute("SELECT list, domain FROM phishing_domains WHERE source = ?",
                                    (SOURCE,)):
                if lst in lists:
                    lists[lst].add(d)
        finally:
            c.close()
        tol = 1
        m = re.search(r"tolerance (\d+)", meta.get("version") or "")
        if m:
            tol = int(m.group(1))
        _cache = {"meta": meta, "tolerance": tol,
                  "fuzzy": [(t, _fuzzy_form(t)) for t in sorted(lists.pop("fuzzy"))], **lists}
    return _cache or None


def available() -> bool:
    return _load() is not None


def _parents(host: str) -> List[str]:
    """The host and each parent domain: a.b.c → a.b.c, b.c, c."""
    parts = host.split(".")
    return [".".join(parts[i:]) for i in range(len(parts))]


def _fuzzy_form(host: str) -> str:
    """MetaMask's fuzzy form: the host without its last label, without a leading www."""
    parts = host.split(".")
    form = ".".join(parts[:-1]) if len(parts) > 1 else ""
    return form[4:] if form.startswith("www.") else form


def levenshtein(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _match(lists: dict, host: str, path: str) -> tuple:
    """(verdict, matched entry) of one host form, by MetaMask's order (decision 4)."""
    chain = _parents(host)
    for h in chain:
        if h in lists["allow"]:
            return "allowlisted", h
    for h in chain:
        if h in lists["block"]:
            return "blocked", h
    if path and lists["path"]:
        segs = path.split("/")
        for k in range(len(segs), 0, -1):
            p = f"{host}/{'/'.join(segs[:k])}"
            if p in lists["path"]:
                return "blocked-page", p
    form = _fuzzy_form(host)
    if form and lists["tolerance"] > 0:
        for target, tform in lists["fuzzy"]:
            if abs(len(form) - len(tform)) <= lists["tolerance"] \
                    and levenshtein(form, tform) <= lists["tolerance"]:
                return "lookalike", target
    return "unlisted", ""


def _age(meta: dict, today: Optional[dt.date] = None) -> Optional[int]:
    try:
        d = dt.date.fromisoformat(str(meta.get("imported_at") or "")[:10])
    except ValueError:
        return None
    return ((today or dt.date.today()) - d).days


def _text(verdict: str, matched: str, host: str, meta: dict, letters: bool) -> str:
    when = meta.get("imported_at") or "on an unknown date"
    src = f"{TITLE}, downloaded {when}"
    via = " after replacing look-alike letters" if letters else ""
    if verdict == "blocked":
        sub = "" if matched == host and not letters else f"; matched {matched}"
        return f"known phishing domain ({src}{sub}{via})"
    if verdict == "blocked-page":
        return f"known phishing page ({src}; matched {matched}{via})"
    if verdict == "lookalike":
        if letters:
            return (f"looks like {matched}: written with look-alike letters "
                    "(possible impersonation; not on the list)")
        return f"looks like {matched} (possible impersonation; not on the list)"
    if verdict == "allowlisted":
        return f"not flagged: allowlisted by {TITLE}"
    if verdict == "unlisted":
        return "not on the list (a site missing from the list may still be phishing)"
    return verdict


NO_LIST = "phishing domain list not downloaded: run chainrecon update-labels"
_RANK = {"blocked": 0, "blocked-page": 1, "lookalike": 2, "unlisted": 3, "allowlisted": 4,
         "no-list": 5, "not-a-domain": 6}


def check(text: str, today: Optional[dt.date] = None) -> dict:
    """The verdict on one domain or URL, offline (design.md decisions 4-5).

    Returns {input, host, plain, path, verdict, matched, letters, text, source,
    url, licence, downloaded, age_days}. `verdict` is one of blocked,
    blocked-page, lookalike, allowlisted, unlisted, no-list, not-a-domain.
    """
    out = {"input": text, "host": "", "plain": "", "path": "", "verdict": "", "matched": "",
           "letters": False, "text": "", "source": TITLE, "url": URL, "licence": LICENCE,
           "downloaded": "", "age_days": None}
    try:
        n = normalise(text)
    except NotADomain as e:
        out.update(verdict="not-a-domain", text=str(e))
        return out
    out.update(n)
    lists = _load()
    if lists is None:
        out.update(verdict="no-list", text=NO_LIST)
        return out
    meta = lists["meta"]
    verdict, matched = _match(lists, n["host"], n["path"])
    letters = False
    if n["plain"] and verdict in ("unlisted", "allowlisted"):
        # the same name in Latin letters: an allowlisted or fuzzy-target site
        # spelt with look-alike letters is an impersonation, not that site
        v2, m2 = _match(lists, n["plain"], n["path"])
        if v2 == "allowlisted":
            verdict, matched, letters = "lookalike", m2, True
        elif v2 != "unlisted":
            verdict, matched, letters = v2, m2, True
    out.update(verdict=verdict, matched=matched, letters=letters,
               downloaded=meta.get("imported_at") or "", age_days=_age(meta, today))
    t = _text(verdict, matched, n["host"], meta, letters)
    if out["age_days"] is not None and out["age_days"] > STALE_DAYS:
        t += f"; list is {out['age_days']} days old"
    out["text"] = t
    return out


def rank(verdict: str) -> int:
    return _RANK.get(verdict, 9)


# ---------------------------------------------------------------- free text

_HOSTLIKE = re.compile(
    r"(?<![a-z0-9_.@-])"
    r"(?:[a-z][a-z0-9+.-]*://)?"
    r"((?:[a-z0-9_](?:[a-z0-9_-]{0,61}[a-z0-9_])?\.)+[a-z][a-z0-9-]{1,23}"
    r"|\d{1,3}(?:\.\d{1,3}){3})"
    r"((?:/[^\s<>\"'()\[\]{}?#]*)?)", re.I)


# endings that look like a TLD in free text but are file names or ENS names, not websites
_NOT_SITES = {"pdf", "png", "jpg", "jpeg", "gif", "svg", "webp", "json", "csv", "txt", "html", "htm",
              "docx", "xlsx", "pptx", "eth"}


def find_domains(text: str, limit: int = MAX_TEXT_DOMAINS) -> List[str]:
    """Host-like strings in free text, with the URL path when there is one
    (design.md decision 7), after replacing look-alike letters; at most `limit`."""
    from chainrecon import spam
    t = spam.plain(untrusted.plain(text or ""))
    found: Dict[str, None] = {}
    for m in _HOSTLIKE.finditer(t):
        host = m.group(1).lower().rstrip(".")
        if host.rsplit(".", 1)[-1] in _NOT_SITES:
            continue
        if re.fullmatch(r"\d+(\.\d+){3}", host) and any(int(x) > 255 for x in host.split(".")):
            continue
        path = m.group(2).rstrip(".,;:!?").strip("/").lower()
        key = f"{host}/{path}" if path else host
        found.setdefault(key, None)
        if len(found) >= limit:
            break
    return list(found)


def flagged_in(text: str, lookalikes: bool = False) -> Optional[dict]:
    """The first blocked domain or page in a piece of text (then, with
    `lookalikes`, the first look-alike), or None; None without a list."""
    if not text or not available():
        return None
    seen = [check(d) for d in find_domains(text)]
    for want in ("blocked", "blocked-page") + (("lookalike",) if lookalikes else ()):
        for r in seen:
            if r["verdict"] == want:
                return r
    return None


def short(r: dict) -> str:
    """A verdict in a few words for a line that names the domain already."""
    if r["verdict"] == "blocked":
        return f"known phishing domain ({TITLE})"
    if r["verdict"] == "blocked-page":
        return f"known phishing page ({TITLE})"
    if r["verdict"] == "lookalike":
        return f"looks like {r['matched']} (possible impersonation; not on the list)"
    return r["text"]


def case_domains(case: dict, limit: int = MAX_CASE_DOMAINS) -> dict:
    """The domains named in a case's notes and address notes, each with its
    verdict and where it was found (design.md decision 8). Offline.

    Returns {source, url, licence, downloaded, list (bool), domains: [{domain,
    verdict, matched, text, found_in: [{note: at} | {address: a}]}], more}:
    blocked and look-alike first, at most `limit`, `more` counting the rest.
    """
    found: Dict[str, List[dict]] = {}
    texts = [({"note": n.get("at")}, n.get("text") or "") for n in case.get("notes") or []
             if isinstance(n, dict)]
    texts += [({"address": a.get("address")}, a.get("note") or "") for a in case.get("addresses") or []]
    for where, text in texts:
        for d in find_domains(text):
            found.setdefault(d, [])
            if where not in found[d]:
                found[d].append(where)
    rows = []
    for i, (d, where) in enumerate(found.items()):
        r = check(d)
        rows.append({"domain": d, "verdict": r["verdict"], "matched": r["matched"], "text": r["text"],
                     "found_in": where, "_i": i})
    rows.sort(key=lambda r: (rank(r["verdict"]), r["_i"]))
    for r in rows:
        r.pop("_i")
    meta = (_load() or {}).get("meta") or {}
    return {"source": TITLE, "url": URL, "licence": LICENCE, "list": bool(meta),
            "downloaded": meta.get("imported_at") or "", "domains": rows[:limit],
            "more": max(0, len(rows) - limit)}


def where_text(w: dict, when=str) -> str:
    """'note 2026-11-27 10:00' or 'address 0x…' for one place a domain was found."""
    return f"note {when(w['note'])}" if "note" in w else f"address {w.get('address')}"
