"""Large address sets kept in SQLite: exchange-published sets and imported lists.

OKX signs every address that holds customer funds for its proof of reserves —
over 300,000 of them, most of them per-customer *deposit* addresses. A deposit
address is the cash-out point: funds that land there are with an exchange that
knows the depositor. Labelling them outright catches a deposit the moment funds
arrive, before the exchange sweeps them onward — the window in which a freeze
request can still work. The behavioural off-ramp heuristic only sees the sweep.

That is far too many to ship in known.json or to load on every run, so the set
is downloaded on request (`chainrecon update-labels --okx`) into a SQLite file
and looked up one address at a time. Curated labels in known.json always win.

Labels imported from open lists (`chainrecon update-labels`) live in the same
file, in the `imported` table, keyed by (address, dataset): one address can be
known to several datasets, and each row keeps its provenance — the dataset, the
upstream source the dataset cites, the licence, the import date, the upstream's
own confidence, ChainRecon's strength (0-3) and whether it is an attribution or
a heuristic. A heuristic row is never shown as an address's label.
"""
import csv
import io
import json
import re
import sqlite3
import time
import zipfile
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import requests

from chainrecon import addresses, config, untrusted

DB_PATH: Path = config.DATA_DIR / "bulk_labels.sqlite"

OKX_PAGE = "https://www.okx.com/proof-of-reserves/download"
_OKX_FILE = re.compile(r"https://static\.okx\.com/cdn/okx/por/chain/por_csv_(\d{10})_V(\d+)\.zip")

# OKX network name -> chainrecon chain (only the chains chainrecon can trace)
OKX_NETWORKS = {"BTC": "btc", "TRON": "tron", "SOL": "sol", "ETH": "eth", "BSC": "bsc",
                "POLYGON": "polygon", "ARBITRUM": "arbitrum", "OPTIMISM": "optimism",
                "BASE": "base", "TON": "ton"}

_conn: Optional[sqlite3.Connection] = None


def _db() -> Optional[sqlite3.Connection]:
    """Open the store lazily; None when no set has been downloaded."""
    global _conn
    if _conn is None:
        if not DB_PATH.exists():
            return None
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _upgrade(_conn)
    return _conn


def _create(c: sqlite3.Connection) -> None:
    c.execute("CREATE TABLE IF NOT EXISTS labels (key TEXT PRIMARY KEY, chain TEXT, "
              "set_name TEXT) WITHOUT ROWID")
    c.execute("CREATE TABLE IF NOT EXISTS sets (set_name TEXT PRIMARY KEY, name TEXT, "
              "type TEXT, role TEXT, source TEXT, source_kind TEXT, snapshot TEXT, "
              "url TEXT, count INTEGER, imported_at INTEGER)")
    # imported lists: one row per (address, dataset), provenance per row
    c.execute("CREATE TABLE IF NOT EXISTS imported (key TEXT NOT NULL, dataset TEXT NOT NULL, "
              "chain TEXT, name TEXT, type TEXT, category TEXT, upstream TEXT, licence TEXT, "
              "imported_at TEXT, lastmod TEXT, confidence TEXT, strength INTEGER, kind TEXT, "
              "actor TEXT, sanction TEXT, PRIMARY KEY (key, dataset)) WITHOUT ROWID")
    c.execute("CREATE TABLE IF NOT EXISTS datasets (dataset TEXT PRIMARY KEY, title TEXT, "
              "source TEXT, source_kind TEXT, url TEXT, licence TEXT, count INTEGER, "
              "imported_at TEXT)")
    _upgrade(c)


def _upgrade(c: sqlite3.Connection) -> None:
    """Add columns that later versions introduced to an existing `imported` table."""
    if _has_table(c, "imported"):
        cols = {r[1] for r in c.execute("PRAGMA table_info(imported)")}
        if "sanction" not in cols:      # task 2.8: a dataset's sanctions claim
            with c:
                c.execute("ALTER TABLE imported ADD COLUMN sanction TEXT")


# columns of an imported row, in table order
IMPORTED_COLS = ("key", "dataset", "chain", "name", "type", "category", "upstream", "licence",
                 "imported_at", "lastmod", "confidence", "strength", "kind", "actor",
                 "sanction")
DATASET_COLS = ("dataset", "title", "source", "source_kind", "url", "licence", "count",
                "imported_at")


def _reset() -> None:
    """Drop the cached connection so the next lookup sees what was just written."""
    global _conn
    if _conn is not None:
        _conn.close()
    _conn = None


def _has_table(c: sqlite3.Connection, name: str) -> bool:
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                     (name,)).fetchone() is not None


def _clean(v):
    return untrusted.plain(v) if isinstance(v, str) else v


def replace_dataset(meta: dict, rows: Iterable[dict]) -> int:
    """Store one dataset's rows, replacing its previous copy in one transaction.

    `meta` holds the DATASET_COLS (count is filled in); each row the IMPORTED_COLS
    except `dataset`. A failure leaves the previous copy in place. Returns the
    number of addresses stored.
    """
    name = meta["dataset"]
    fresh: Dict[str, tuple] = {}
    for r in rows:
        key = r["key"].strip().lower()
        # imported text is untrusted: control codes (terminal escapes) never reach the DB;
        # markup and formulas are neutralised by each output (design.md decision 9)
        fresh[key] = tuple(key if col == "key" else name if col == "dataset"
                           else _clean(r.get(col)) for col in IMPORTED_COLS)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    try:
        _create(c)
        with c:
            c.execute("DELETE FROM imported WHERE dataset = ?", (name,))
            c.executemany(f"INSERT INTO imported VALUES ({','.join('?' * len(IMPORTED_COLS))})",
                          fresh.values())
            c.execute(f"INSERT OR REPLACE INTO datasets VALUES "
                      f"({','.join('?' * len(DATASET_COLS))})",
                      tuple(len(fresh) if col == "count" else meta.get(col, "")
                            for col in DATASET_COLS))
    finally:
        c.close()
    _reset()
    return len(fresh)


def drop_dataset(name: str) -> int:
    """Remove one dataset's rows; returns how many addresses it held."""
    if not DB_PATH.exists():
        return 0
    c = sqlite3.connect(DB_PATH)
    try:
        if not _has_table(c, "imported"):
            return 0
        with c:
            gone = c.execute("DELETE FROM imported WHERE dataset = ?", (name,)).rowcount
            if _has_table(c, "datasets"):
                c.execute("DELETE FROM datasets WHERE dataset = ?", (name,))
    finally:
        c.close()
    _reset()
    return gone


def datasets() -> Dict[str, dict]:
    """Imported datasets with their licence, count and import date."""
    c = _db()
    if c is None or not _has_table(c, "datasets"):
        return {}
    return {r[0]: dict(zip(DATASET_COLS, r)) for r in
            c.execute(f"SELECT {', '.join(DATASET_COLS)} FROM datasets").fetchall()}


def imported_rows(address: str) -> List[dict]:
    """Every imported row for an address, strongest first, with its dataset's details."""
    c = _db()
    if c is None or not _has_table(c, "imported"):
        return []
    cols = ", ".join(f"i.{col}" for col in IMPORTED_COLS)
    found = c.execute(f"SELECT {cols}, d.title, d.source, d.source_kind, d.url "
                      "FROM imported i LEFT JOIN datasets d USING (dataset) WHERE i.key = ? "
                      "ORDER BY i.strength DESC, i.dataset", (address.strip().lower(),)).fetchall()
    return [dict(zip(IMPORTED_COLS + ("title", "source", "source_kind", "url"), r))
            for r in found]


# Lookup tiers among imported rows (design.md decision 2): official lists first,
# then sets a service publishes about itself, then every other attribution.
TIERS = {"official-list": 0, "self-published": 1}
OTHER_TIER = 2


def tier(row: dict) -> int:
    """Where a label's source sits in the lookup order; lower wins."""
    return TIERS.get(row.get("source_kind") or "", OTHER_TIER)


def lookup_imported(address: str) -> Optional[dict]:
    """The label shown for an address from the imported lists: an official list
    first, then a self-published set, then the strongest other attribution (ties
    by dataset name). Heuristic rows are never chosen."""
    rows = [r for r in imported_rows(address) if r["kind"] != "heuristic"]
    row = min(rows, key=lambda r: (tier(r), -(r["strength"] or 0), r["dataset"]), default=None)
    if row is None:
        return None
    name, entity = row["name"], None
    if tier(row) == 0 and row["type"] == "sanctioned":
        # the official list gives the flag; another dataset's sanctions tag
        # (GraphSense `aidecisions_ofac`) may give the sanctioned entity's name
        entity = next((c for c in sanction_claims(rows) if c["name"]), None)
        if entity:
            name = f"{name}: {entity['name']}"
    source = row["source"] or row["title"] or row["dataset"]
    if row["upstream"]:
        source += f"; upstream: {row['upstream']}"
    if row["imported_at"]:
        source += f", downloaded {row['imported_at']}"
    if entity:
        source += f"; entity name from {entity['dataset']}"
    return {"name": name, "type": row["type"], "source": source,
            "source_kind": row["source_kind"] or "", "added": row["imported_at"],
            "chain": row["chain"], "dataset": row["dataset"], "upstream": row["upstream"],
            "licence": row["licence"], "confidence": row["confidence"],
            "strength": row["strength"], "kind": row["kind"], "category": row["category"],
            "actor": row["actor"] or "",
            "entity": entity["name"] if entity else ""}


def sanction_claims(rows: List[dict]) -> List[dict]:
    """Sanctions tags from datasets other than an official list (design.md
    decision 12): each says only that the address *was* listed, per that dataset."""
    out = []
    for r in rows:
        if tier(r) == 0 or not r.get("sanction"):
            continue
        try:
            claim = json.loads(r["sanction"])
        except (TypeError, ValueError):
            continue
        if isinstance(claim, dict):
            out.append({"dataset": r["dataset"], "name": str(claim.get("name") or "").strip(),
                        "date": str(claim.get("date") or "").strip(),
                        "list": str(claim.get("list") or "").strip(),
                        "upstream": str(claim.get("upstream") or "").strip(),
                        "imported_at": r.get("imported_at") or ""})
    return out


def sanctions_notes(address: str) -> List[str]:
    """What other datasets say about sanctions on an address that the current
    official list does not (design.md decision 12): "listed by OFAC per
    <dataset>, <date>; not on the current list". Empty when the address is on
    the current list, or no dataset claims it was listed."""
    rows = imported_rows(address)
    if any(tier(r) == 0 and r["type"] == "sanctioned" for r in rows):
        return []
    official = [d for d in datasets().values() if d.get("source_kind") == "official-list"]
    notes = []
    for c in sanction_claims(rows):
        by = f"listed by {c['list']}" if c["list"] else "listed as sanctioned"
        when = c["date"] or f"downloaded {c['imported_at']}" if c["date"] or c["imported_at"] else ""
        text = f"{by} per {c['dataset']}" + (f", {when}" if when else "")
        if c["name"]:
            text += f" (as {c['name']})"
        if official:
            latest = max(d.get("imported_at") or "" for d in official)
            text += "; not on the current list" + (f" (downloaded {latest})" if latest else "")
        else:
            text += ("; the current official list has not been downloaded "
                     "(run `chainrecon update-labels`)")
        notes.append(text)
    return notes


def imported_count() -> int:
    """Distinct addresses known to the imported lists."""
    c = _db()
    if c is None or not _has_table(c, "imported"):
        return 0
    return c.execute("SELECT COUNT(DISTINCT key) FROM imported").fetchone()[0]


def lookup(address: str) -> Optional[dict]:
    c = _db()
    if c is None:
        return None
    row = c.execute("SELECT s.name, s.type, s.role, s.source, s.source_kind, s.snapshot, l.chain, "
                    "s.set_name, s.url "
                    "FROM labels l JOIN sets s USING (set_name) WHERE l.key = ?",
                    (address.strip().lower(),)).fetchone()
    if not row:
        return None
    name, typ, role, source, kind, snapshot, chain, set_name, url = row
    return {"name": name, "type": typ, "role": role, "source": source,
            "source_kind": kind, "added": snapshot, "chain": chain, "dataset": set_name,
            "url": url or ""}


def sets() -> Dict[str, dict]:
    """What has been downloaded, for `labels audit`."""
    c = _db()
    if c is None:
        return {}
    cols = ["set_name", "name", "snapshot", "url", "count", "imported_at"]
    return {r[0]: dict(zip(cols, r)) for r in
            c.execute(f"SELECT {', '.join(cols)} FROM sets").fetchall()}


def latest_okx_url(timeout: int = 30) -> str:
    """The newest address file linked from OKX's proof-of-reserves download page."""
    html = requests.get(OKX_PAGE, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"}).text
    found = {(m.group(1), int(m.group(2))): m.group(0) for m in _OKX_FILE.finditer(html)}
    if not found:
        raise ValueError("no address file found on OKX's proof-of-reserves page")
    return found[max(found)]


def _okx_csv_name(zip_path: Path) -> str:
    with zipfile.ZipFile(zip_path) as z:
        return next(n for n in z.namelist() if n.lower().endswith(".csv"))


def _okx_rows(zip_path: Path):
    """Yield (network, address) from OKX's file: a totals table, a blank line,
    then one row per address with its network and ownership signature."""
    with zipfile.ZipFile(zip_path) as z:
        with z.open(_okx_csv_name(zip_path)) as raw:
            f = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
            for line in f:
                if line.lower().startswith("coin,type,network"):
                    header = next(csv.reader([line]))
                    break
            else:
                raise ValueError("unexpected OKX file layout: no address table")
            idx = {h.strip().lower(): i for i, h in enumerate(header)}
            n_i, a_i, s_i = idx["network"], idx["address"], idx["signature1"]
            for row in csv.reader(f):
                if len(row) > max(n_i, a_i, s_i) and row[s_i].strip():   # signed only
                    yield row[n_i].strip().upper(), row[a_i].strip()


def import_okx(source: Optional[str] = None,
               progress: Optional[Callable[[str], None]] = None) -> Tuple[int, str]:
    """Download (or read a local copy of) OKX's signed address file and store it.

    Returns (addresses stored, snapshot). The previous OKX set is replaced in
    one transaction, so a failed import leaves the old one in place.
    """
    say = progress or (lambda m: None)
    url = source or latest_okx_url()
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)

    if Path(url).exists():
        zip_path, downloaded = Path(url), False
        # the source text can end up in a report; a local path would leak the user's name
        url = f"local copy {zip_path.name}"
    else:
        zip_path, downloaded = config.DATA_DIR / "okx_por.zip.part", True
        say(f"downloading {url}")
        with requests.get(url, stream=True, timeout=60,
                          headers={"User-Agent": "Mozilla/5.0"}) as r:
            r.raise_for_status()
            with open(zip_path, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)

    try:
        # the snapshot time is in the file name: okx_por_2026090800_V1.csv
        stamp = re.search(r"(\d{10})", _okx_csv_name(zip_path) + " " + url)
        snapshot = (f"{stamp[1][:4]}-{stamp[1][4:6]}-{stamp[1][6:8]}" if stamp
                    else "unknown date")
        say("reading addresses")
        rows, validators, bad = {}, 0, 0
        for network, addr in _okx_rows(zip_path):
            chain = OKX_NETWORKS.get(network)
            if not chain:
                continue
            if chain == "ton":          # one spelling per account, the one wallets show
                addr = addresses.ton_friendly(addr) or addr
            key = addr.lower()
            if key in rows:
                continue
            if chain == "eth" and len(addr) == 98:
                validators += 1       # a staking validator's public key, not an address
                continue
            if not addresses.validate(addr, chain)[0]:
                bad += 1
                continue
            rows[key] = (key, chain, "okx")

        c = sqlite3.connect(DB_PATH)
        try:
            _create(c)
            with c:
                c.execute("DELETE FROM labels WHERE set_name = 'okx'")
                c.executemany("INSERT OR REPLACE INTO labels VALUES (?, ?, ?)", rows.values())
                c.execute("INSERT OR REPLACE INTO sets VALUES (?,?,?,?,?,?,?,?,?,?)", (
                    "okx", "OKX deposit address", "exchange", "deposit",
                    f"one of the ~{len(rows) // 1000}k addresses OKX signed ('I am an OKX "
                    f"address') in its proof-of-reserves snapshot {snapshot} ({url}); most are "
                    "customer deposit addresses. Signature not verified by ChainRecon.",
                    "self-published", snapshot, url, len(rows), int(time.time())))
        finally:
            c.close()
    finally:
        if downloaded:
            zip_path.unlink(missing_ok=True)

    _reset()
    say(f"stored {len(rows)} addresses"
        + (f", skipped {validators} ETH staking validator keys" if validators else "")
        + (f", skipped {bad} malformed" if bad else ""))
    return len(rows), snapshot
