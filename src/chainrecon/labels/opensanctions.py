"""Crypto wallets from OpenSanctions' per-source exports (add-opensanctions).

OpenSanctions republishes official lists as FollowTheMoney (FtM) entities, one
JSON object per line: a wallet is a `CryptoWallet` whose `holder` is the listed
Person or Organization, and `Sanction` entities attach authority, programme and
source URL to that holder. Six sources carry wallets ChainRecon can use (checked
2026-11-20); each is imported as its own dataset `os-<source>` by
`chainrecon update-labels --opensanctions`, never otherwise.

Only plain GETs for public files go to data.opensanctions.org: the catalog, each
source's `index.json` and, when the source's version changed, its
`entities.ftm.json` (design decisions 1, 2, 9). Nothing about the user or an
investigated address is sent. The data is CC BY-NC 4.0: non-commercial use; the
licence is printed on import and kept with every row.

A file is streamed to a temporary file under ~/.chainrecon (at most 200 MB) and
read twice: wallets first, then their holders and the holders' sanctions, so
memory holds only those (decision 3). A line that is not JSON fails the source
and keeps its previous copy: a partial sanctions list must never replace a whole
one. Of a holder only the name, aliases, countries, website, topics and
sanctions are kept; birth dates, identity numbers and postal addresses are
dropped while reading (decision 7).
"""
import datetime as dt
import json
import sqlite3
from pathlib import Path
from typing import Callable, Dict, Iterator, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from chainrecon import addresses, config
from chainrecon.labels import bulk

HOST = "data.opensanctions.org"
BASE = f"https://{HOST}"
CATALOG_URL = f"{BASE}/datasets/latest/index.json"
LICENCE = "CC BY-NC 4.0"
LICENCE_NOTE = ("OpenSanctions data is licensed CC BY-NC 4.0: free for non-commercial use; "
                "commercial use needs a licence from OpenSanctions (opensanctions.org/licensing)")
MAX_BYTES = 200 * 1024 * 1024
WALLET_FILE = "entities.ftm.json"

# source dataset → how ChainRecon types its wallets (design decision 5). `list` is
# the short name shown in "Sanctioned: …" lines.
SOURCES: Dict[str, dict] = {
    "us_ofac_sdn": {"list": "OFAC SDN", "type": "sanctioned", "category": "sanctioned"},
    "gb_fcdo_sanctions": {"list": "UK FCDO", "type": "sanctioned", "category": "sanctioned"},
    "fr_tresor_gels_avoir": {"list": "France DG Trésor", "type": "sanctioned",
                             "category": "sanctioned"},
    "jp_mof_sanctions": {"list": "Japan MoF", "type": "sanctioned", "category": "sanctioned"},
    "il_mod_crypto": {"list": "Israel NBCTF", "type": "sanctioned", "category": "sanctioned"},
    # an FBI attribution of a theft, not a sanction: a service hack is `scam`
    "us_fbi_lazarus_crypto": {"list": "FBI Lazarus", "type": "scam", "category": "hack"},
}
# crypto sources deliberately not imported from OpenSanctions
NOT_IMPORTED = {"ransomwhere": "already imported from Zenodo"}
PREFIX = "os-"

# FtM `currency` → chains to try, in order; the address format decides (decision 4)
CURRENCY_CHAINS: Dict[str, Tuple[str, ...]] = {
    "XBT": ("btc",), "BTC": ("btc",), "BITCOIN": ("btc",),
    "ETH": ("eth",), "ETHEREUM": ("eth",),
    "TRX": ("tron",), "TRON": ("tron",),
    "LTC": ("ltc",), "LITECOIN": ("ltc",),
    "DOGE": ("doge",), "DOGECOIN": ("doge",),
    "BCH": ("bch",), "BITCOIN CASH": ("bch",), "BITCOINCASH": ("bch",),
    "SOL": ("sol",), "SOLANA": ("sol",),
    "TON": ("ton",),
    "XRP": ("xrp",), "RIPPLE": ("xrp",),
    "BSC": ("bsc",), "BNB": ("bsc",),
    "POLYGON": ("polygon",), "MATIC": ("polygon",),
    "ARBITRUM": ("arbitrum",), "OPTIMISM": ("optimism",), "BASE": ("base",),
    "LINEA": ("linea",), "MANTLE": ("mantle",), "MNT": ("mantle",), "SONIC": ("sonic",),
    "UNICHAIN": ("unichain",), "CELO": ("celo",),
    "BERA": ("berachain",), "BERACHAIN": ("berachain",), "SEI": ("sei",), "HYPE": ("hyperevm",),
    "MON": ("monad",), "MONAD": ("monad",), "XPL": ("plasma",), "PLASMA": ("plasma",),
    "XDAI": ("gnosis",), "GNOSIS": ("gnosis",),
    "AVAX": ("avalanche",), "AVAXC": ("avalanche",), "AVALANCHE": ("avalanche",),
    "USDT": ("tron", "eth"), "USDC": ("eth", "tron"),
}
# every chain tried when the currency is missing or names no traced chain
ANY_CHAIN = ("eth", "tron", "btc", "ltc", "doge", "sol", "ton", "xrp", "bch")   # bch last: legacy 1… stays btc

# holder properties kept (decision 7); everything else is dropped while reading
HOLDER_SCHEMAS = {"Person", "Organization", "Company", "LegalEntity", "PublicBody"}
_NAME_PROPS = ("name",)
_ALIAS_PROPS = ("alias", "weakAlias", "previousName")
_COUNTRY_PROPS = ("country", "jurisdiction", "nationality")


def dataset_name(source: str) -> str:
    return PREFIX + source


def _ours(url: str) -> bool:
    """A URL on data.opensanctions.org over https: the only kind followed."""
    try:
        u = urlparse(url)
    except ValueError:
        return False
    return u.scheme == "https" and u.hostname == HOST


def _http_url(v: str) -> str:
    """A source URL kept only when it is http(s); anything else is dropped."""
    v = (v or "").strip()
    return v if urlparse(v).scheme in ("http", "https") else ""


def _get_json(url: str, timeout: int) -> dict:
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    final = getattr(resp, "url", url) or url
    if not _ours(final):
        raise ValueError(f"redirected away from {HOST}")
    data = resp.json()
    if not isinstance(data, dict):
        raise ValueError("the index is not a JSON object")
    return data


def _download(url: str, dest: Path, timeout: int, limit: int = MAX_BYTES) -> int:
    """Stream a file to `dest`, refusing more than `limit` bytes; returns its size."""
    with requests.get(url, stream=True, timeout=timeout) as resp:
        resp.raise_for_status()
        final = getattr(resp, "url", url) or url
        if not _ours(final):
            raise ValueError(f"redirected away from {HOST}")
        declared = int(resp.headers.get("Content-Length") or 0)
        if declared > limit:
            raise ValueError(f"the file is {declared // 1_000_000} MB, over the "
                             f"{limit // 1_000_000} MB cap")
        size = 0
        with open(dest, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                size += len(chunk)
                if size > limit:
                    raise ValueError(f"the file is over the {limit // 1_000_000} MB cap")
                f.write(chunk)
    return size


def _lines(path: Path) -> Iterator[dict]:
    """FtM entities, one per line; a line that is not a JSON object fails the read."""
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except ValueError:
                raise ValueError(f"could not read the file: line {n} is not JSON "
                                 "(truncated or damaged)")
            if not isinstance(e, dict):
                raise ValueError(f"could not read the file: line {n} is not an entity")
            yield e


def _props(e: dict) -> dict:
    p = e.get("properties")
    return p if isinstance(p, dict) else {}


def _strs(p: dict, *keys: str) -> List[str]:
    out: List[str] = []
    for k in keys:
        v = p.get(k)
        for x in (v if isinstance(v, list) else [v] if v else []):
            if isinstance(x, (str, int, float)) and str(x).strip():
                out.append(str(x).strip())
    return list(dict.fromkeys(out))


def chain_for(address: str, currencies: List[str]) -> Tuple[Optional[str], str]:
    """(chain, why) for a listed wallet: the first chain its currency names that the
    address validates for, else any traced chain it validates for. `why` is "" when
    a chain was found, else `untraced:<CUR>` or `invalid`."""
    tried: List[str] = []
    untraced = ""
    for cur in currencies or []:
        chains = CURRENCY_CHAINS.get(cur.strip().upper())
        if chains:
            tried += [c for c in chains if c not in tried]
        elif not untraced:
            untraced = cur.strip().upper()
    for c in tried:
        if addresses.validate(address, c)[0]:
            return c, ""
    if untraced and not tried:
        return None, f"untraced:{untraced}"
    for c in ANY_CHAIN:
        if addresses.validate(address, c)[0]:
            return c, ""
    return None, "invalid"


def _sanction(p: dict) -> dict:
    """A `Sanction` entity's kept fields (decision 7); the programme falls back to
    the order number and provision (Israel's seizure orders name no programme)."""
    program = "; ".join(_strs(p, "program") or _strs(p, "programId"))
    if not program:
        program = ": ".join(x for x in ("; ".join(_strs(p, "authorityId")),
                                         "; ".join(_strs(p, "provisions"))) if x)
    return {"authority": "; ".join(_strs(p, "authority")), "program": program,
            "startDate": min(_strs(p, "startDate"), default=""),
            "endDate": max(_strs(p, "endDate"), default=""),
            "sourceUrl": next((u for u in map(_http_url, _strs(p, "sourceUrl")) if u), "")}


def _expired(sanctions: List[dict], today: str) -> bool:
    """Every sanction has an end date before today: no longer a current listing."""
    return bool(sanctions) and all(s["endDate"] and s["endDate"][:10] < today for s in sanctions)


def parse(path: Path, today: Optional[str] = None) -> dict:
    """Read one source's FtM file in two passes (decision 3).

    Returns {wallets: [{key, chain, holders, topics, source_url, sanctions}],
    holders: {id: record}, skipped: {reason: n}}. A wallet whose own sanctions
    (Israel's orders attach them to the wallet) all ended before `today` is
    skipped as expired. Raises ValueError when a line cannot be read.
    """
    today = today or dt.date.today().isoformat()
    wallets: List[dict] = []
    skipped: Dict[str, int] = {}
    holder_ids = set()
    seen = set()
    for e in _lines(path):
        if e.get("schema") != "CryptoWallet":
            continue
        p = _props(e)
        keys = _strs(p, "publicKey")
        if not keys:
            reason = "account" if _strs(p, "accountId") else "no-address"
            skipped[reason] = skipped.get(reason, 0) + 1
            continue
        holders = _strs(p, "holder")
        for key in keys:
            chain, why = chain_for(key, _strs(p, "currency"))
            if chain is None:
                skipped[why] = skipped.get(why, 0) + 1
                continue
            key = addresses.canonical(key, chain)
            if key.lower() in seen:
                continue
            seen.add(key.lower())
            wallets.append({"id": e.get("id"), "key": key, "chain": chain, "holders": holders,
                            "topics": _strs(p, "topics"),
                            "source_url": next((u for u in map(_http_url, _strs(p, "sourceUrl")) if u), "")})
            holder_ids.update(holders)
    records: Dict[str, dict] = {}
    sanctions: Dict[str, List[dict]] = {}
    wallet_ids = {w["id"] for w in wallets if w["id"]}
    if holder_ids or wallet_ids:
        for e in _lines(path):
            eid, schema, p = e.get("id"), e.get("schema"), _props(e)
            if eid in holder_ids and schema in HOLDER_SCHEMAS:
                names = _strs(p, *_NAME_PROPS)
                name = names[0] if names else str(e.get("caption") or eid)
                records[eid] = {
                    "id": eid, "schema": schema, "name": name,
                    "aliases": [a for a in _strs(p, *_ALIAS_PROPS) + names[1:] if a != name],
                    "jurisdictions": _strs(p, *_COUNTRY_PROPS),
                    "website": next((u for u in map(_http_url, _strs(p, "website")) if u), ""),
                    "topics": _strs(p, "topics"),
                    "lastmod": str(e.get("last_change") or "")[:10]}
            elif schema == "Sanction":
                for target in _strs(p, "entity"):
                    if target in holder_ids or target in wallet_ids:
                        sanctions.setdefault(target, []).append(_sanction(p))
    for hid, rec in records.items():
        rec["sanctions"] = [s for s in sanctions.get(hid, []) if not _expired([s], today)]
    kept = []
    for w in wallets:
        w["sanctions"] = sanctions.get(w["id"], []) if w["id"] else []
        if _expired(w["sanctions"], today):
            skipped["expired"] = skipped.get("expired", 0) + 1
            continue
        w["sanctions"] = [s for s in w["sanctions"] if not _expired([s], today)]
        kept.append(w)
    return {"wallets": kept, "holders": records, "skipped": skipped}


def skipped_note(skipped: Dict[str, int]) -> str:
    """'skipped …' for a source's line, by reason."""
    parts = []
    if skipped.get("account"):
        parts.append(f"{skipped['account']} exchange account ids without an address")
    if skipped.get("no-address"):
        parts.append(f"{skipped['no-address']} wallets without an address")
    untraced = {k.split(":", 1)[1]: n for k, n in skipped.items() if k.startswith("untraced:")}
    if untraced:
        parts.append(f"{sum(untraced.values())} on chains ChainRecon does not trace ("
                     + ", ".join(f"{c} {n}" for c, n in sorted(untraced.items())) + ")")
    if skipped.get("expired"):
        parts.append(f"{skipped['expired']} whose orders ended before today")
    if skipped.get("invalid"):
        parts.append(f"{skipped['invalid']} that are not valid addresses")
    return ("skipped " + "; ".join(parts)) if parts else ""


def _sanction_of(holder: Optional[dict], source: str, publisher: str,
                 own: Optional[List[dict]] = None) -> dict:
    """The row's sanction claim: list, authority, programmes, earliest start, a URL;
    from the wallet's own sanctions when it has them, else its holder's."""
    conf = SOURCES[source]
    ss = own or (holder or {}).get("sanctions") or []
    return {"list": conf["list"],
            "authority": next((s["authority"] for s in ss if s["authority"]), publisher),
            "program": "; ".join(dict.fromkeys(s["program"] for s in ss if s["program"])),
            "startDate": min((s["startDate"] for s in ss if s["startDate"]), default=""),
            "sourceUrl": next((s["sourceUrl"] for s in ss if s["sourceUrl"]), "")}


def rows_for(source: str, parsed: dict, publisher: str, today: str, version: str) -> Tuple[list, list]:
    """(imported rows, holder records) for one parsed source (decisions 5, 7)."""
    conf = SOURCES[source]
    licence = f"{LICENCE} (OpenSanctions)"
    rows = []
    for w in parsed["wallets"]:
        hid = next((h for h in w["holders"] if h in parsed["holders"]), "")
        holder = parsed["holders"].get(hid)
        if conf["type"] == "sanctioned":
            name = f"{conf['list']} (sanctioned)"
        else:
            name = f"{holder['name'] if holder else conf['list']} — {publisher} attribution"
        claim = _sanction_of(holder, source, publisher, w.get("sanctions"))
        if w["source_url"] and not claim["sourceUrl"]:
            claim["sourceUrl"] = w["source_url"]
        rows.append({"key": w["key"], "chain": w["chain"], "name": name, "type": conf["type"],
                     "category": conf["category"], "upstream": publisher, "licence": licence,
                     "imported_at": today, "lastmod": version, "confidence": "authority_data",
                     "strength": 3, "kind": "attribution",
                     "actor": f"os:{hid}" if hid else "",
                     "entity_how": "sanctions list" if hid else "",
                     "sanction": json.dumps(claim, ensure_ascii=False)})
    holders = []
    named = {h for w in parsed["wallets"] for h in w["holders"]}
    for hid, rec in parsed["holders"].items():
        if hid not in named:            # all its wallets skipped (expired orders)
            continue
        own = [s for w in parsed["wallets"] if hid in w["holders"] for s in w.get("sanctions") or []]
        holders.append(dict(rec, sanctions=[dict(s, list=conf["list"]) for s in rec["sanctions"] + own]
                            or [{"authority": publisher, "program": "", "list": conf["list"],
                                 "startDate": "", "sourceUrl": ""}]))
    return rows, holders


def _kept(dataset: str) -> str:
    try:
        prev = bulk.datasets().get(dataset)
    except sqlite3.Error:
        prev = None
    if prev and prev.get("count"):
        return (f"kept the previous copy ({prev['count']} addresses, "
                f"imported {prev.get('imported_at') or 'on an unknown date'})")
    return "no previous copy to keep"


def _publisher(index: dict) -> str:
    p = index.get("publisher") if isinstance(index.get("publisher"), dict) else {}
    return str(p.get("name") or index.get("title") or "").strip()


def import_source(source: str, timeout: int = 60, today: Optional[str] = None,
                  limit: int = MAX_BYTES) -> tuple:
    """Refresh one source: (title, count, error, note) as `labels.update()` reports.
    count None with no error means unchanged since the stored version."""
    ds = dataset_name(source)
    title = f"OpenSanctions {source}"
    today = today or dt.date.today().isoformat()
    try:
        index = _get_json(f"{BASE}/datasets/latest/{source}/index.json", timeout)
        version = str(index.get("version") or "").strip()
        res = {r.get("name"): r for r in index.get("resources") or [] if isinstance(r, dict)}
        url = str((res.get(WALLET_FILE) or {}).get("url") or "")
        if not url:
            raise ValueError(f"the index lists no {WALLET_FILE}")
        if not _ours(url):
            raise ValueError(f"the index points to a file outside {HOST}")
    except (requests.RequestException, ValueError) as e:
        return title, 0, f"{e}; {_kept(ds)}", ""
    prev = bulk.datasets().get(ds) or {}
    if version and prev.get("version") == version and prev.get("count"):
        return title, None, None, f"unchanged since {version} ({prev['count']} addresses)"
    publisher = _publisher(index)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = config.DATA_DIR / f"opensanctions-{source}.tmp"
    try:
        _download(url, tmp, timeout, limit)
        parsed = parse(tmp, today)
    except (requests.RequestException, ValueError, OSError, UnicodeDecodeError) as e:
        return title, 0, f"{e}; {_kept(ds)}", ""
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    rows, holders = rows_for(source, parsed, publisher, today, version)
    note = skipped_note(parsed["skipped"])
    if not rows:
        return title, 0, f"no wallet ChainRecon can use; {_kept(ds)}", note
    meta = {"dataset": ds, "title": f"OpenSanctions — {index.get('title') or source}",
            "source": f"OpenSanctions {source} ({publisher}), {BASE}/datasets/{source}/",
            "source_kind": "official-list", "url": url, "licence": LICENCE,
            "imported_at": today, "version": version}
    try:
        n = bulk.replace_dataset(meta, rows, holders=holders)
    except sqlite3.Error as e:
        return title, 0, f"could not store the list: {e}; {_kept(ds)}", note
    return title, n, None, f"version {version}" + (f"; {note}" if note else "")


OFAC_DATASETS = ("ofac-0xb10c", dataset_name("us_ofac_sdn"))


def compare_ofac() -> Optional[Tuple[int, int]]:
    """(only in OpenSanctions, only in 0xB10C) addresses of the two OFAC copies,
    or None unless both are stored (decision 8). Either copy flags an address."""
    stored = bulk.datasets()
    if not all(stored.get(d, {}).get("count") for d in OFAC_DATASETS):
        return None
    c = bulk._db()
    b10c, os_ofac = OFAC_DATASETS
    q = ("SELECT COUNT(*) FROM (SELECT key FROM imported WHERE dataset = ? "
         "EXCEPT SELECT key FROM imported WHERE dataset = ?)")
    return (c.execute(q, (os_ofac, b10c)).fetchone()[0], c.execute(q, (b10c, os_ofac)).fetchone()[0])


def compare_line() -> str:
    """The `update-labels` line about the two OFAC copies, or ''."""
    got = compare_ofac()
    if got is None:
        return ""
    only_os, only_b10c = got
    return (f"OFAC copies: {only_os} only in OpenSanctions, {only_b10c} only in 0xB10C; "
            "either copy marks an address sanctioned")


def new_crypto_sources(timeout: int = 60) -> List[str]:
    """Sources the catalog tags `sector.crypto` that are neither imported nor
    deliberately left out; [] when the catalog cannot be read."""
    try:
        cat = _get_json(CATALOG_URL, timeout)
    except (requests.RequestException, ValueError):
        return []
    out = []
    for d in cat.get("datasets") or []:
        if not isinstance(d, dict) or d.get("type") != "source":
            continue
        name = str(d.get("name") or "")
        if "sector.crypto" in (d.get("tags") or []) and name not in SOURCES \
                and name not in NOT_IMPORTED:
            out.append(name)
    return sorted(out)


def update(timeout: int = 60, progress: Optional[Callable[[str], None]] = None) -> List[tuple]:
    """Refresh every source; (title, count, error, note) per source, then one
    (title, None, None, note) line naming new crypto sources, if any."""
    results = []
    for source in SOURCES:
        if progress:
            progress(f"checking {source}")
        results.append(import_source(source, timeout))
    new = new_crypto_sources(timeout)
    if new:
        results.append(("OpenSanctions catalog", None, None,
                        "not imported: " + ", ".join(new) + " (new sources tagged sector.crypto)"))
    return results
