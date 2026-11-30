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
import os
import re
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
