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
import datetime as dt
import email.utils
import io
import os
import re
import zipfile
from pathlib import Path
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

import requests

from chainrecon import config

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
