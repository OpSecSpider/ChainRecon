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
import re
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
    disputed: List[dict] = []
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
        if meta.get("disputed"):
            from chainrecon.labels import labels
            disputed.append({"address": addr, "name": meta.get("name", ""),
                             "type": meta.get("type", ""), **labels.disputed_info(meta)})

    # curated entity records with a risk flag (add-risk-engine decision 3); a flag
    # without a source gives no category and is listed so it gets one
    from chainrecon.labels import labels as _labels
    flagged = [{"id": e["id"], "name": e["name"], "risk": e["risk"], "risk_source": e["risk_source"]}
               for e in _labels.curated_entities().values() if e.get("risk")]
    return {
        "total": len(raw),
        "valid": ok,
        "risk_flagged": [f for f in flagged if f["risk_source"].strip()],
        "risk_unsourced": [f for f in flagged if not f["risk_source"].strip()],
        "problems": problems,
        "unsourced": unsourced,
        "disputed": disputed,
        "by_type": by_type,
        "by_source": by_source,
        "sourced_share": (len(raw) - len(unsourced)) / len(raw) if raw else 0.0,
        "path": str(path),
    }


def evidence(address: str) -> Dict:
    """Why do we claim this address is what we say it is?"""
    from chainrecon.labels import bulk, labels
    # the curated entry as loaded by the label layer (keys lower-cased, TON canonical)
    raw_meta = labels.known_entry(address)
    # imported lists and large downloaded sets (OKX, …), in the order lookup uses
    meta = raw_meta or labels.attribution(address)
    # another dataset's sanctions tag for an address the current official list
    # does not carry: shown, but it never sets the type (design.md decision 12)
    sanctions = bulk.sanctions_notes(address)
    # stablecoin blacklists: facts beside the label, never the label
    freezes = stored_freezes(address)
    sources = _sources(address, known=raw_meta, shown=meta)
    disagree = entities_disagree(sources)
    # add-hacks-catalogue decision 4: incidents the address is cited for or
    # linked to by name; context beside the label, never a label or a risk
    from chainrecon import hacks
    incidents = hacks.evidence(address)
    if not meta:
        return {"address": address, "known": False, "sanctions": sanctions, "incidents": incidents,
                "sanctioned_by": [], "sanctioned_as": "", "sanctions_line": "",
                "freezes": freezes, "sources": sources, "entity": None,
                "entity_withheld": False, "entities_disagree": disagree}
    # a disputed curated label: shown as disputed, type unknown (decision 14)
    meta = labels.as_disputed(meta)
    shown_label = labels.with_sanctions(address, meta) or {}
    strength = meta.get("strength")
    return {
        "address": address, "known": True,
        "disputed": meta.get("disputed"), "claimed_type": meta.get("claimed_type", ""),
        "name": meta.get("name", ""), "type": meta.get("type", ""),
        "source": meta.get("source", ""),
        "source_kind": meta.get("source_kind", ""),
        "strength": strength if strength is not None
        else SOURCE_RANK.get(meta.get("source_kind", ""), 0),
        "added": meta.get("added", ""),
        "sanctions": sanctions,
        "freezes": freezes,
        "incidents": incidents,
        "sources": sources,
        # add-entity-model decision 3: the entity of the shown label's own source
        "entity": entity_detail((labels.attribution(address) or {}).get("entity")),
        "entity_withheld": bool(meta.get("disputed") is not None and raw_meta
                                and raw_meta.get("entity")),
        "entities_disagree": disagree,
        # add-opensanctions decision 6: every current list and the listed party
        "sanctioned_by": shown_label.get("sanctioned_by") or [],
        "sanctioned_as": shown_label.get("sanctioned_as") or "",
        "sanctions_line": labels.sanctions_line(shown_label),
    }


def entity_detail(ref: Optional[dict]) -> Optional[dict]:
    """An entity reference {id, name, how} with its record: categories,
    jurisdictions, website, aliases, same_as, source, lastmod, dataset. A
    reference to an id with no record keeps `missing`."""
    from chainrecon.labels import labels
    if not ref:
        return None
    out = dict(ref)
    rec = None if ref.get("missing") else labels.entity(ref["id"])
    if rec:
        out.update({k: rec.get(k) for k in ("categories", "jurisdictions", "website", "aliases",
                                             "same_as", "source", "lastmod", "dataset")})
    return out


def entities_disagree(sources: List[dict]) -> List[dict]:
    """The entities named by the sources (hidden ones left out) when they are not
    all the same: [{id, name, datasets}]; empty when they agree or name one."""
    named: Dict[str, dict] = {}
    for r in sources:
        ref = r.get("entity")
        if ref and not r.get("hidden"):
            e = named.setdefault(ref["id"], {"id": ref["id"], "name": ref["name"], "datasets": []})
            e["datasets"].append(r["dataset"])
    return list(named.values()) if len(named) > 1 else []


def stored_freezes(address: str) -> List[dict]:
    """The stablecoin-blacklist facts stored for an address, each with its
    snapshot wording (`text`); facts from a hidden dataset carry `hidden`."""
    from chainrecon import freeze
    from chainrecon.labels import bulk
    out = []
    for f in bulk.freezes(address, include_hidden=True):
        out.append({k: f.get(k) for k in ("issuer", "token", "chain", "dataset", "as_of",
                                          "imported_at", "upstream", "hidden")}
                   | {"text": freeze.describe_stored(f)})
    return out


NO_UPSTREAM = "no upstream source cited"


def _sources(address: str, known: Optional[dict], shown: Optional[dict]) -> List[dict]:
    """Every source that knows the address, with its provenance (design.md §2,
    decision 2): the curated entry, each imported row (heuristic ones too, marked
    as such) and a downloaded exchange set. `shown` marks the one whose label is
    shown; the others are listed, not ranked away."""
    from chainrecon.labels import bulk, labels
    out: List[dict] = []
    if known:
        kind = known.get("source_kind", "")
        out.append({"dataset": "known.json", "name": known.get("name", ""),
                    "type": known.get("type", ""), "category": "",
                    "upstream": known.get("source", ""), "licence": "",
                    "imported_at": known.get("added", ""), "lastmod": "", "confidence": "",
                    "strength": known.get("strength", SOURCE_RANK.get(kind, 0)),
                    "kind": "attribution", "source_kind": kind, "actor": "",
                    "hidden": None, "disputed": labels.disputed_info(known),
                    "entity": labels.entity_ref(known.get("entity"), "curated"),
                    "entity_name": "", "shown": shown is known})
    shown_ds = (shown or {}).get("dataset") if shown is not known else None
    stored = bulk.datasets()
    for r in bulk.imported_rows(address):
        out.append({"dataset": r["dataset"], "name": r["name"] or "", "type": r["type"] or "",
                    "category": r["category"] or "", "upstream": r["upstream"] or "",
                    "licence": r["licence"] or "", "imported_at": r["imported_at"] or "",
                    "lastmod": r["lastmod"] or "", "confidence": r["confidence"] or "",
                    "strength": r["strength"] or 0, "kind": r["kind"] or "attribution",
                    "source_kind": r["source_kind"] or "", "actor": r["actor"] or "",
                    "hidden": r["hidden"], "disputed": None,
                    "entity": labels.entity_ref(r["actor"], (r.get("entity_how") or "actor tag")
                                                if r["actor"] else ""),
                    "entity_name": r.get("entity_name") or "",
                    # add-opensanctions 2.2: an official list's claim and its version
                    "sanction": official_claim(r),
                    "version": (stored.get(r["dataset"]) or {}).get("version") or "",
                    "shown": (r["dataset"] == shown_ds and r["kind"] != "heuristic"
                              and not r["hidden"])})
    held = bulk.lookup(address, include_hidden=True)
    if held:
        out.append({"dataset": held.get("dataset", ""), "name": held.get("name", ""),
                    "type": held.get("type", ""), "category": held.get("role", ""),
                    "upstream": " ".join(x for x in (held.get("source", ""),
                                                      f"({held['url']})" if held.get("url") else "")
                                          if x), "licence": "",
                    "imported_at": held.get("added", ""), "lastmod": "", "confidence": "",
                    "strength": SOURCE_RANK.get(held.get("source_kind", ""), 0),
                    "kind": "attribution", "source_kind": held.get("source_kind", ""),
                    "actor": "", "hidden": held.get("hidden"), "disputed": None,
                    "entity": labels.entity_ref(held.get("set_entity"), "set"),
                    "entity_name": "",
                    "shown": held.get("dataset") == shown_ds and not held.get("hidden")})
    return out


def official_claim(row: dict) -> Optional[dict]:
    """An official list's sanction claim on a row: {list, authority, program,
    startDate, sourceUrl}, the URL kept only when it is http(s); None for rows of
    other datasets (their claims are sanctions notes, design.md decision 12)."""
    from chainrecon.labels import bulk
    if bulk.tier(row) != 0 or not row.get("sanction"):
        return None
    try:
        got = json.loads(row["sanction"])
    except (TypeError, ValueError):
        return None
    if not isinstance(got, dict):
        return None
    out = {k: str(got.get(k) or "") for k in ("list", "authority", "program", "startDate", "sourceUrl")}
    if not re.match(r"^https?://", out["sourceUrl"], re.I):
        out["sourceUrl"] = ""
    return out


def describe_hidden(entry: dict) -> str:
    """'hidden on this machine since 2026-11-19: reason' — plain text."""
    text = "hidden on this machine"
    if entry.get("added"):
        text += f" since {entry['added']}"
    if entry.get("reason"):
        text += f": {entry['reason']}"
    return text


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
    e["risk_categories"] = labels.risk_categories(address)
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
        if s.get("version"):
            dates += f", OpenSanctions version {s['version']}"
        elif s["lastmod"]:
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
    if e.get("disputed") is not None:
        from chainrecon.labels import labels
        parts.append(labels.describe_dispute(e["disputed"])
                     + f"; recorded as {e.get('claimed_type') or 'unknown'}, not used for risk until reviewed")
    if e.get("risk_categories"):
        from chainrecon import risk as _risk
        parts.append("risk categories: " + _risk.categories_text(e["risk_categories"]))
    srcs = e.get("sources") or []
    others = [r["dataset"] for r in srcs
              if not r["shown"] and r["kind"] != "heuristic" and not r.get("hidden")]
    if others:
        parts.append("also listed by " + ", ".join(dict.fromkeys(others)))
    hidden = [r["dataset"] for r in srcs if r.get("hidden")]
    if hidden:
        parts.append("hidden on this machine: " + ", ".join(dict.fromkeys(hidden)))
    if e.get("sanctions_line"):
        parts.append(e["sanctions_line"])
    parts += opensanctions_citations(srcs)
    return "; ".join(parts)


def opensanctions_citations(sources: List[dict]) -> List[str]:
    """'OpenSanctions (CC BY-NC 4.0), source: <publisher>' once per publisher whose
    list gives a non-hidden row (add-opensanctions: the licence asks for attribution)."""
    pubs = [r["upstream"] for r in sources
            if r["dataset"].startswith("os-") and r["kind"] != "heuristic" and not r.get("hidden")]
    return [f"OpenSanctions (CC BY-NC 4.0), source: {p}" for p in dict.fromkeys(pubs) if p]
