"""Auditing the label database.

A label is a claim about who controls an address. Acted on, it can get someone's
withdrawal frozen — so each one has to be checkable rather than asserted. This
module validates the whole database:

  * the address is well-formed and its checksum passes;
  * the claim carries a **source** that a reader can go and verify;
  * nothing is silently duplicated or contradicted.

Run it with `chainrecon labels audit`. Unsourced labels are reported, not
hidden: the honest position is to show which claims are evidenced and which are
inherited.
"""
import json
from pathlib import Path
from typing import Dict, List, Optional

from chainrecon import addresses

_HERE = Path(__file__).parent

# how strongly a source supports the claim
SOURCE_RANK = {
    "self-published": 3,   # the exchange or service publishes the address itself
    "official-list": 3,    # a government or regulator list, e.g. OFAC SDN
    "explorer-tag": 2,     # a block explorer's own label
    "research": 2,         # a named report or researcher, cited
    "community": 1,        # crowd-sourced database
    "": 0,                 # no source recorded
}


def _chain_of(address: str) -> str:
    a = address.strip()
    if a.startswith("0x"):
        return "eth"
    if a.startswith(("bc1", "1", "3")):
        return "btc"
    if a.startswith("T") and len(a) == 34:
        return "tron"
    if len(a) == 48 or ":" in a:
        return "ton"
    return "sol"


def audit() -> Dict:
    """Check every label: format, checksum, and whether a source is recorded."""
    path = _HERE / "known.json"
    raw = json.loads(path.read_text(encoding="utf-8"))

    problems: List[dict] = []
    unsourced: List[dict] = []
    ok = 0
    by_type: Dict[str, int] = {}
    by_source: Dict[str, int] = {}

    for addr, meta in raw.items():
        if not isinstance(meta, dict):
            problems.append({"address": addr, "issue": "malformed entry"})
            continue
        chain = meta.get("chain") or _chain_of(addr)
        valid, why = addresses.validate(addr, chain)
        if not valid:
            problems.append({"address": addr, "name": meta.get("name", ""),
                             "chain": chain, "issue": why})
            continue
        ok += 1
        by_type[meta.get("type", "?")] = by_type.get(meta.get("type", "?"), 0) + 1
        src = meta.get("source", "")
        kind = meta.get("source_kind", "")
        by_source[kind or "none"] = by_source.get(kind or "none", 0) + 1
        if not src:
            unsourced.append({"address": addr, "name": meta.get("name", ""),
                              "type": meta.get("type", "")})

    return {
        "total": len(raw),
        "valid": ok,
        "problems": problems,
        "unsourced": unsourced,
        "by_type": by_type,
        "by_source": by_source,
        "sourced_share": (len(raw) - len(unsourced)) / len(raw) if raw else 0.0,
        "path": str(path),
    }


_KNOWN_CACHE: Dict[tuple, dict] = {}


def _known() -> dict:
    """known.json, parsed once per version of the file (a case file asks for every node)."""
    path = _HERE / "known.json"
    st = path.stat()
    key = (str(path), st.st_mtime_ns, st.st_size)
    if key not in _KNOWN_CACHE:
        _KNOWN_CACHE.clear()
        _KNOWN_CACHE[key] = json.loads(path.read_text(encoding="utf-8"))
    return _KNOWN_CACHE[key]


def evidence(address: str) -> Dict:
    """Why do we claim this address is what we say it is?"""
    raw = _known()
    # Tron/Solana keys keep their case (it carries the checksum), but callers
    # often pass addresses already lower-cased by the label layer.
    meta = raw.get(address) or {k.lower(): v for k, v in raw.items()}.get(address.lower())
    raw_meta = meta
    from chainrecon.labels import bulk, labels
    if not meta:
        # imported lists and large downloaded sets (OKX, …), in the order lookup uses
        meta = labels.attribution(address)
    # another dataset's sanctions tag for an address the current official list
    # does not carry: shown, but it never sets the type (design.md decision 12)
    sanctions = bulk.sanctions_notes(address)
    sources = _sources(address, known=raw_meta, shown=meta)
    if not meta:
        return {"address": address, "known": False, "sanctions": sanctions,
                "sources": sources}
    strength = meta.get("strength")
    return {
        "address": address, "known": True,
        "name": meta.get("name", ""), "type": meta.get("type", ""),
        "source": meta.get("source", ""),
        "source_kind": meta.get("source_kind", ""),
        "strength": strength if strength is not None
        else SOURCE_RANK.get(meta.get("source_kind", ""), 0),
        "added": meta.get("added", ""),
        "sanctions": sanctions,
        "sources": sources,
    }


NO_UPSTREAM = "no upstream source cited"


def _sources(address: str, known: Optional[dict], shown: Optional[dict]) -> List[dict]:
    """Every source that knows the address, with its provenance (design.md §2,
    decision 2): the curated entry, each imported row (heuristic ones too, marked
    as such) and a downloaded exchange set. `shown` marks the one whose label is
    shown; the others are listed, not ranked away."""
    from chainrecon.labels import bulk
    out: List[dict] = []
    if known:
        kind = known.get("source_kind", "")
        out.append({"dataset": "known.json", "name": known.get("name", ""),
                    "type": known.get("type", ""), "category": "",
                    "upstream": known.get("source", ""), "licence": "",
                    "imported_at": known.get("added", ""), "lastmod": "", "confidence": "",
                    "strength": known.get("strength", SOURCE_RANK.get(kind, 0)),
                    "kind": "attribution", "source_kind": kind, "actor": "",
                    "shown": shown is known})
    shown_ds = (shown or {}).get("dataset") if shown is not known else None
    for r in bulk.imported_rows(address):
        out.append({"dataset": r["dataset"], "name": r["name"] or "", "type": r["type"] or "",
                    "category": r["category"] or "", "upstream": r["upstream"] or "",
                    "licence": r["licence"] or "", "imported_at": r["imported_at"] or "",
                    "lastmod": r["lastmod"] or "", "confidence": r["confidence"] or "",
                    "strength": r["strength"] or 0, "kind": r["kind"] or "attribution",
                    "source_kind": r["source_kind"] or "", "actor": r["actor"] or "",
                    "shown": r["dataset"] == shown_ds and r["kind"] != "heuristic"})
    held = bulk.lookup(address)
    if held:
        out.append({"dataset": held.get("dataset", ""), "name": held.get("name", ""),
                    "type": held.get("type", ""), "category": held.get("role", ""),
                    "upstream": " ".join(x for x in (held.get("source", ""),
                                                      f"({held['url']})" if held.get("url") else "")
                                          if x), "licence": "",
                    "imported_at": held.get("added", ""), "lastmod": "", "confidence": "",
                    "strength": SOURCE_RANK.get(held.get("source_kind", ""), 0),
                    "kind": "attribution", "source_kind": held.get("source_kind", ""),
                    "actor": "", "shown": held.get("dataset") == shown_ds})
    return out


WEAK = "weak source"


def is_weak(strength, kind: str = "attribution") -> bool:
    """A strength-1 attribution (community list, explorer label cloud, `medium`
    confidence): shown, but marked weak wherever it appears (design.md decision 3)."""
    return strength == 1 and kind != "heuristic"


def provenance(address: str) -> Dict:
    """The label a report shows for an address and where it comes from (task 3.3).

    `evidence()` plus what a case file or an evidence pack needs: the label that
    `labels.lookup()` shows even when it is a partial match or a cached explorer
    tag (`match`), the shown source's provenance (`shown_source`), `weak` for a
    strength-1 label and `note`, one line naming dataset, upstream, licence,
    dates and strength. Heuristic rows stay in `sources`, never shown."""
    from chainrecon.labels import labels
    e = evidence(address)
    if e["known"]:
        e["match"] = "exact"
    else:
        hit = labels.lookup(address)      # truncated-address match or explorer tag
        if hit:
            kind = hit.get("source_kind", "")
            e.update(known=True, name=hit.get("name", ""), type=hit.get("type", ""),
                     source=hit.get("source", ""), source_kind=kind,
                     strength=SOURCE_RANK.get(kind, 0), added="",
                     match="partial" if hit.get("partial") else "explorer-tag")
    shown = next((r for r in e.get("sources") or [] if r["shown"]), None)
    e["shown_source"] = shown
    e["weak"] = bool(e["known"] and is_weak(e.get("strength")))
    e["note"] = describe(e) if e["known"] else ""
    return e


def describe(e: Dict) -> str:
    """One line: where the shown label comes from (plain text; the caller escapes)."""
    s = e.get("shown_source")
    parts: List[str] = []
    if s:
        parts.append(f"dataset {s['dataset']}")
        parts.append(f"upstream {s['upstream']}" if s["upstream"] else NO_UPSTREAM)
        parts.append(f"licence {s['licence']}" if s["licence"] else "licence not recorded")
        dates = f"imported {s['imported_at'] or '—'}"
        if s["lastmod"]:
            dates += f", upstream date {s['lastmod']}"
        parts.append(dates)
        if s["confidence"]:
            parts.append(f"confidence {s['confidence']}")
    else:
        if e.get("match") == "partial":
            parts.append("partial (truncated-address) match")
        parts.append(f"source {e['source']}" if e.get("source") else "no source recorded")
        if e.get("added"):
            parts.append(f"added {e['added']}")
    kind = e.get("source_kind") or (s or {}).get("source_kind") or ""
    parts.append(f"strength {e.get('strength', 0)}/3" + (f" ({kind})" if kind else ""))
    if e.get("weak"):
        parts.append(WEAK)
    others = [r["dataset"] for r in e.get("sources") or [] if not r["shown"] and r["kind"] != "heuristic"]
    if others:
        parts.append("also listed by " + ", ".join(dict.fromkeys(others)))
    return "; ".join(parts)
