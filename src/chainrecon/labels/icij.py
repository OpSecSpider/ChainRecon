"""ICIJ Offshore Leaks names matched against entity names (add-icij-offshore-leaks).

ICIJ publishes its Offshore Leaks Database (Panama, Paradise, Pandora Papers,
Bahamas Leaks, Offshore Leaks) as one CSV archive. It holds no crypto address:
ChainRecon uses it only to say that an entity it already knows has the same name
as an offshore company, officer or intermediary — a lead to check, never a label.

Only `chainrecon update-labels --icij` contacts offshoreleaks-data.icij.org: one
GET for the public archive, conditional once a copy is stored (design decision
1). Nothing about the user, an address or an entity is sent. The archive is kept
under ~/.chainrecon/icij/ so that matching can be redone offline whenever the
entities change (decision 5). It is read as a stream, row by row; nothing is
unzipped to disk and only matched nodes are stored (decisions 2, 4).

Licence: the database is under the Open Database License (ODbL 1.0), its contents
under Creative Commons Attribution-ShareAlike; ICIJ must always be cited.
"""
import csv
import datetime as dt
import email.utils
import io
import json
import os
import re
import sqlite3
import unicodedata
import zipfile
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

import requests

from chainrecon import config, untrusted

HOST = "offshoreleaks-data.icij.org"
URL = f"https://{HOST}/offshoreleaks/csv/full-oldb.LATEST.zip"
DATASET = "icij-offshore-leaks"
LICENCE = "ODbL 1.0 (database), CC BY-SA (contents)"
CITATION = "ICIJ Offshore Leaks Database (ODbL; contents CC BY-SA)"
LICENCE_NOTE = ("ICIJ Offshore Leaks Database: the database is licensed under the Open Database "
                "License, its contents under Creative Commons Attribution-ShareAlike; always cite "
                "the International Consortium of Investigative Journalists (ICIJ)")
NODE_URL = "https://offshoreleaks.icij.org/nodes/{}"
_MB = 1024 * 1024
MAX_BYTES = 200 * _MB           # download cap (decision 1)
MEMBER_MAX = 1024 * 1024 * 1024         # uncompressed size of one member (decision 2)
FIELD_MAX = 1024 * 1024                 # one CSV field

# member → node kind, in the order matches are kept (decision 4)
MEMBERS: Dict[str, str] = {
    "nodes-entities.csv": "entity",
    "nodes-others.csv": "other",
    "nodes-intermediaries.csv": "intermediary",
    "nodes-officers.csv": "officer",
}
REQUIRED_COLS = ("node_id", "name", "sourceID")


def archive_dir() -> Path:
    return config.DATA_DIR / "icij"


def archive_path() -> Path:
    return archive_dir() / "full-oldb.zip"


def _stamp_path() -> Path:
    """The stored `Last-Modified` of the archive, sent back as `If-Modified-Since`."""
    return archive_dir() / "full-oldb.zip.last-modified"


def _ours(url: str) -> bool:
    """A URL on offshoreleaks-data.icij.org over https: the only kind followed."""
    try:
        u = urlparse(url)
    except ValueError:
        return False
    return u.scheme == "https" and u.hostname == HOST


def check_archive(path: Path) -> str:
    """Raise ValueError unless `path` is an archive ChainRecon can read: a zip with
    every node member, none above MEMBER_MAX uncompressed, each with the columns
    used. Returns the build date from `GENERATED_ON_YYYYMMDD.txt` ('' if none)."""
    try:
        with zipfile.ZipFile(path) as z:
            infos = {i.filename: i for i in z.infolist()}
            for member in MEMBERS:
                info = infos.get(member)
                if info is None:
                    raise ValueError(f"the archive has no {member}")
                if info.file_size > MEMBER_MAX:
                    raise ValueError(f"{member} is {info.file_size // _MB} MB uncompressed, "
                                     f"over the {MEMBER_MAX // _MB} MB cap")
                with z.open(info) as f:
                    first = io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace").readline()
                cols = [c.strip() for c in first.rstrip("\r\n").split(",")]
                missing = [c for c in REQUIRED_COLS if c not in cols]
                if missing:
                    raise ValueError(f"{member} has no {', '.join(missing)} column")
            for name in infos:
                m = re.fullmatch(r"GENERATED_ON_(\d{4})(\d{2})(\d{2})\.txt", name)
                if m:
                    return "-".join(m.groups())
    except zipfile.BadZipFile:
        raise ValueError("the download is not a zip archive")
    except (OSError, RuntimeError, NotImplementedError) as e:
        raise ValueError(f"the archive cannot be read: {e}")
    return ""


def stored_last_modified() -> str:
    try:
        return _stamp_path().read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return ""


def _http_date(value: str) -> str:
    """An HTTP date as YYYY-MM-DD for the report; '' when it cannot be read."""
    try:
        return email.utils.parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError, IndexError):
        return ""


def download(timeout: int = 120, limit: int = MAX_BYTES) -> Tuple[bool, str]:
    """Fetch the archive when it changed. Returns (downloaded, note): (False,
    'unchanged since …') on 304, (True, build date note) after a new copy was
    checked and stored. Raises ValueError / requests.RequestException / OSError
    on failure; the stored archive is then untouched (decision 1)."""
    archive_dir().mkdir(parents=True, exist_ok=True)
    headers = {}
    stamp = stored_last_modified()
    if stamp and archive_path().exists():
        headers["If-Modified-Since"] = stamp
    part = archive_dir() / "full-oldb.zip.part"
    try:
        with requests.get(URL, headers=headers, stream=True, timeout=timeout) as resp:
            final = getattr(resp, "url", URL) or URL
            if not _ours(final):
                raise ValueError(f"redirected away from {HOST}")
            if resp.status_code == 304:
                return False, f"unchanged since {_http_date(stamp) or stamp}"
            resp.raise_for_status()
            declared = int(resp.headers.get("Content-Length") or 0)
            if declared > limit:
                raise ValueError(f"the archive is {declared // _MB} MB, over the "
                                 f"{limit // _MB} MB cap")
            size = 0
            with open(part, "wb") as f:
                for chunk in resp.iter_content(chunk_size=1 << 20):
                    size += len(chunk)
                    if size > limit:
                        raise ValueError(f"the archive is over the {limit // _MB} MB cap")
                    f.write(chunk)
            modified = str(resp.headers.get("Last-Modified") or "")
        generated = check_archive(part)
        os.replace(part, archive_path())
        if modified and re.fullmatch(r"[A-Za-z0-9 ,:\-]{1,64}", modified):
            _stamp_path().write_text(modified, encoding="ascii")
        else:
            try:
                _stamp_path().unlink()
            except OSError:
                pass
        return True, f"archive built {generated or 'on an unknown date'}"
    finally:
        try:
            part.unlink()
        except OSError:
            pass


def generated_on() -> str:
    """Build date of the stored archive, '' when there is none."""
    if not archive_path().exists():
        return ""
    try:
        return check_archive(archive_path())
    except ValueError:
        return ""


def today() -> str:
    return dt.date.today().isoformat()


# ---------------------------------------------------------------- matching (decision 3)
# trailing legal forms dropped from organisation names; dotted forms ("S.A.",
# "B.V.") arrive as two one-letter words and are dropped as a pair
LEGAL_FORMS = frozenset(
    "ltd limited inc incorporated corp corporation co company llc llp lp plc sa ag gmbh "
    "bv nv oy ou as sarl srl spa pte pty sdn bhd kk".split())
# whole names that never match: generic words an entity may be called by
STOP_WORDS = frozenset(
    "exchange wallet bank trust capital finance crypto bitcoin coin token global".split())
MIN_CHARS = 4


def _words(name: str) -> list:
    t = unicodedata.normalize("NFKD", untrusted.plain(name))
    t = t.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", t).split()


def _usable(words: list) -> str:
    form = " ".join(words)
    if len(form.replace(" ", "")) < MIN_CHARS or form in STOP_WORDS:
        return ""
    return form


def org_form(name: str) -> str:
    """An organisation name as compared: case, accents, punctuation and spacing
    normalised, trailing legal forms dropped; '' when too short or generic."""
    w = _words(name)
    while w:
        if len(w) >= 2 and len(w[-1]) == 1 and len(w[-2]) == 1 and w[-2] + w[-1] in LEGAL_FORMS:
            w = w[:-2]
        elif w[-1] in LEGAL_FORMS:
            w = w[:-1]
        else:
            break
    return _usable(w)


def person_forms(name: str) -> set:
    """A person's name as compared: normalised, at least two words; a name written
    'LAST, FIRST' is also compared as 'FIRST LAST'. Empty when unusable."""
    out = set()
    variants = [name]
    if "," in name:
        last, first = name.split(",", 1)
        variants.append(f"{first} {last}")
    for v in variants:
        w = _words(v)
        form = _usable(w) if len(w) >= 2 else ""
        if form:
            out.add(form)
    return out


PERSON_KINDS = ("officer", "intermediary")


def entity_names(records) -> Tuple[Dict[str, list], Dict[str, list]]:
    """(organisation index, person index): normalised form → [(entity id, the
    entity's name or alias that gave it)]. A `Person` record goes only to the
    person index; every other schema only to the organisation index. Website hosts
    and URLs among the aliases are not names and are skipped."""
    orgs: Dict[str, list] = {}
    people: Dict[str, list] = {}
    for rec in records:
        eid = str(rec.get("id") or "")
        if not eid:
            continue
        names = [str(rec.get("name") or "")] + [str(a) for a in rec.get("aliases") or []]
        person = (rec.get("schema") or "") == "Person"
        for n in dict.fromkeys(x.strip() for x in names if x and x.strip()):
            if re.match(r"^https?://", n, re.I) or re.fullmatch(r"[\w-]+(\.[\w-]+)+", n):
                continue
            forms = person_forms(n) if person else {org_form(n)}
            for f in forms:
                if f:
                    idx = people if person else orgs
                    if (eid, n) not in idx.setdefault(f, []):
                        idx[f].append((eid, n))
    return orgs, people


def node_matches(name: str, kind: str, orgs: Dict[str, list], people: Dict[str, list]) -> list:
    """[(entity id, matched entity name)] for one ICIJ node, each entity once."""
    out = {}
    f = org_form(name)
    for eid, n in orgs.get(f, ()) if f else ():
        out.setdefault(eid, n)
    if kind in PERSON_KINDS:
        for pf in person_forms(name):
            for eid, n in people.get(pf, ()):
                out.setdefault(eid, n)
    return list(out.items())


def read_nodes(path: Path):
    """Every named node of the archive as (kind, row dict), member by member in
    MEMBERS order; postal addresses and relationships are never opened."""
    csv.field_size_limit(FIELD_MAX)
    with zipfile.ZipFile(path) as z:
        for member, kind in MEMBERS.items():
            with z.open(member) as f:
                for row in csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig", errors="replace")):
                    if (row.get("name") or "").strip():
                        yield kind, row


def match(path: Path, records, per_entity: int = 100) -> dict:
    """Match the archive against entity records (id, name, aliases, schema).
    Returns {"rows": {kind: n}, "matches": [row dicts], "totals": {entity id: n}}:
    at most `per_entity` matches per entity, in archive order, with the full count."""
    orgs, people = entity_names(records)
    rows = {k: 0 for k in MEMBERS.values()}
    kept, totals = [], {}
    for kind, r in read_nodes(path):
        rows[kind] += 1
        for eid, matched in node_matches(r["name"], kind, orgs, people):
            totals[eid] = totals.get(eid, 0) + 1
            if totals[eid] <= per_entity:
                kept.append({"entity_id": eid, "node_id": str(r.get("node_id") or "").strip(),
                             "kind": kind, "name": r["name"].strip(),
                             "jurisdiction": (r.get("jurisdiction_description") or "").strip(),
                             "countries": (r.get("countries") or "").strip(),
                             "leak": (r.get("sourceID") or "").strip(),
                             "valid_until": (r.get("valid_until") or "").strip(),
                             "matched_on": matched})
    return {"rows": rows, "matches": kept, "totals": totals}


# ---------------------------------------------------------------- storage (decision 4)
LEAK_COLS = ("entity_id", "node_id", "kind", "name", "jurisdiction", "countries", "leak",
             "valid_until", "matched_on")
_LEAKS_SQL = ("CREATE TABLE IF NOT EXISTS offshore_leaks (entity_id TEXT NOT NULL, "
              "node_id TEXT NOT NULL, kind TEXT, name TEXT, jurisdiction TEXT, countries TEXT, "
              "leak TEXT, valid_until TEXT, matched_on TEXT, "
              "PRIMARY KEY (entity_id, node_id)) WITHOUT ROWID")
_COUNTS_SQL = ("CREATE TABLE IF NOT EXISTS offshore_leaks_counts (entity_id TEXT PRIMARY KEY, "
               "total INTEGER) WITHOUT ROWID")
PER_ENTITY = 100
SHOW = 20


def entity_records() -> list:
    """Every entity ChainRecon knows: stored GraphSense and OpenSanctions records
    and the curated `cr:` ones, as {id, name, aliases, schema}."""
    from chainrecon.labels import bulk, labels
    out = []
    c = bulk._db()
    if c is not None and bulk._has_table(c, "entities"):
        for eid, name, aliases, schema in c.execute(
                "SELECT id, name, aliases, schema FROM entities").fetchall():
            try:
                al = [str(a) for a in json.loads(aliases or "[]")]
            except (TypeError, ValueError):
                al = []
            out.append({"id": eid, "name": name or "", "aliases": al,
                        "schema": schema or "Organization"})
    for e in labels.curated_entities().values():
        out.append({"id": e["id"], "name": e["name"], "aliases": list(e.get("aliases") or []),
                    "schema": e.get("schema") or "Organization"})
    return out


def store(result: dict, generated: str, imported_at: Optional[str] = None) -> int:
    """Replace the stored matches with `result` (from `match`) in one transaction,
    with the dataset record; returns the number of matches."""
    from chainrecon.labels import bulk
    imported_at = imported_at or today()
    rows = [tuple(bulk._clean(m.get(col) or "") for col in LEAK_COLS) for m in result["matches"]]
    total = sum(result["totals"].values())
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(bulk.DB_PATH)
    try:
        bulk._create(c)
        with c:
            c.execute(_LEAKS_SQL)
            c.execute(_COUNTS_SQL)
            c.execute("DELETE FROM offshore_leaks")
            c.execute("DELETE FROM offshore_leaks_counts")
            c.executemany(f"INSERT OR IGNORE INTO offshore_leaks VALUES "
                          f"({','.join('?' * len(LEAK_COLS))})", rows)
            c.executemany("INSERT INTO offshore_leaks_counts VALUES (?, ?)",
                          sorted(result["totals"].items()))
            meta = {"dataset": DATASET, "title": "ICIJ Offshore Leaks Database (name matches)",
                    "source": "International Consortium of Investigative Journalists (ICIJ), "
                              "offshoreleaks.icij.org",
                    "source_kind": "leak-names", "url": URL, "licence": LICENCE, "count": total,
                    "imported_at": imported_at, "version": generated}
            c.execute(f"INSERT OR REPLACE INTO datasets VALUES "
                      f"({','.join('?' * len(bulk.DATASET_COLS))})",
                      tuple(meta.get(col, "") for col in bulk.DATASET_COLS))
    finally:
        c.close()
    bulk._reset()
    return total


def drop() -> Tuple[bool, int]:
    """Delete the archive, the matches and the dataset record; contacts nothing.
    Returns (an archive was deleted, matches deleted)."""
    from chainrecon.labels import bulk
    had = False
    for p in (archive_path(), _stamp_path(), archive_dir() / "full-oldb.zip.part"):
        try:
            p.unlink()
            had = had or p == archive_path()
        except OSError:
            pass
    gone = 0
    if bulk.DB_PATH.exists():
        c = sqlite3.connect(bulk.DB_PATH)
        try:
            with c:
                if bulk._has_table(c, "offshore_leaks"):
                    gone = c.execute("DELETE FROM offshore_leaks").rowcount
                if bulk._has_table(c, "offshore_leaks_counts"):
                    c.execute("DELETE FROM offshore_leaks_counts")
                if bulk._has_table(c, "datasets"):
                    c.execute("DELETE FROM datasets WHERE dataset = ?", (DATASET,))
        finally:
            c.close()
        bulk._reset()
    return had, gone


# ---------------------------------------------------------------- update-labels (decisions 1, 5)
def _kept() -> str:
    return "kept the previous archive and matches" if archive_path().exists() \
        else "no previous archive to keep"


def refresh(fetch: bool, timeout: int = 120) -> list:
    """What `update-labels` prints about ICIJ, as (status, text) with status
    'ok', 'err' or 'note'. With `fetch` the archive is downloaded when it changed;
    without it nothing is contacted and matching is redone from the stored
    archive, if any, against the current entities."""
    out = []
    if fetch:
        try:
            _, note = download(timeout)
            out.append(("note", f"ICIJ Offshore Leaks: {note}"))
        except (requests.RequestException, ValueError, OSError) as e:
            out.append(("err", f"ICIJ Offshore Leaks: {untrusted.plain(e)}; {_kept()}"))
    if not archive_path().exists():
        return out
    try:
        generated = check_archive(archive_path())
        result = match(archive_path(), entity_records(), PER_ENTITY)
        total = store(result, generated)
    except (ValueError, OSError, csv.Error, sqlite3.Error, zipfile.BadZipFile) as e:
        out.append(("err", f"ICIJ Offshore Leaks: could not match the stored archive: "
                           f"{untrusted.plain(e)}; kept the previous matches"))
        return out
    ents = len(result["totals"])
    if fetch:
        r = result["rows"]
        out.append(("ok", f"ICIJ Offshore Leaks (archive built {generated or 'on an unknown date'}): "
                          f"read {r['entity']:,} entities, {r['other']:,} others, "
                          f"{r['intermediary']:,} intermediaries, {r['officer']:,} officers; "
                          f"{total:,} matches for {ents:,} entities"))
    else:
        out.append(("ok", f"ICIJ matches redone: {total:,} for {ents:,} entities "
                          f"(archive built {generated or 'on an unknown date'})"))
    return out


# ---------------------------------------------------------------- output (decision 6)
def node_url(node_id: str) -> str:
    """The ICIJ page of a node, built from its numeric id; '' for any other id."""
    node_id = str(node_id or "").strip()
    return NODE_URL.format(node_id) if node_id.isdigit() else ""


def leads(entity_ids, limit: int = SHOW) -> Optional[dict]:
    """The `offshoreLeaks` block of an entity: its stored matches (several ids of one
    entity, such as a curated record and the GraphSense ids it is the same as, are
    combined, each node once), or None when ICIJ was never imported."""
    from chainrecon.labels import bulk
    ds = bulk.datasets().get(DATASET)
    c = bulk._db()
    if not ds or c is None or not bulk._has_table(c, "offshore_leaks"):
        return None
    ids = [str(i) for i in dict.fromkeys(entity_ids) if i]
    marks = ",".join("?" * len(ids))
    count = 0
    if ids:
        count = c.execute(f"SELECT COALESCE(SUM(total), 0) FROM offshore_leaks_counts "
                          f"WHERE entity_id IN ({marks})", ids).fetchone()[0]
    rows = c.execute(f"SELECT {', '.join(LEAK_COLS)} FROM offshore_leaks WHERE entity_id IN ({marks}) "
                     f"ORDER BY CASE kind WHEN 'entity' THEN 0 WHEN 'other' THEN 1 "
                     f"WHEN 'intermediary' THEN 2 ELSE 3 END, CAST(node_id AS INTEGER), node_id",
                     ids).fetchall() if ids else []
    matches, seen = [], set()
    for r in rows:
        m = dict(zip(LEAK_COLS, r))
        if m["node_id"] in seen:
            count -= 1          # one node matched by two ids of the same entity
            continue
        seen.add(m["node_id"])
        if len(matches) < limit:
            matches.append({"nodeId": m["node_id"], "name": m["name"], "kind": m["kind"],
                            "jurisdiction": m["jurisdiction"], "countries": m["countries"],
                            "leak": m["leak"], "validUntil": m["valid_until"],
                            "matchedOn": m["matched_on"], "url": node_url(m["node_id"])})
    return {"count": max(count, len(seen)), "shown": len(matches), "matches": matches,
            "source": CITATION, "licence": LICENCE, "generated": ds.get("version") or "",
            "note": "same name only, not a finding"}


def count_for(entity_ids) -> int:
    """How many ICIJ nodes share a name with the entity (0 when none or never imported)."""
    got = leads(entity_ids, limit=0)
    return got["count"] if got else 0
