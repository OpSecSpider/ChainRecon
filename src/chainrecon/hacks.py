"""Hack incidents: the curated catalogue (add-hacks-catalogue, phase-4 item 4.15).

`labels/hacks.json` ships one record per incident — date, victim, loss as a
named source states it, how it happened in our own words, who attributes it,
and the sources (design.md decision 2). Records are written for ChainRecon from
law-enforcement notices, court documents and victim or vendor statements; no
third-party hacks list is downloaded or copied (decision 1).

An address belongs to an incident when it is cited: listed in the record's
`addresses` blocks (copied from the cited document; bech32/base58 checksums
checked at load, EIP-55 capitalisation by selftest) or
a `known.json` entry carrying `"incident": "<id>"` (decision 3). An incident is
context. It never adds a label, changes a label's type or changes a risk score.
"""
import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from chainrecon import addresses

PATH = Path(__file__).parent / "labels" / "hacks.json"

# Resource limits (proposal "Caps")
MAX_RECORDS = 1_000
MAX_BYTES = 2_000_000

PRIMARY_KINDS = ("victim", "vendor", "law-enforcement", "court")
SOURCE_KINDS = PRIMARY_KINDS + ("research",)
VICTIM_KINDS = ("exchange", "bridge", "defi", "wallet", "custodian", "chain", "other")
# chains an address block may name: ChainRecon's chain ids
ADDRESS_CHAINS = ("eth", "bsc", "polygon", "arbitrum", "optimism", "base", "btc", "ltc", "doge", "tron", "sol", "ton")

_ID = re.compile(r"^[a-z0-9]+(?:[.-][a-z0-9]+)*-(?:19|20)\d\d(?:-\d+)?$")
_DATE = re.compile(r"^(?:19|20)\d\d(?:-(?:0[1-9]|1[0-2])(?:-(?:0[1-9]|[12]\d|3[01]))?)?$")
_CHECKED = re.compile(r"^20\d\d-\d\d-\d\d$")

_CACHE: Optional[List[dict]] = None


class CatalogueError(ValueError):
    """The catalogue file breaks a rule; the message names the record and the field."""

    def __init__(self, rec_id: str, field: str, why: str):
        super().__init__(f"hacks.json: record {rec_id or '?'}: {field}: {why}")
        self.rec_id, self.field = rec_id, field


def _url(v) -> bool:
    return isinstance(v, str) and v.startswith("https://") and " " not in v


def _text(v) -> bool:
    return isinstance(v, str) and bool(v.strip())


def validate(records, curated_ids=None, eip55: bool = False) -> List[dict]:
    """Check every rule of decision 2 and return the records. Raises
    CatalogueError naming the first record and field that break one.
    `curated_ids`: the `cr:` entity ids that exist (default: entities.json).
    `eip55`: also verify the capitalisation checksum of mixed-case 0x
    addresses (pure-Python Keccak, about 0.25 s for the shipped file: selftest
    runs it, an ordinary load does not)."""
    if not isinstance(records, list):
        raise CatalogueError("", "file", "not a JSON list")
    if len(records) > MAX_RECORDS:
        raise CatalogueError("", "file", f"{len(records)} records, more than {MAX_RECORDS:,}")
    if curated_ids is None:
        from chainrecon.labels import labels
        curated_ids = set(labels.curated_entities())
    seen, aliases = set(), {}
    for r in records:
        rid = r.get("id") if isinstance(r, dict) else None
        if not isinstance(r, dict):
            raise CatalogueError("", "record", "not an object")
        if not isinstance(rid, str) or not _ID.match(rid):
            raise CatalogueError(str(rid or ""), "id", "must be a lower-case slug ending in the year, e.g. bybit-2025")
        if rid in seen:
            raise CatalogueError(rid, "id", "duplicate")
        seen.add(rid)
        for f in ("name", "how"):
            if not _text(r.get(f)):
                raise CatalogueError(rid, f, "required text")
        if not isinstance(r.get("date"), str) or not _DATE.match(r["date"]):
            raise CatalogueError(rid, "date", "must be YYYY, YYYY-MM or YYYY-MM-DD")
        if r["date"][:4] not in rid:
            raise CatalogueError(rid, "date", "year differs from the id's year")
        if "date_note" in r and not _text(r["date_note"]):
            raise CatalogueError(rid, "date_note", "empty")
        if not isinstance(r.get("checked"), str) or not _CHECKED.match(r["checked"]):
            raise CatalogueError(rid, "checked", "must be YYYY-MM-DD")
        chains = r.get("chains")
        if not isinstance(chains, list) or not all(_text(c) for c in chains):
            raise CatalogueError(rid, "chains", "must be a list of chain ids")
        v = r.get("victim")
        if not isinstance(v, dict) or not _text(v.get("name")) or v.get("kind") not in VICTIM_KINDS:
            raise CatalogueError(rid, "victim", f"needs a name and a kind ({', '.join(VICTIM_KINDS)})")
        ent = v.get("entity")
        if ent is not None:
            if not _text(ent):
                raise CatalogueError(rid, "victim.entity", "empty")
            if ent.startswith("cr:") and ent not in curated_ids:
                raise CatalogueError(rid, "victim.entity", f"unknown curated entity {ent}")
        srcs = r.get("sources")
        if not isinstance(srcs, list) or not srcs:
            raise CatalogueError(rid, "sources", "at least one source")
        for s in srcs:
            if not isinstance(s, dict) or not _text(s.get("title")) or not _url(s.get("url")) \
                    or s.get("kind") not in SOURCE_KINDS:
                raise CatalogueError(rid, "sources", f"each needs a title, an https url and a kind ({', '.join(SOURCE_KINDS)})")
        if not any(s["kind"] in PRIMARY_KINDS for s in srcs):
            raise CatalogueError(rid, "sources", f"none of kind {', '.join(PRIMARY_KINDS)}")
        loss = r.get("loss")
        if loss is not None:
            if not isinstance(loss, dict) or not _text(loss.get("stated")) or not _url(loss.get("source")):
                raise CatalogueError(rid, "loss", "needs what the source states and its url")
            if "usd" in loss and (not isinstance(loss["usd"], (int, float)) or isinstance(loss["usd"], bool)
                                  or loss["usd"] <= 0):
                raise CatalogueError(rid, "loss.usd", "must be a positive number")
        att = r.get("attribution")
        if att is not None and (not isinstance(att, dict) or not _text(att.get("actor")) or not _text(att.get("by"))
                                or not _url(att.get("url"))):
            raise CatalogueError(rid, "attribution", "needs the actor, who attributes it and the url")
        for a in r.get("names") or []:
            if not _text(a) or a != a.strip().lower() or len(a.split()) < 2:
                raise CatalogueError(rid, "names", f"alias {a!r} must be lower case and at least two words")
            aliases[a] = rid
        if "names" in r and not isinstance(r["names"], list):
            raise CatalogueError(rid, "names", "must be a list")
        if "case" in r and not _text(r["case"]):
            raise CatalogueError(rid, "case", "empty")
        blocks = r.get("addresses") or []
        if not isinstance(blocks, list):
            raise CatalogueError(rid, "addresses", "must be a list of blocks")
        for b in blocks:
            if not isinstance(b, dict) or not _url(b.get("source")) or not _text(b.get("role")):
                raise CatalogueError(rid, "addresses", "each block needs its source url and role")
            for ch, lst in b.items():
                if ch in ("source", "role"):
                    continue
                if ch not in ADDRESS_CHAINS or not isinstance(lst, list) or not lst:
                    raise CatalogueError(rid, "addresses", f"unknown chain or empty list: {ch}")
                if ch not in chains:
                    raise CatalogueError(rid, "addresses", f"chain {ch} not in the record's chains")
                for a in lst:
                    ok, why = addresses.validate(a, ch) if isinstance(a, str) else (False, "not text")
                    if ok and eip55 and a.startswith("0x"):
                        ok, why = addresses.check_eip55(a)
                    if not ok:
                        raise CatalogueError(rid, "addresses", f"{ch} {a}: {why}")
    # no alias may be a prefix of another incident's alias (decision 3)
    for a, rid in aliases.items():
        for b, other in aliases.items():
            if other != rid and (b == a or b.startswith(a)):
                raise CatalogueError(rid, "names", f"alias {a!r} is a prefix of {other}'s {b!r}")
    return records


def catalogue() -> List[dict]:
    """The shipped incidents, newest first; loaded and validated once."""
    global _CACHE
    if _CACHE is None:
        raw = PATH.read_bytes()
        if len(raw) > MAX_BYTES:
            raise CatalogueError("", "file", f"{len(raw):,} bytes, more than {MAX_BYTES:,}")
        recs = validate(json.loads(raw.decode("utf-8")))
        _CACHE = sorted(recs, key=lambda r: r["date"], reverse=True)
    return _CACHE


def _reset() -> None:
    global _CACHE
    _CACHE = None


def ids() -> set:
    return {r["id"] for r in catalogue()}


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def find(name: str) -> dict:
    """The incident NAME names: its id, or its name or victim in any case and
    spelling, when that picks one. Raises LookupError otherwise."""
    q = (name or "").strip().lower()
    recs = catalogue()
    for r in recs:
        if r["id"] == q:
            return r
    n = _norm(q)
    hits = [r for r in recs if n and n in (_norm(r["name"]), _norm(r["victim"]["name"]), _norm(r["id"]))]
    if len(hits) == 1:
        return hits[0]
    if len(hits) > 1:
        raise LookupError(f"{name!r} matches {', '.join(r['id'] for r in hits)}: give the id")
    raise LookupError(f"no incident {name!r} in the catalogue; `chainrecon hacks list` shows them")


def check_known(seed: Dict[str, dict]) -> List[str]:
    """Problems with `known.json` entries that name an incident: unknown ids.
    Empty when every `incident` is in the catalogue."""
    known_ids = ids()
    return [f"{a}: unknown incident {v['incident']!r}" for a, v in seed.items()
            if isinstance(v, dict) and "incident" in v and v["incident"] not in known_ids]
