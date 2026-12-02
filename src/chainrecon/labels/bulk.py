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

Stablecoin freezes (Tether, Circle) that a dataset carries are kept in the
`freezes` table, one row per (address, chain, issuer, dataset), replaced with
that dataset. A freeze is a fact about an address, never a label: it sets no
type and no risk (add-stablecoin-freeze-facts, design.md decisions 3 and 6).
"""
import csv
import io
import json
import re
import sqlite3
import threading
import time
import unicodedata
import zipfile
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple

import requests

from chainrecon import addresses, config, untrusted

DB_PATH: Path = config.DATA_DIR / "bulk_labels.sqlite"
# imported labels the user hid on this machine (design.md decision 14)
HIDDEN_PATH: Path = config.DATA_DIR / "hidden_labels.json"

OKX_PAGE = "https://www.okx.com/proof-of-reserves/download"
_OKX_FILE = re.compile(r"https://static\.okx\.com/cdn/okx/por/chain/por_csv_(\d{10})_V(\d+)\.zip")

# OKX network name -> chainrecon chain (only the chains chainrecon can trace)
OKX_NETWORKS = {"BTC": "btc", "TRON": "tron", "SOL": "sol", "ETH": "eth", "BSC": "bsc",
                "POLYGON": "polygon", "ARBITRUM": "arbitrum", "OPTIMISM": "optimism",
                "BASE": "base", "TON": "ton", "XRP": "xrp", "LINEA": "linea", "MANTLE": "mantle",
                "SONIC": "sonic", "UNICHAIN": "unichain", "CELO": "celo", "ABSTRACT": "abstract",
                "BERACHAIN": "berachain", "BERA": "berachain", "WORLDCHAIN": "worldchain", "SEI": "sei",
                "SEIEVM": "sei", "HYPEREVM": "hyperevm", "MONAD": "monad", "PLASMA": "plasma",
                "STABLE": "stable", "AVAXC": "avalanche",
                # fix-okx-linea-native-spam 1.1 (file por_csv_2026110100): Linea is spelled
                # ETH_LINEA; Dogecoin and Litecoin were read chains never mapped. Names are
                # mapped one by one: no ETH_ prefix stripping (ETH-ROBINHOOD is another chain)
                "ETH_LINEA": "linea", "DOGE": "doge", "LTC": "ltc",
                # add-bch-chain 2.1 (file por_csv_2026110100): 21 signed BCH rows, legacy 3…
                "BCH": "bch"}

# fix-sqlite-threads: one connection per thread. The web server answers each
# request in its own thread; one connection shared across them gave SQLITE_MISUSE
# ("bad parameter or other API misuse") when graph facts ran beside a profile.
# _reset() bumps the generation, so every thread reopens on its next lookup.
_local = threading.local()
_lock = threading.Lock()
_gen = 0
_upgraded = -1          # the generation whose store _upgrade last ran on


def _db() -> Optional[sqlite3.Connection]:
    """This thread's connection to the store, opened lazily; None when no set
    has been downloaded."""
    global _upgraded
    held = getattr(_local, "conn", None)
    if held is not None and _local.gen == _gen:
        return held
    if held is not None:
        held.close()
        _local.conn = None
    if not DB_PATH.exists():
        return None
    gen = _gen
    c = sqlite3.connect(DB_PATH)
    with _lock:
        if _upgraded != gen:
            _upgrade(c)
            _upgraded = gen
    _local.conn, _local.gen = c, gen
    return c


def _create(c: sqlite3.Connection) -> None:
    c.execute("CREATE TABLE IF NOT EXISTS labels (key TEXT PRIMARY KEY, chain TEXT, "
              "set_name TEXT) WITHOUT ROWID")
    c.execute("CREATE TABLE IF NOT EXISTS sets (set_name TEXT PRIMARY KEY, name TEXT, "
              "type TEXT, role TEXT, source TEXT, source_kind TEXT, snapshot TEXT, "
              "url TEXT, count INTEGER, imported_at INTEGER, entity TEXT)")
    # imported lists: one row per (address, dataset), provenance per row
    c.execute("CREATE TABLE IF NOT EXISTS imported (key TEXT NOT NULL, dataset TEXT NOT NULL, "
              "chain TEXT, name TEXT, type TEXT, category TEXT, upstream TEXT, licence TEXT, "
              "imported_at TEXT, lastmod TEXT, confidence TEXT, strength INTEGER, kind TEXT, "
              "actor TEXT, sanction TEXT, entity_name TEXT, entity_how TEXT, spelled TEXT, "
              "PRIMARY KEY (key, dataset)) WITHOUT ROWID")
    c.execute("CREATE TABLE IF NOT EXISTS datasets (dataset TEXT PRIMARY KEY, title TEXT, "
              "source TEXT, source_kind TEXT, url TEXT, licence TEXT, count INTEGER, "
              "imported_at TEXT, version TEXT)")
    _upgrade(c)


# entities (add-entity-model, design.md decision 2): one record per GraphSense
# actor, replaced with the TagPacks dataset; aliases are normalised names, ids
# and website hosts used for exact matching (decision 4)
_ENTITIES_SQL = ("CREATE TABLE IF NOT EXISTS entities (id TEXT PRIMARY KEY, name TEXT, "
                 "categories TEXT, jurisdictions TEXT, website TEXT, aliases TEXT, source TEXT, "
                 "dataset TEXT, lastmod TEXT, imported_at TEXT, schema TEXT, topics TEXT, "
                 "sanctions TEXT) WITHOUT ROWID")
_ALIASES_SQL = ("CREATE TABLE IF NOT EXISTS entity_aliases (alias TEXT NOT NULL, id TEXT NOT NULL, "
                "PRIMARY KEY (alias, id)) WITHOUT ROWID")
# add-opensanctions (design decision 7): the holder of a sanctioned wallet as one
# source dataset names it; the `entities` row (`os:<id>`, dataset `opensanctions`)
# is rebuilt from every source that names the holder
_HOLDERS_SQL = ("CREATE TABLE IF NOT EXISTS sanction_holders (id TEXT NOT NULL, dataset TEXT NOT NULL, "
                "schema TEXT, name TEXT, aliases TEXT, jurisdictions TEXT, topics TEXT, sanctions TEXT, "
                "lastmod TEXT, PRIMARY KEY (id, dataset)) WITHOUT ROWID")
OS_ENTITY_DATASET = "opensanctions"
_ACTOR_INDEX_SQL = "CREATE INDEX IF NOT EXISTS imported_actor ON imported (actor)"

_FREEZES_SQL = ("CREATE TABLE IF NOT EXISTS freezes (key TEXT NOT NULL, chain TEXT NOT NULL, "
                "issuer TEXT NOT NULL, token TEXT, dataset TEXT NOT NULL, as_of TEXT, "
                "imported_at TEXT, upstream TEXT, "
                "PRIMARY KEY (key, chain, issuer, dataset)) WITHOUT ROWID")

# add-bitcoinheist-and-mining-pools (design decision 3): mempool's pool list —
# names, links, coinbase tags and payout addresses — replaced with its dataset
_POOLS_SQL = ("CREATE TABLE IF NOT EXISTS mining_pools (id INTEGER PRIMARY KEY, name TEXT, "
              "link TEXT, tags TEXT, addresses TEXT) WITHOUT ROWID")
POOLS_DATASET = "mempool-mining-pools"


def _upgrade(c: sqlite3.Connection) -> None:
    """Add columns that later versions introduced to an existing `imported` table."""
    if _has_table(c, "imported"):
        cols = {r[1] for r in c.execute("PRAGMA table_info(imported)")}
        if "sanction" not in cols:      # task 2.8: a dataset's sanctions claim
            with c:
                c.execute("ALTER TABLE imported ADD COLUMN sanction TEXT")
    if not _has_table(c, "freezes"):    # add-stablecoin-freeze-facts
        with c:
            c.execute(_FREEZES_SQL)
    # add-entity-model (decisions 2, 10): entity tables, the wallet-attribution
    # entity name and how a row's entity was resolved, a set's entity
    with c:
        if _has_table(c, "imported"):
            cols = {r[1] for r in c.execute("PRAGMA table_info(imported)")}
            # add-custodial-mixers decision 2: the source's spelling of a key whose
            # chain is case-sensitive (base58), kept beside the lower-cased key
            for col in ("entity_name", "entity_how", "spelled"):
                if col not in cols:
                    c.execute(f"ALTER TABLE imported ADD COLUMN {col} TEXT")
            c.execute(_ACTOR_INDEX_SQL)
        if _has_table(c, "sets") and "entity" not in {
                r[1] for r in c.execute("PRAGMA table_info(sets)")}:
            c.execute("ALTER TABLE sets ADD COLUMN entity TEXT")
        c.execute(_ENTITIES_SQL)
        c.execute(_ALIASES_SQL)
        # add-opensanctions (decisions 2, 7): a source's version, an entity's FtM
        # schema, topics and sanctions, the holders each sanctions list names
        ecols = {r[1] for r in c.execute("PRAGMA table_info(entities)")}
        for col in ("schema", "topics", "sanctions"):
            if col not in ecols:
                c.execute(f"ALTER TABLE entities ADD COLUMN {col} TEXT")
        if _has_table(c, "datasets") and "version" not in {
                r[1] for r in c.execute("PRAGMA table_info(datasets)")}:
            c.execute("ALTER TABLE datasets ADD COLUMN version TEXT")
        c.execute(_HOLDERS_SQL)


# columns of an imported row, in table order
IMPORTED_COLS = ("key", "dataset", "chain", "name", "type", "category", "upstream", "licence",
                 "imported_at", "lastmod", "confidence", "strength", "kind", "actor",
                 "sanction", "entity_name", "entity_how", "spelled")
# columns of a stored entity, in table order (add-entity-model decision 2)
ENTITY_COLS = ("id", "name", "categories", "jurisdictions", "website", "aliases", "source",
               "dataset", "lastmod", "imported_at", "schema", "topics", "sanctions")
# columns of a stored sanctions-list holder, in table order (add-opensanctions decision 7)
HOLDER_COLS = ("id", "dataset", "schema", "name", "aliases", "jurisdictions", "topics", "sanctions",
               "lastmod")
# columns of a stored stablecoin freeze, in table order
FREEZE_COLS = ("key", "chain", "issuer", "token", "dataset", "as_of", "imported_at", "upstream")
DATASET_COLS = ("dataset", "title", "source", "source_kind", "url", "licence", "count",
                "imported_at", "version")


def _reset() -> None:
    """Drop the cached connections (this thread's now, other threads' on their
    next lookup) so the next lookup sees what was just written."""
    global _gen
    with _lock:
        _gen += 1
    held = getattr(_local, "conn", None)
    if held is not None:
        held.close()
        _local.conn = None


def _has_table(c: sqlite3.Connection, name: str) -> bool:
    return c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                     (name,)).fetchone() is not None


def _clean(v):
    return untrusted.plain(v) if isinstance(v, str) else v


def normalise(name: str) -> str:
    """A name or id as entity matching compares it (add-entity-model decision 4):
    lower case, accents dropped, only letters and digits, a trailing 'exchange',
    'com' or 'io' dropped ('Binance.com' and 'binance' are the same)."""
    t = unicodedata.normalize("NFKD", untrusted.plain(name)).encode("ascii", "ignore").decode()
    t = re.sub(r"[^a-z0-9]", "", t.lower())
    stripped = re.sub(r"(?:exchange|com|io)$", "", t)
    return stripped or t


def host(uri: str) -> str:
    """A website's host: 'https://www.Binance.com/en' → 'binance.com'; '' if none."""
    t = untrusted.plain(uri).strip().lower()
    t = re.sub(r"^[a-z][a-z0-9+.-]*://", "", t).split("/", 1)[0].split("?", 1)[0]
    t = t.rsplit("@", 1)[-1].split(":", 1)[0]
    t = t[4:] if t.startswith("www.") else t
    return t if re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", t) else ""


def _entity_aliases(e: dict) -> set:
    """The normalised forms an entity is matched by: id, name, aliases, hosts."""
    forms = {normalise(e["id"]), normalise(e.get("name") or "")}
    for a in e.get("aliases") or []:
        forms.add(normalise(a))
    for h in [e.get("website") or ""] + list(e.get("hosts") or []):
        if h:
            forms.add(h)
            forms.add(normalise(h))
    return {f for f in forms if f}


def replace_dataset(meta: dict, rows: Iterable[dict],
                    freezes: Optional[Iterable[dict]] = None,
                    entities: Optional[Iterable[dict]] = None,
                    holders: Optional[Iterable[dict]] = None,
                    pools: Optional[Iterable[dict]] = None) -> int:
    """Store one dataset's rows, replacing its previous copy in one transaction.

    `meta` holds the DATASET_COLS (count is filled in); each row the IMPORTED_COLS
    except `dataset`. `freezes` (FREEZE_COLS except `dataset`) replace the
    dataset's stored stablecoin freezes in the same transaction; None leaves them
    as they are. `entities` (id, name, categories, jurisdictions, website, aliases,
    hosts, lastmod, source) replace the dataset's stored entities the same way
    (add-entity-model decision 2). `holders` (id, schema, name, aliases,
    jurisdictions, website, topics, sanctions, lastmod) replace the holders this
    sanctions list names, and the `os:` entities are rebuilt from every list's
    holders (add-opensanctions decision 7). A failure leaves the previous copy in place.
    Returns the number of addresses stored.
    """
    name = meta["dataset"]
    fresh: Dict[str, tuple] = {}
    for r in rows:
        spelled = r["key"].strip()
        key = spelled.lower()
        # the source's spelling is kept only when lower-casing changed it, and only
        # when it is a plain address (no control codes, spaces or markup)
        spelled = spelled if spelled != key and re.fullmatch(r"[A-Za-z0-9]{20,100}", spelled) else ""
        # imported text is untrusted: control codes (terminal escapes) never reach the DB;
        # markup and formulas are neutralised by each output (design.md decision 9)
        fresh[key] = tuple(key if col == "key" else name if col == "dataset" else spelled if col == "spelled"
                           else _clean(r.get(col)) for col in IMPORTED_COLS)
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    try:
        _create(c)
        with c:
            c.execute("DELETE FROM imported WHERE dataset = ?", (name,))
            c.executemany(f"INSERT INTO imported VALUES ({','.join('?' * len(IMPORTED_COLS))})",
                          fresh.values())
            if freezes is not None:
                c.execute("DELETE FROM freezes WHERE dataset = ?", (name,))
                c.executemany(f"INSERT OR REPLACE INTO freezes VALUES "
                              f"({','.join('?' * len(FREEZE_COLS))})",
                              [tuple(f["key"].strip().lower() if col == "key"
                                     else name if col == "dataset" else _clean(f.get(col))
                                     for col in FREEZE_COLS) for f in freezes])
            if entities is not None:
                c.execute("DELETE FROM entity_aliases WHERE id IN "
                          "(SELECT id FROM entities WHERE dataset = ?)", (name,))
                c.execute("DELETE FROM entities WHERE dataset = ?", (name,))
                for e in entities:
                    e = {k: _clean(v) if isinstance(v, str) else
                         [_clean(x) for x in v] if isinstance(v, list) else v
                         for k, v in e.items()}
                    shown = list(dict.fromkeys(list(e.get("aliases") or [])
                                               + list(e.get("hosts") or [])))
                    c.execute(f"INSERT OR REPLACE INTO entities VALUES "
                              f"({','.join('?' * len(ENTITY_COLS))})",
                              (e["id"], e.get("name") or e["id"],
                               json.dumps(list(e.get("categories") or [])),
                               json.dumps(list(e.get("jurisdictions") or [])),
                               e.get("website") or "", json.dumps(shown),
                               e.get("source") or "", name, e.get("lastmod") or "",
                               meta.get("imported_at", ""), e.get("schema") or "Organization",
                               json.dumps(list(e.get("topics") or [])),
                               json.dumps(list(e.get("sanctions") or []))))
                    c.executemany("INSERT OR IGNORE INTO entity_aliases VALUES (?, ?)",
                                  [(a, e["id"]) for a in _entity_aliases(e)])
            if holders is not None:
                c.execute("DELETE FROM sanction_holders WHERE dataset = ?", (name,))
                c.executemany(f"INSERT OR REPLACE INTO sanction_holders VALUES "
                              f"({','.join('?' * len(HOLDER_COLS))})",
                              [_holder_row(h, name) for h in holders])
                _rebuild_holders(c, meta.get("imported_at", ""))
            if pools is not None:
                c.execute(_POOLS_SQL)
                c.execute("DELETE FROM mining_pools")
                c.executemany("INSERT OR REPLACE INTO mining_pools VALUES (?, ?, ?, ?, ?)",
                              [(int(p["id"]), _clean(str(p.get("name") or "")),
                                _clean(str(p.get("link") or "")),
                                json.dumps([_clean(str(x)) for x in p.get("tags") or []]),
                                json.dumps([str(x) for x in p.get("addresses") or []]))
                               for p in pools])
            c.execute(f"INSERT OR REPLACE INTO datasets VALUES "
                      f"({','.join('?' * len(DATASET_COLS))})",
                      tuple(len(fresh) if col == "count" else meta.get(col, "")
                            for col in DATASET_COLS))
    finally:
        c.close()
    _reset()
    return len(fresh)


def _holder_row(h: dict, dataset: str) -> tuple:
    """A sanctions-list holder as stored: only the kept properties (decision 7)."""
    def texts(v):
        return [_clean(str(x)) for x in (v or []) if str(x).strip()]
    sanctions = [{k: _clean(str(s.get(k) or "")) for k in SANCTION_KEYS}
                 for s in h.get("sanctions") or [] if isinstance(s, dict)]
    aliases = texts(h.get("aliases"))
    if h.get("website"):
        aliases.append(_clean(str(h["website"])))
    return (str(h["id"]), dataset, _clean(str(h.get("schema") or "LegalEntity")),
            _clean(str(h.get("name") or h["id"])), json.dumps(aliases, ensure_ascii=False),
            json.dumps(texts(h.get("jurisdictions"))), json.dumps(texts(h.get("topics"))),
            json.dumps(sanctions, ensure_ascii=False), _clean(str(h.get("lastmod") or "")))


# a more specific FtM schema wins when two lists file one holder differently
_SCHEMA_RANK = {"Person": 0, "Company": 1, "Organization": 2, "PublicBody": 3, "LegalEntity": 4}


def _rebuild_holders(c: sqlite3.Connection, imported_at: str) -> None:
    """Rebuild the `os:` entities from every list's holders: one record per
    OpenSanctions id, its aliases, countries, topics and sanctions merged."""
    c.execute("DELETE FROM entity_aliases WHERE id IN "
              "(SELECT id FROM entities WHERE dataset = ?)", (OS_ENTITY_DATASET,))
    c.execute("DELETE FROM entities WHERE dataset = ?", (OS_ENTITY_DATASET,))
    merged: Dict[str, dict] = {}
    found = [dict(zip(HOLDER_COLS, row)) for row in c.execute(
        f"SELECT {', '.join(HOLDER_COLS)} FROM sanction_holders").fetchall()]
    # lists in their naming order, so a holder's sanctions read OFAC, UK, France…
    for h in sorted(found, key=lambda h: (h["id"], LIST_ORDER.get(h["dataset"], 9), h["dataset"])):
        m = merged.setdefault(h["id"], {"name": h["name"], "schema": h["schema"], "aliases": [],
                                        "jurisdictions": [], "topics": [], "sanctions": [],
                                        "lists": [], "lastmod": ""})
        if _SCHEMA_RANK.get(h["schema"], 9) < _SCHEMA_RANK.get(m["schema"], 9):
            m["schema"] = h["schema"]
        for col in ("aliases", "jurisdictions", "topics"):
            try:
                m[col] += [str(x) for x in json.loads(h[col] or "[]")]
            except (TypeError, ValueError):
                pass
        if h["name"] != m["name"]:
            m["aliases"].append(h["name"])
        m["sanctions"] += _sanction_list(h["sanctions"])
        m["lists"].append(h["dataset"])
        m["lastmod"] = max(m["lastmod"], h["lastmod"] or "")
    for hid, m in merged.items():
        eid = f"os:{hid}"
        # websites travel with the aliases in sanction_holders: the first is the
        # record's website, every one is matched by its host
        urls = [a for a in dict.fromkeys(m["aliases"]) if re.match(r"^https?://", a, re.I)]
        aliases = [a for a in dict.fromkeys(m["aliases"]) if a and a != m["name"] and a not in urls]
        hosts = [host(a) for a in urls]
        sanctions = [dict(s) for s in {json.dumps(s, sort_keys=True): s
                                       for s in m["sanctions"]}.values()]
        c.execute(f"INSERT OR REPLACE INTO entities VALUES ({','.join('?' * len(ENTITY_COLS))})",
                  (eid, m["name"], "[]", json.dumps(list(dict.fromkeys(m["jurisdictions"]))),
                   urls[0] if urls else "", json.dumps(aliases, ensure_ascii=False),
                   "OpenSanctions (CC BY-NC 4.0): " + ", ".join(m["lists"]), OS_ENTITY_DATASET,
                   m["lastmod"], imported_at, m["schema"],
                   json.dumps(list(dict.fromkeys(m["topics"]))),
                   json.dumps(sanctions, ensure_ascii=False)))
        e = {"id": hid, "name": m["name"], "aliases": aliases, "hosts": [h for h in hosts if h]}
        c.executemany("INSERT OR IGNORE INTO entity_aliases VALUES (?, ?)",
                      [(a, eid) for a in _entity_aliases(e) | {normalise(eid)}])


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
            if name == POOLS_DATASET and _has_table(c, "mining_pools"):
                c.execute("DELETE FROM mining_pools")
            if _has_table(c, "freezes"):
                c.execute("DELETE FROM freezes WHERE dataset = ?", (name,))
            if _has_table(c, "datasets"):
                c.execute("DELETE FROM datasets WHERE dataset = ?", (name,))
            if _has_table(c, "sanction_holders") and c.execute(
                    "DELETE FROM sanction_holders WHERE dataset = ?", (name,)).rowcount:
                _rebuild_holders(c, time.strftime("%Y-%m-%d"))
    finally:
        c.close()
    _reset()
    return gone


def stored_entity(entity_id: str) -> Optional[dict]:
    """One stored entity record (ENTITY_COLS, lists decoded), or None."""
    c = _db()
    if c is None or not _has_table(c, "entities"):
        return None
    r = c.execute(f"SELECT {', '.join(ENTITY_COLS)} FROM entities WHERE id = ?",
                  (entity_id,)).fetchone()
    if not r:
        return None
    e = dict(zip(ENTITY_COLS, r))
    for col in ("categories", "jurisdictions", "aliases", "topics"):
        try:
            e[col] = [str(x) for x in json.loads(e[col] or "[]")]
        except (TypeError, ValueError):
            e[col] = []
    e["schema"] = e.get("schema") or "Organization"
    e["sanctions"] = _sanction_list(e.get("sanctions"))
    return e


SANCTION_KEYS = ("authority", "program", "list", "startDate", "sourceUrl")


def _sanction_list(raw) -> List[dict]:
    """Stored sanctions (JSON) as a list of {authority, program, list, startDate,
    sourceUrl} with string values; [] when there are none or they cannot be read."""
    try:
        data = json.loads(raw or "[]") if isinstance(raw, str) else (raw or [])
    except (TypeError, ValueError):
        return []
    return [{k: str(s.get(k) or "") for k in SANCTION_KEYS}
            for s in (data if isinstance(data, list) else []) if isinstance(s, dict)]


def entity_ids_for(form: str) -> List[str]:
    """Ids of stored entities matched by a normalised name or a host."""
    c = _db()
    if c is None or not _has_table(c, "entity_aliases") or not form:
        return []
    return [r[0] for r in c.execute("SELECT DISTINCT id FROM entity_aliases WHERE alias = ? "
                                    "ORDER BY id", (form,))]


def entity_names(dataset: str) -> Dict[str, int]:
    """A dataset's stored entity names (not empty) → number of rows."""
    c = _db()
    if c is None or not _has_table(c, "imported"):
        return {}
    return dict(c.execute("SELECT entity_name, COUNT(*) FROM imported WHERE dataset = ? "
                          "AND entity_name IS NOT NULL AND entity_name <> '' "
                          "GROUP BY entity_name", (dataset,)).fetchall())


def set_entity_matches(dataset: str, found: Dict[str, Optional[str]]) -> None:
    """Record name matches on a dataset's rows: the matched id as the row's actor
    with entity_how 'name match', or no actor when the name matched nothing."""
    c = _db()
    if c is None or not found:
        return
    with c:
        c.executemany("UPDATE imported SET actor = ?, entity_how = ? "
                      "WHERE dataset = ? AND entity_name = ?",
                      [(i or "", "name match" if i else "", dataset, n) for n, i in found.items()])


def entity_count(dataset: Optional[str] = None) -> int:
    """Stored entity records (of one dataset, when given)."""
    c = _db()
    if c is None or not _has_table(c, "entities"):
        return 0
    if dataset:
        return c.execute("SELECT COUNT(*) FROM entities WHERE dataset = ?", (dataset,)).fetchone()[0]
    return c.execute("SELECT COUNT(*) FROM entities").fetchone()[0]


def mining_pools() -> List[dict]:
    """The stored mining pools (id, name, link, tags, addresses), [] when the
    list was never imported."""
    c = _db()
    if c is None or not _has_table(c, "mining_pools"):
        return []
    return [{"id": r[0], "name": r[1], "link": r[2], "tags": json.loads(r[3] or "[]"),
             "addresses": json.loads(r[4] or "[]")}
            for r in c.execute("SELECT id, name, link, tags, addresses FROM mining_pools ORDER BY id")]


def datasets() -> Dict[str, dict]:
    """Imported datasets with their licence, count and import date."""
    c = _db()
    if c is None or not _has_table(c, "datasets"):
        return {}
    return {r[0]: dict(zip(DATASET_COLS, r)) for r in
            c.execute(f"SELECT {', '.join(DATASET_COLS)} FROM datasets").fetchall()}


# ---------------------------------------------------------------- local hide list
# A wrong imported label is disputed upstream (the dataset that published it);
# until upstream fixes it, the user can hide it here. Hidden rows stay in the
# database and in `labels why`, marked, but are never shown as the label, never
# give a sanctions note and are not undone by the next `update-labels`.
ALL_DATASETS = "*"
_hidden_cache: Dict[tuple, dict] = {}


def _hkey(address: str) -> str:
    return addresses.label_key(address).lower()       # TON spellings, XRP X-addresses


def hidden() -> Dict[str, List[dict]]:
    """The hide list: address → [{dataset, reason, added}]; empty when there is none
    or the file cannot be read."""
    path = HIDDEN_PATH
    try:
        st = path.stat()
    except OSError:
        return {}
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _hidden_cache:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        out: Dict[str, List[dict]] = {}
        for addr, entries in (data.items() if isinstance(data, dict) else ()):
            good = [{"dataset": str(e.get("dataset") or ALL_DATASETS),
                     "reason": untrusted.plain(str(e.get("reason") or "")),
                     "added": str(e.get("added") or "")}
                    for e in (entries if isinstance(entries, list) else []) if isinstance(e, dict)]
            if good:
                out[_hkey(addr)] = good
        _hidden_cache.clear()
        _hidden_cache[key] = out
    return _hidden_cache[key]


def hidden_entry(address: str, dataset: str) -> Optional[dict]:
    """The hide-list entry that hides this dataset's label for the address, if any."""
    for e in hidden().get(_hkey(address), []):
        if e["dataset"] in (dataset, ALL_DATASETS):
            return e
    return None


def _write_hidden(data: Dict[str, List[dict]]) -> None:
    HIDDEN_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = HIDDEN_PATH.with_suffix(".json.part")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True) + "\n",
                   encoding="utf-8")
    tmp.replace(HIDDEN_PATH)
    _hidden_cache.clear()


def hide(address: str, dataset: str = ALL_DATASETS, reason: str = "",
         today: Optional[str] = None) -> dict:
    """Hide one dataset's label for an address (or every imported label, `*`)."""
    data = {k: list(v) for k, v in hidden().items()}
    key = _hkey(address)
    entry = {"dataset": dataset or ALL_DATASETS, "reason": untrusted.plain(reason.strip()),
             "added": today or time.strftime("%Y-%m-%d")}
    data[key] = [e for e in data.get(key, []) if e["dataset"] != entry["dataset"]] + [entry]
    _write_hidden(data)
    return entry


def unhide(address: str, dataset: Optional[str] = None) -> int:
    """Remove hide-list entries for an address (one dataset, or all); returns how many."""
    data = {k: list(v) for k, v in hidden().items()}
    key = _hkey(address)
    before = data.get(key, [])
    after = [e for e in before if dataset is not None and e["dataset"] != dataset]
    if after:
        data[key] = after
    else:
        data.pop(key, None)
    if len(after) != len(before):
        _write_hidden(data)
    return len(before) - len(after)


def imported_rows(address: str) -> List[dict]:
    """Every imported row for an address, strongest first, with its dataset's details.
    A row the user hid carries the hide-list entry in `hidden` (else None)."""
    from chainrecon import hacks
    rows: List[dict] = []
    c = _db()
    if c is not None and _has_table(c, "imported"):
        cols = ", ".join(f"i.{col}" for col in IMPORTED_COLS)
        found = c.execute(f"SELECT {cols}, d.title, d.source, d.source_kind, d.url "
                          "FROM imported i LEFT JOIN datasets d USING (dataset) WHERE i.key = ? "
                          "ORDER BY i.strength DESC, i.dataset", (address.strip().lower(),)).fetchall()
        rows = [dict(zip(IMPORTED_COLS + ("title", "source", "source_kind", "url"), r))
                for r in found]
    # the hack catalogue's law-enforcement citations: built in, no download
    # (add-incident-address-labels decision 2), also without a labels database
    built = hacks.le_rows_for(address)
    if built:
        rows = sorted(rows + built, key=lambda r: (-(r["strength"] or 0), r["dataset"]))
    for r in rows:
        r["hidden"] = hidden_entry(r["key"], r["dataset"])
    return rows


def freezes(address: str, include_hidden: bool = False) -> List[dict]:
    """Stored stablecoin freezes of an address (FREEZE_COLS), by chain and issuer.
    Facts from a dataset the user hid for this address are left out, or with
    `include_hidden` returned with the hide-list entry in `hidden`."""
    c = _db()
    if c is None or not _has_table(c, "freezes"):
        return []
    found = c.execute(f"SELECT {', '.join(FREEZE_COLS)} FROM freezes WHERE key = ? "
                      "ORDER BY chain, issuer, dataset", (address.strip().lower(),)).fetchall()
    out = []
    for r in found:
        f = dict(zip(FREEZE_COLS, r))
        f["hidden"] = hidden_entry(f["key"], f["dataset"])
        if include_hidden or not f["hidden"]:
            out.append(f)
    return out


# Lookup tiers among imported rows (design.md decision 2): official lists first,
# then sets a service publishes about itself, then every other attribution.
TIERS = {"official-list": 0, "self-published": 1}
OTHER_TIER = 2


# official lists in the order they are named (add-opensanctions decision 6):
# OFAC (either copy) first, then the UK, France, Japan, Israel, the FBI
LIST_ORDER = {"ofac-0xb10c": 0, "os-us_ofac_sdn": 0, "os-gb_fcdo_sanctions": 1,
              "os-fr_tresor_gels_avoir": 2, "os-jp_mof_sanctions": 3, "os-il_mod_crypto": 4,
              "os-us_fbi_lazarus_crypto": 5, "hacks-le": 6}


def tier(row: dict) -> int:
    """Where a label's source sits in the lookup order; lower wins."""
    return TIERS.get(row.get("source_kind") or "", OTHER_TIER)


def lookup_imported(address: str) -> Optional[dict]:
    """The label shown for an address from the imported lists: an official list
    first, then a self-published set, then the strongest other attribution (ties
    by dataset name). Among official lists a sanctions row wins over another
    official attribution (the FBI's), and one naming the listed holder over one
    that does not (add-opensanctions decision 5). Heuristic rows and rows the
    user hid are never chosen."""
    rows = [r for r in imported_rows(address) if r["kind"] != "heuristic" and not r["hidden"]]
    row = min(rows, key=lambda r: (tier(r), tier(r) == 0 and r["type"] != "sanctioned",
                                   tier(r) == 0 and not r["actor"],
                                   -(r["strength"] or 0), LIST_ORDER.get(r["dataset"], 9),
                                   r["dataset"]), default=None)
    if row is None:
        return None
    name, entity = row["name"], None
    # the address's entity (add-entity-model decision 3): the row's actor, set by
    # GraphSense or by matching a wallet-attribution name (entity_how)
    how = (row.get("entity_how") or "actor tag") if row["actor"] else ""
    if tier(row) == 0 and row["type"] == "sanctioned":
        # the official list gives the flag and, from OpenSanctions, the listed
        # holder; otherwise another dataset's sanctions tag (GraphSense
        # `aidecisions_ofac`) may give the sanctioned entity's name
        holder = stored_entity(row["actor"]) if (row["actor"] or "").startswith("os:") else None
        entity = ({"name": holder["name"], "dataset": row["dataset"]} if holder else
                  next((c for c in sanction_claims(rows) if c["name"]), None))
        if entity:
            name = f"{name}: {entity['name']}"
    source = row["source"] or row["title"] or row["dataset"]
    if row["dataset"] == "hacks-le":
        # a built-in citation: the page itself, never "downloaded"
        source = f"{row['upstream']}, {row['url']} (ChainRecon hack catalogue, checked {row['lastmod']})"
    elif row["upstream"]:
        source += f"; upstream: {row['upstream']}"
    if row["imported_at"] and row["dataset"] != "hacks-le":
        source += f", downloaded {row['imported_at']}"
    if entity and entity["dataset"] != row["dataset"]:
        source += f"; entity name from {entity['dataset']}"
    return {"name": name, "type": row["type"], "source": source,
            "source_kind": row["source_kind"] or "", "added": row["imported_at"],
            "chain": row["chain"], "dataset": row["dataset"], "upstream": row["upstream"],
            "licence": row["licence"], "confidence": row["confidence"],
            "strength": row["strength"], "kind": row["kind"], "category": row["category"],
            "actor": row["actor"] or "", "entity_how": how,
            "sanctioned_as": entity["name"] if entity else "",
            **({"url": row["url"], "incident": row["incident"]} if row["dataset"] == "hacks-le" else {})}


# the 0xB10C copy names no programme: what its entry in `sanctioned_by` says
_B10C = {"list": "OFAC SDN", "authority": "Office of Foreign Assets Control"}


def sanctioned_by(address: str) -> List[dict]:
    """Every current official list that sanctions the address (add-opensanctions
    decision 6): [{list, authority, program, dataset}], one entry per list, the
    two OFAC copies merged (dataset names both). Hidden rows are left out."""
    out: Dict[str, dict] = {}
    for r in sorted(imported_rows(address), key=lambda r: (LIST_ORDER.get(r["dataset"], 9), r["dataset"])):
        if tier(r) != 0 or r["type"] != "sanctioned" or r["hidden"] or r["kind"] == "heuristic":
            continue
        claim: dict = {}
        if r["dataset"] == "ofac-0xb10c":
            claim = dict(_B10C)
        elif r.get("sanction"):
            try:
                got = json.loads(r["sanction"])
                claim = got if isinstance(got, dict) else {}
            except (TypeError, ValueError):
                claim = {}
        name = str(claim.get("list") or r["title"] or r["dataset"])
        e = out.setdefault(name, {"list": name, "authority": "", "program": "", "datasets": []})
        e["authority"] = e["authority"] or str(claim.get("authority") or "")
        e["program"] = e["program"] or str(claim.get("program") or "")
        e["datasets"].append(r["dataset"])
    return [{"list": e["list"], "authority": e["authority"], "program": e["program"],
             "dataset": ", ".join(e["datasets"])} for e in out.values()]


def dataset_has_actor(dataset: str, actor: str) -> bool:
    """Whether a dataset has a row naming this actor (the FBI list's Lazarus holder
    for add-risk-engine decision 3); reads the `imported_actor` index."""
    c = _db()
    if c is None or not actor or not _has_table(c, "imported"):
        return False
    return c.execute("SELECT 1 FROM imported WHERE actor = ? AND dataset = ? LIMIT 1",
                     (actor, dataset)).fetchone() is not None


def sanctioned_holder(address: str) -> str:
    """The listed holder's name an OpenSanctions row gives for the address, or ''."""
    for r in imported_rows(address):
        if tier(r) == 0 and r["type"] == "sanctioned" and not r["hidden"] \
                and (r["actor"] or "").startswith("os:"):
            rec = stored_entity(r["actor"])
            if rec:
                return rec["name"]
    return ""


def sanction_claims(rows: List[dict]) -> List[dict]:
    """Sanctions tags from datasets other than an official list (design.md
    decision 12): each says only that the address *was* listed, per that dataset."""
    out = []
    for r in rows:
        if tier(r) == 0 or not r.get("sanction") or r.get("hidden"):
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
    if any(tier(r) == 0 and r["type"] == "sanctioned" and not r["hidden"] for r in rows):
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


def lookup(address: str, include_hidden: bool = False) -> Optional[dict]:
    """The downloaded exchange set (OKX) that holds an address. A set the user hid
    for it is skipped, unless `include_hidden` (then `hidden` holds the entry)."""
    c = _db()
    if c is None:
        return None
    row = c.execute("SELECT s.name, s.type, s.role, s.source, s.source_kind, s.snapshot, l.chain, "
                    "s.set_name, s.url, s.entity "
                    "FROM labels l JOIN sets s USING (set_name) WHERE l.key = ?",
                    (address.strip().lower(),)).fetchone()
    if not row:
        return None
    name, typ, role, source, kind, snapshot, chain, set_name, url, ent = row
    hid = hidden_entry(address, set_name)
    if hid and not include_hidden:
        return None
    return {"name": name, "type": typ, "role": role, "source": source,
            "source_kind": kind, "added": snapshot, "chain": chain, "dataset": set_name,
            "url": url or "", "hidden": hid, "set_entity": ent or ""}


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
        rows, validators, bad, unread = {}, 0, 0, 0
        for network, addr in _okx_rows(zip_path):
            chain = OKX_NETWORKS.get(network)
            if not chain:
                # counted, so a renamed network shows up as a jump in this number;
                # the name itself comes from the file and is not printed
                unread += 1
                continue
            addr = addresses.canonical(addr, chain)   # one spelling per account (TON, XRP)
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
                c.execute("INSERT OR REPLACE INTO sets VALUES (?,?,?,?,?,?,?,?,?,?,?)", (
                    "okx", "OKX deposit address", "exchange", "deposit",
                    f"one of the ~{len(rows) // 1000}k addresses OKX signed ('I am an OKX "
                    f"address') in its proof-of-reserves snapshot {snapshot} ({url}); most are "
                    "customer deposit addresses. Signature not verified by ChainRecon.",
                    "self-published", snapshot, url, len(rows), int(time.time()), "okex"))
        finally:
            c.close()
    finally:
        if downloaded:
            zip_path.unlink(missing_ok=True)

    _reset()
    say(f"stored {len(rows)} addresses"
        + (f", skipped {validators} ETH staking validator keys" if validators else "")
        + (f", skipped {bad} malformed" if bad else "")
        + (f", skipped {unread} on networks ChainRecon does not read" if unread else ""))
    return len(rows), snapshot
