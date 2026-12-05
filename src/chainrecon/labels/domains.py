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

ScamSniffer's crypto-phishing list (github.com/scamsniffer/scam-database,
blacklist/domains.json, GPL-3.0, published with a 7-day delay) is the second
source (add-scamsniffer-domains): blocked hosts only. MetaMask's allowlist
answers for MetaMask's blocklist; a host it allowlists that ScamSniffer lists is
"disputed", shown with both lists. Blocklists are looked up in the database by
primary key; the small lists are held in memory.

A verdict is a fact about a website with its source. It never labels an address
and never changes a risk score.
"""
import datetime as dt
import json
import re
import sqlite3
import threading
from typing import Dict, List, Optional

import requests

from chainrecon import config, untrusted
from chainrecon.labels import bulk

SOURCE = "metamask-eth-phishing-detect"
TITLE = "MetaMask eth-phishing-detect"
URL = "https://raw.githubusercontent.com/MetaMask/eth-phishing-detect/main/src/config.json"
REPO = "github.com/MetaMask/eth-phishing-detect"
LICENCE = "DBAD-1.2"

SS_SOURCE = "scamsniffer-scam-database"
SS_TITLE = "ScamSniffer"
SS_URL = "https://raw.githubusercontent.com/scamsniffer/scam-database/main/blacklist/domains.json"
SS_REPO = "github.com/scamsniffer/scam-database"
SS_LICENCE = "GPL-3.0"
SS_MIN_ENTRIES = 100_000            # add-scamsniffer-domains decision 1 (363,424 on 2026-11-27)
SS_MIN_VALID = 0.9                  # fewer valid hosts means the format changed

# Domain lists in the order they are named (add-scamsniffer-domains decision 1)
SOURCES: Dict[str, dict] = {
    SOURCE: {"title": TITLE, "url": URL, "repo": REPO, "licence": LICENCE, "delay": ""},
    SS_SOURCE: {"title": SS_TITLE, "url": SS_URL, "repo": SS_REPO, "licence": SS_LICENCE,
                "delay": "public list lags by 7 days"},
}
ORDER = (SOURCE, SS_SOURCE)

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


# ---------------------------------------------------------------- the lists

def parse(cfg) -> dict:
    """Check a downloaded MetaMask config.json (decision 6) and return its lists.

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


def parse_hosts(data) -> dict:
    """Check a downloaded ScamSniffer domains.json (add-scamsniffer-domains decision 1):
    a JSON array of host names. Returns {"block", "path", "allow", "fuzzy": set,
    "skipped"}; raises ValueError with the reason it is refused."""
    if not isinstance(data, list):
        raise ValueError("not a JSON array")
    if len(data) < SS_MIN_ENTRIES:
        raise ValueError(f"too short: {len(data)} domains "
                         f"(fewer than {SS_MIN_ENTRIES:,}: truncated or replaced)")
    out = {k: set() for k in LISTS}
    skipped = 0
    for raw in data:
        e = _entry(raw)
        if e is None:
            skipped += 1
            continue
        out[e[0]].add(e[1])
    if skipped > len(data) * (1 - SS_MIN_VALID):
        raise ValueError(f"{skipped:,} of {len(data):,} entries are not domains: format changed upstream")
    out["skipped"] = skipped
    return out


def store(parsed: dict, imported_at: str, version: str = "", source: str = SOURCE) -> int:
    """Replace one source's stored list in one transaction; returns its blocked count.
    Other sources' rows are not touched."""
    meta = SOURCES[source]
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(bulk.DB_PATH)
    count = len(parsed["block"]) + len(parsed["path"])
    if not version and "tolerance" in parsed:
        version = f"{parsed['version']}; tolerance {parsed['tolerance']}"
    try:
        with c:
            c.execute(_DOMAINS_SQL)
            c.execute(_SOURCES_SQL)
            c.execute("DELETE FROM phishing_domains WHERE source = ?", (source,))
            for lst in LISTS:
                c.executemany("INSERT OR IGNORE INTO phishing_domains VALUES (?, ?, ?)",
                              [(source, lst, d) for d in sorted(parsed.get(lst) or ())])
            c.execute(f"INSERT OR REPLACE INTO phishing_sources VALUES "
                      f"({','.join('?' * len(SOURCE_COLS))})",
                      (source, meta["title"], meta["url"], meta["licence"], count,
                       parsed.get("skipped", 0), imported_at, version))
    finally:
        c.close()
    _reset()
    return count


def stored(source: str = SOURCE) -> Optional[dict]:
    """One source's stored metadata, or None when it was never downloaded."""
    return stored_all().get(source)


def stored_all() -> Dict[str, dict]:
    """{source id: metadata} of every stored list, in ORDER."""
    if not bulk.DB_PATH.exists():
        return {}
    c = sqlite3.connect(bulk.DB_PATH)
    try:
        if not bulk._has_table(c, "phishing_sources"):
            return {}
        rows = {r[0]: dict(zip(SOURCE_COLS, r)) for r in
                c.execute(f"SELECT {', '.join(SOURCE_COLS)} FROM phishing_sources")}
    finally:
        c.close()
    return {s: rows[s] for s in ORDER if s in rows}


def _kept(source: str) -> str:
    try:
        prev = stored(source)
    except sqlite3.Error:
        prev = None
    if prev and prev.get("count"):
        return (f"kept the previous copy ({prev['count']} blocked domains, "
                f"downloaded {prev.get('imported_at') or 'on an unknown date'})")
    return "no previous copy to keep"


def _fetch(url: str, timeout: int):
    """The JSON body at `url`, streamed under the size cap."""
    resp = requests.get(url, timeout=timeout, stream=True)
    resp.raise_for_status()
    body = bytearray()
    for chunk in resp.iter_content(1 << 16):
        body += chunk
        if len(body) > MAX_BYTES:
            resp.close()
            raise ValueError(f"larger than {MAX_BYTES // (1024 * 1024)} MB: refused")
    return json.loads(bytes(body).decode("utf-8"))


def update(timeout: int = 30, source: str = SOURCE) -> tuple:
    """Download one source's list and store it. Returns (name, count, error, note)
    like labels.update(); a failure leaves that source's previous copy in place."""
    meta = SOURCES[source]
    name = f"{meta['title']} — phishing domains"
    today = dt.date.today().isoformat()
    try:
        data = _fetch(meta["url"], timeout)
    except Exception as e:      # noqa: BLE001 — any failed download keeps the old copy
        return name, 0, f"{e or type(e).__name__}; {_kept(source)}", ""
    try:
        parsed = parse(data) if source == SOURCE else parse_hosts(data)
    except ValueError as e:
        return name, 0, f"refused: {e}; {_kept(source)}", ""
    try:
        n = store(parsed, today, source=source)
    except sqlite3.Error as e:
        return name, 0, f"could not store the list: {e}; {_kept(source)}", ""
    note = f"licence: {meta['licence']} ({meta['repo']})"
    if parsed["path"]:
        note += f"; {len(parsed['path'])} of them are pages (host/path)"
    elif source == SOURCE:
        note += "; 0 of them are pages (host/path)"
    if meta.get("delay"):
        note += f"; {meta['delay']}"
    if parsed["skipped"]:
        note += f"; skipped {parsed['skipped']} entries that are not domains"
    return name, n, None, note


def update_all(timeout: int = 30) -> List[tuple]:
    """Every source in ORDER, each on its own (decision 1)."""
    return [update(timeout, source=s) for s in ORDER]


# ---------------------------------------------------------------- lookup

_cache: Optional[dict] = None
# fix-sqlite-threads: blocklist lookups go through a connection of the calling
# thread (web requests run in threads of their own), tied to the _cache it was
# opened for; the in-memory lists stay shared and are only read.
_local = threading.local()


def _drop_conn() -> None:
    held = getattr(_local, "conn", None)
    if held is not None:
        try:
            held.close()
        except sqlite3.Error:
            pass
    _local.conn = _local.lists = None


def _conn(lists: dict) -> sqlite3.Connection:
    """This thread's connection for the blocklist lookups of `lists`."""
    if getattr(_local, "conn", None) is None or _local.lists is not lists:
        _drop_conn()
        _local.conn, _local.lists = sqlite3.connect(bulk.DB_PATH), lists
    return _local.conn


def _reset() -> None:
    global _cache
    _drop_conn()        # other threads reopen on their next lookup (a new _cache)
    _cache = None


def _load() -> Optional[dict]:
    """The stored sources' metadata and their small lists (allow, fuzzy, path) in
    memory, loaded once per process; blocklists stay in the database and are
    looked up by primary key (add-scamsniffer-domains decision 3)."""
    global _cache
    if _cache is None:
        try:
            metas = stored_all()
        except sqlite3.Error:
            metas = {}
        if not metas:
            _cache = {}             # no list: remembered until the next store()
            return None
        small = {k: set() for k in ("allow", "fuzzy")}
        paths: Dict[str, set] = {s: set() for s in metas}
        conn = sqlite3.connect(bulk.DB_PATH)
        rows = conn.execute("SELECT source, list, domain FROM phishing_domains "
                            "WHERE list IN ('allow', 'fuzzy', 'path')").fetchall()
        conn.close()
        for src, lst, d in rows:
            if src not in metas:
                continue
            if lst == "path":
                paths[src].add(d)
            elif src == SOURCE:
                small[lst].add(d)
        tol = 1
        m = re.search(r"tolerance (\d+)", (metas.get(SOURCE) or {}).get("version") or "")
        if m:
            tol = int(m.group(1))
        _cache = {"metas": metas, "meta": metas.get(SOURCE) or next(iter(metas.values())),
                  "tolerance": tol, "allow": small["allow"], "paths": paths,
                  "fuzzy": [(t, _fuzzy_form(t)) for t in sorted(small["fuzzy"])]}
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


def _blocked_in(lists: dict, source: str, chain: List[str]) -> str:
    """The most specific of `chain` on `source`'s blocklist, or ''."""
    q = ",".join("?" * len(chain))
    found = {d for (d,) in _conn(lists).execute(
        f"SELECT domain FROM phishing_domains WHERE source = ? AND list = 'block' AND domain IN ({q})",
        (source, *chain))}
    return next((h for h in chain if h in found), "")


def _page_in(paths: set, host: str, path: str) -> str:
    segs = path.split("/")
    for k in range(len(segs), 0, -1):
        p = f"{host}/{'/'.join(segs[:k])}"
        if p in paths:
            return p
    return ""


def _match(lists: dict, host: str, path: str) -> tuple:
    """(verdict, matched entry, listed_by, allowlisted entry) of one host form
    across every stored source (add-scamsniffer-domains decision 4)."""
    chain = _parents(host)
    allow = next((h for h in chain if h in lists["allow"]), "")
    listed = []
    for src in lists["metas"]:
        hit = _blocked_in(lists, src, chain)
        if hit:
            listed.append({"source": src, "matched": hit, "page": False})
    if not listed and path:
        for src, paths in lists["paths"].items():
            hit = _page_in(paths, host, path) if paths else ""
            if hit:
                listed.append({"source": src, "matched": hit, "page": True})
    if allow:
        # MetaMask's allowlist answers for MetaMask's own blocklist; another list
        # that blocks the host is shown, not overruled
        others = [x for x in listed if x["source"] != SOURCE]
        if others:
            return "disputed", others[0]["matched"], others, allow
        return "allowlisted", allow, [], allow
    if listed:
        page = all(x["page"] for x in listed)
        return ("blocked-page" if page else "blocked"), listed[0]["matched"], listed, ""
    form = _fuzzy_form(host)
    if form and lists["tolerance"] > 0:
        for target, tform in lists["fuzzy"]:
            if abs(len(form) - len(tform)) <= lists["tolerance"] \
                    and levenshtein(form, tform) <= lists["tolerance"]:
                return "lookalike", target, [], ""
    return "unlisted", "", [], ""


def _age(meta: dict, today: Optional[dt.date] = None) -> Optional[int]:
    try:
        d = dt.date.fromisoformat(str(meta.get("imported_at") or "")[:10])
    except ValueError:
        return None
    return ((today or dt.date.today()) - d).days


def _title(source: str) -> str:
    return SOURCES[source]["title"]


def _by(listed: List[dict], metas: dict, host: str) -> str:
    """'MetaMask eth-phishing-detect, downloaded 2026-11-27; ScamSniffer, downloaded …, matched x.app'."""
    out = []
    for x in listed:
        when = (metas.get(x["source"]) or {}).get("imported_at") or "on an unknown date"
        part = f"{_title(x['source'])}, downloaded {when}"
        if x["page"] or x["matched"] != host:
            part += f", matched {x['matched']}"
        out.append(part)
    return "; ".join(out)


def _unlisted_text(metas: dict) -> str:
    missing = [s for s in ORDER if s not in metas]
    delay = SOURCES[SS_SOURCE]["delay"]
    if not missing:
        return f"not on the lists (a site missing from them may still be phishing; ScamSniffer's {delay})"
    have = [s for s in ORDER if s in metas]
    t = f"not on the {' or '.join(_title(s) for s in have)} list (a site missing from it may still be phishing"
    if SS_SOURCE in metas:
        t += f"; ScamSniffer's {delay}"
    return t + "; " + "; ".join(f"{_title(s)} list not downloaded: run chainrecon update-labels"
                                for s in missing) + ")"


def _text(verdict: str, matched: str, host: str, lists: dict, letters: bool, listed: List[dict]) -> str:
    metas = lists["metas"]
    via = "; after replacing look-alike letters" if letters else ""
    if verdict == "blocked":
        return f"known phishing domain ({_by(listed, metas, host)}{via})"
    if verdict == "blocked-page":
        return f"known phishing page ({_by(listed, metas, host)}{via})"
    if verdict == "disputed":
        return (f"listed as phishing by {_by(listed, metas, host)}; allowlisted by {TITLE} "
                f"— check the site yourself{via}")
    if verdict == "lookalike":
        if letters:
            return (f"looks like {matched}: written with look-alike letters "
                    "(possible impersonation; not on the list)")
        return f"looks like {matched} (possible impersonation; not on the list)"
    if verdict == "allowlisted":
        return f"not flagged: allowlisted by {TITLE}"
    if verdict == "unlisted":
        return _unlisted_text(metas)
    return verdict


NO_LIST = "phishing domain lists not downloaded: run chainrecon update-labels"
_RANK = {"blocked": 0, "blocked-page": 1, "lookalike": 2, "disputed": 3, "unlisted": 4,
         "allowlisted": 5, "no-list": 6, "not-a-domain": 7}


def check(text: str, today: Optional[dt.date] = None) -> dict:
    """The verdict on one domain or URL, offline (decisions 4-5).

    Returns {input, host, plain, path, verdict, matched, listed_by, allowlisted,
    letters, text, source, url, licence, downloaded, age_days}. `verdict` is one
    of blocked, blocked-page, lookalike, disputed, allowlisted, unlisted,
    no-list, not-a-domain. `listed_by` holds {source, title, matched,
    downloaded} per list that blocks it; source/url/licence/downloaded describe
    the first of them (MetaMask's list for allowlisted and look-alike answers).
    """
    out = {"input": text, "host": "", "plain": "", "path": "", "verdict": "", "matched": "",
           "listed_by": [], "allowlisted": "", "letters": False, "text": "", "source": "",
           "url": "", "licence": "", "downloaded": "", "age_days": None}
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
    verdict, matched, listed, allow = _match(lists, n["host"], n["path"])
    letters = False
    if n["plain"] and verdict in ("unlisted", "allowlisted"):
        # the same name in Latin letters: an allowlisted or fuzzy-target site
        # spelt with look-alike letters is an impersonation, not that site
        v2, m2, l2, a2 = _match(lists, n["plain"], n["path"])
        if v2 in ("allowlisted", "disputed"):
            verdict, matched, listed, allow, letters = "lookalike", a2, [], "", True
        elif v2 != "unlisted":
            verdict, matched, listed, allow, letters = v2, m2, l2, a2, True
    metas = lists["metas"]
    first = listed[0]["source"] if listed else (SOURCE if SOURCE in metas and verdict in (
        "allowlisted", "lookalike") else "")
    meta = metas.get(first) or {}
    out.update(verdict=verdict, matched=matched, letters=letters, allowlisted=allow,
               listed_by=[{"source": x["source"], "title": _title(x["source"]), "matched": x["matched"],
                           "downloaded": (metas.get(x["source"]) or {}).get("imported_at") or ""}
                          for x in listed])
    if first:
        out.update(source=_title(first), url=SOURCES[first]["url"], licence=SOURCES[first]["licence"],
                   downloaded=meta.get("imported_at") or "", age_days=_age(meta, today))
    t = _text(verdict, matched, n["host"], lists, letters, listed)
    for s, m in metas.items():
        age = _age(m, today)
        if age is not None and age > STALE_DAYS:
            t += f"; {_title(s)} list is {age} days old"
    out["text"] = t
    return out


def sources_info() -> List[dict]:
    """{source, title, url, licence, downloaded, count} per stored list, for JSON."""
    try:
        metas = stored_all()
    except sqlite3.Error:
        metas = {}
    return [{"source": s, "title": _title(s), "url": SOURCES[s]["url"], "licence": SOURCES[s]["licence"],
             "downloaded": m.get("imported_at") or "", "count": m.get("count")} for s, m in metas.items()]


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


def lists_named(r: dict) -> str:
    """'MetaMask eth-phishing-detect, ScamSniffer': the lists behind a verdict."""
    return ", ".join(x["title"] for x in r.get("listed_by") or []) or TITLE


def short(r: dict) -> str:
    """A verdict in a few words for a line that names the domain already."""
    if r["verdict"] == "blocked":
        return f"known phishing domain ({lists_named(r)})"
    if r["verdict"] == "blocked-page":
        return f"known phishing page ({lists_named(r)})"
    if r["verdict"] == "lookalike":
        return f"looks like {r['matched']} (possible impersonation; not on the list)"
    if r["verdict"] == "disputed":
        return f"listed as phishing by {lists_named(r)}; allowlisted by {TITLE}"
    return r["text"]


def case_domains(case: dict, limit: int = MAX_CASE_DOMAINS) -> dict:
    """The domains named in a case's notes and address notes, each with its
    verdict and where it was found (design.md decision 8). Offline.

    Returns {sources: [{source, title, url, licence, downloaded, count}],
    downloaded, list (bool), domains: [{domain, verdict, matched, listed_by,
    text, found_in: [{note: at} | {address: a}]}], more}: blocked, look-alike
    and disputed first, at most `limit`, `more` counting the rest.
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
        rows.append({"domain": d, "verdict": r["verdict"], "matched": r["matched"],
                     "listed_by": r["listed_by"], "text": r["text"],
                     "found_in": where, "_i": i})
    rows.sort(key=lambda r: (rank(r["verdict"]), r["_i"]))
    for r in rows:
        r.pop("_i")
    meta = (_load() or {}).get("meta") or {}
    return {"sources": sources_info(), "list": bool(meta),
            "downloaded": meta.get("imported_at") or "", "domains": rows[:limit],
            "more": max(0, len(rows) - limit)}


def where_text(w: dict, when=str) -> str:
    """'note 2026-11-27 10:00' or 'address 0x…' for one place a domain was found."""
    return f"note {when(w['note'])}" if "note" in w else f"address {w.get('address')}"
