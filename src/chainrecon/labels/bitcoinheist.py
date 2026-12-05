"""BitcoinHeist ransomware addresses (add-bitcoinheist-and-mining-pools).

BitcoinHeist (Akcora et al., "BitcoinHeist: Topological Data Analysis for
Ransomware Detection on the Bitcoin Blockchain"; UCI Machine Learning Repository
dataset 526, DOI 10.24432/C5BG8V, CC BY 4.0) is one CSV of 2.9 million daily
address rows from 2009 to 2018. A row's `label` is `white` or a ransomware family
prefixed with the study it comes from: Montreal, Princeton or Padua. Only the
ransomware rows are kept, one label per address.

The data is frozen and UCI sends no `Last-Modified` or `ETag`, so it is
downloaded only on `chainrecon update-labels --bitcoinheist` (design decision 1):
one GET for the public zip to a `.part` file, read as a stream, then deleted.
Nothing about the user or an address is sent.

The three studies seeded their lists from reports and grew them by co-spending
clustering, which can pull in addresses that are not the operators': the labels
are weak (strength 1), as Ransomwhere's are (decision 2).
"""
import csv
import datetime as dt
import io
import zipfile
from pathlib import Path
from typing import Dict, List, Tuple
from urllib.parse import urlparse

import requests

from chainrecon import addresses, config

HOST = "archive.ics.uci.edu"
URL = f"https://{HOST}/static/public/526/bitcoinheistransomwareaddressdataset.zip"
DATASET = "bitcoinheist"
MEMBER = "BitcoinHeistData.csv"
HEADER = ["address", "year", "day", "length", "weight", "count", "looped", "neighbors",
          "income", "label"]
LICENCE = "CC BY 4.0"
CITATION = ("Akcora, Li, Gel, Kantarcioglu: BitcoinHeist: Topological Data Analysis for "
            "Ransomware Detection on the Bitcoin Blockchain; UCI Machine Learning Repository, "
            "dataset 526, DOI 10.24432/C5BG8V")
TITLE = "BitcoinHeist — ransomware addresses from the Montreal, Princeton and Padua studies (BTC, weak)"
SOURCE = ("ransomware addresses from the Montreal, Princeton and Padua studies collected in "
          "BitcoinHeist (Akcora et al.; UCI dataset 526, DOI 10.24432/C5BG8V); seed addresses "
          "expanded by clustering in those studies; seen 2009–2018")
_MB = 1024 * 1024
MAX_BYTES = 300 * _MB                   # download cap (decision 1)
MEMBER_MAX = 1024 * _MB                 # uncompressed size of the CSV
MAX_ADDRESSES = 100_000                 # 20,849 on 2026-11-29 (decision 2)
STUDIES = {"montreal": "Montreal", "princeton": "Princeton", "padua": "Padua"}


def part_path() -> Path:
    return config.DATA_DIR / "bitcoinheist.zip.part"


def _ours(url: str) -> bool:
    try:
        u = urlparse(url)
    except ValueError:
        return False
    return u.scheme == "https" and u.hostname == HOST


def split_label(label: str) -> Tuple[str, str]:
    """`paduaCryptoWall` → ('CryptoWall', 'Padua'); a label without a known
    study prefix is kept verbatim with study 'unknown'."""
    low = label.lower()
    for prefix, study in STUDIES.items():
        if low.startswith(prefix) and len(label) > len(prefix):
            return label[len(prefix):], study
    return label, "unknown"


def _date(year: str, day: str) -> str:
    """Year and day of the year → ISO date; '' when they do not make one."""
    try:
        return (dt.date(int(year), 1, 1) + dt.timedelta(days=int(day) - 1)).isoformat()
    except (ValueError, OverflowError):
        return ""


def rows_from_zip(path: Path, today: str, cap: int = MAX_ADDRESSES) -> Tuple[List[dict], str]:
    """The ransomware rows of a BitcoinHeist zip → (imported rows, note).
    Raises ValueError when the file is not the dataset ChainRecon checked."""
    try:
        with zipfile.ZipFile(path) as z:
            info = next((i for i in z.infolist() if i.filename == MEMBER), None)
            if info is None:
                raise ValueError(f"the archive has no {MEMBER}")
            if info.file_size > MEMBER_MAX:
                raise ValueError(f"{MEMBER} is {info.file_size // _MB} MB uncompressed, "
                                 f"over the {MEMBER_MAX // _MB} MB cap")
            with z.open(info) as raw:
                reader = csv.reader(io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace"))
                head = [c.strip() for c in next(reader, [])]
                if head != HEADER:
                    raise ValueError(f"{MEMBER} has unexpected columns {head[:12]}")
                found: Dict[str, dict] = {}
                invalid = 0
                for r in reader:
                    if len(r) != len(HEADER):
                        invalid += 1
                        continue
                    label = r[9].strip()
                    if not label or label.lower() == "white":
                        continue
                    addr = r[0].strip()
                    key = addr.lower()
                    g = found.get(key)
                    if g is None:
                        if not addresses.validate(addr, "btc")[0]:
                            invalid += 1
                            continue
                        if len(found) >= cap:
                            raise ValueError(f"more than {cap} ransomware addresses; "
                                             "not the dataset ChainRecon checked")
                        g = found[key] = {"labels": set(), "last": "", "spelled": addr}
                    g["labels"].add(label)
                    g["last"] = max(g["last"], _date(r[1], r[2]))
    except zipfile.BadZipFile:
        raise ValueError("the download is not a zip archive")
    except (OSError, RuntimeError, NotImplementedError, csv.Error) as e:
        raise ValueError(f"the archive cannot be read: {e}")
    rows = []
    for key, g in found.items():
        parts = sorted({split_label(lab) for lab in g["labels"]})
        family = ", ".join(dict.fromkeys(f for f, _ in parts))
        studies = ", ".join(dict.fromkeys(s for _, s in parts))
        # the dataset's spelling: the store keys by lower case and keeps this one to show
        rows.append({"key": g["spelled"], "chain": "btc", "name": f"Ransomware: {family}", "type": "scam",
                     "category": f"ransomware: {family}",
                     "upstream": f"BitcoinHeist ({studies} study)", "licence": LICENCE,
                     "imported_at": today, "lastmod": g["last"], "confidence": "",
                     "strength": 1, "kind": "attribution", "actor": ""})
    note = f"skipped {invalid} rows that are not valid Bitcoin addresses" if invalid else ""
    return rows, note


def download(timeout: int = 120, limit: int = MAX_BYTES) -> Path:
    """Fetch the zip to the `.part` file and return its path. Raises ValueError,
    requests.RequestException or OSError; the caller deletes the file."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    part = part_path()
    with requests.get(URL, stream=True, timeout=timeout) as resp:
        if not _ours(getattr(resp, "url", URL) or URL):
            raise ValueError(f"redirected away from {HOST}")
        resp.raise_for_status()
        declared = int(resp.headers.get("Content-Length") or 0)
        if declared > limit:
            raise ValueError(f"the archive is {declared // _MB} MB, over the {limit // _MB} MB cap")
        size = 0
        with open(part, "wb") as f:
            for chunk in resp.iter_content(chunk_size=1 << 20):
                size += len(chunk)
                if size > limit:
                    raise ValueError(f"the archive is over the {limit // _MB} MB cap")
                f.write(chunk)
    return part


def meta(today: str) -> dict:
    return {"dataset": DATASET, "title": TITLE, "source": SOURCE, "source_kind": "research",
            "url": URL, "licence": LICENCE, "imported_at": today}


def import_dataset(timeout: int = 120) -> Tuple[int, str]:
    """Download, read and store the dataset → (addresses stored, note). Any
    failure raises and leaves the previous dataset in place; the downloaded
    file is deleted in every case (decision 1)."""
    from chainrecon.labels import bulk
    today = dt.date.today().isoformat()
    try:
        path = download(timeout=timeout)
        rows, note = rows_from_zip(path, today)
    finally:
        try:
            part_path().unlink()
        except OSError:
            pass
    if not rows:
        raise ValueError("no ransomware rows in the archive")
    return bulk.replace_dataset(meta(today), rows), note


def drop() -> int:
    """Remove the dataset; returns how many addresses it held."""
    from chainrecon.labels import bulk
    return bulk.drop_dataset(DATASET)
