"""Custodial mixers: the curated catalogue and its seeds (add-custodial-mixers).

A catalogue mixer is a curated entity record in `labels/entities.json` with a
`mixer` block (decision 1). Its seeds are the addresses a cited source attributes
to it (decision 2):

* list seeds: rows of the official sanctions lists imported on this machine whose
  holder (`actor`) is one of the record's `same_as` ids. They are read here at run
  time and never copied into the repository.
* document seeds: `known.json` entries of type `mixer` naming the record as their
  entity, with `source_kind` `court` or `government`.

Nothing here fetches; growing a seeded cluster is `cluster.grow(..., seeds=...)`.
"""
import re
from typing import Dict, List, Optional

from chainrecon.labels import bulk, labels

DOCUMENT_KINDS = ("court", "government")
NO_LIST_HINT = "no list seeds: run update-labels --opensanctions"
SPELLING_HINT = ("the sanctions lists were imported before ChainRecon kept an address's spelling; "
                 "run update-labels --opensanctions again to grow from these seeds")


def catalogue() -> List[dict]:
    """The curated records that are custodial mixers, in file order."""
    return [dict(r) for r in labels.curated_entities().values() if r.get("mixer")]


def _forms(rec: dict) -> set:
    out = {bulk.normalise(rec["id"].split(":", 1)[1]), bulk.normalise(rec["name"]), rec["id"].lower()}
    if rec.get("website"):
        out |= {bulk.normalise(rec["website"]), bulk.normalise(rec["website"].split(".")[0])}
    return {f for f in out if f}


def find(name: str) -> dict:
    """The catalogue mixer NAME names (id, name or website, any case, with or
    without punctuation). Raises LookupError naming the catalogue otherwise."""
    q = (name or "").strip()
    forms = {q.lower(), bulk.normalise(q)} - {""}
    for rec in catalogue():
        if forms & _forms(rec):
            return rec
    raise LookupError(f"unknown mixer {q!r}; the catalogue has " + ", ".join(r["name"] for r in catalogue()))


def _official_lists() -> List[str]:
    return sorted(n for n, d in bulk.datasets().items() if d.get("source_kind") == "official-list")


def _sanction_basis(raw: str) -> str:
    import json
    try:
        s = json.loads(raw or "{}")
    except ValueError:
        return ""
    if not isinstance(s, dict):
        return ""
    return " · ".join(str(s[k]) for k in ("list", "program") if s.get(k))


def seeds(rec: dict) -> Dict[str, object]:
    """{seeds: [{address, key, chain, kind, source, basis, spelling_lost}], notes: [str]}.

    `address` is the spelling to query an explorer with; when an imported row was
    stored before spellings were kept, `address` is the lower-cased key and
    `spelling_lost` is true (such a seed cannot be read, decision 2)."""
    chains = set((rec.get("mixer") or {}).get("chains") or [])
    out: List[dict] = []
    notes: List[str] = []
    seen = set()
    lists = _official_lists()
    # only sanctions-list holders (`os:` ids) name addresses on official lists; a
    # GraphSense actor id in same_as names the entity, never a seed
    ids = [x for x in rec.get("same_as") or [] if x.startswith("os:")]
    if ids:
        if not lists:
            notes.append(NO_LIST_HINT)
        else:
            c = bulk._db()
            rows = []
            if c is not None:
                marks = ",".join("?" * len(ids))
                dmarks = ",".join("?" * len(lists))
                rows = c.execute(
                    f"SELECT i.key, i.chain, i.dataset, i.sanction, i.spelled, d.title, d.imported_at "
                    f"FROM imported i JOIN datasets d USING (dataset) "
                    f"WHERE i.actor IN ({marks}) AND i.dataset IN ({dmarks}) AND i.kind <> 'heuristic' "
                    f"ORDER BY i.chain, i.key, i.dataset", ids + lists).fetchall()
            by_key: Dict[str, dict] = {}
            for key, chain, dataset, sanction, spelled, title, imported_at in rows:
                if chains and chain not in chains:
                    continue
                s = by_key.get(key)
                basis = (_sanction_basis(sanction) or title or dataset) + \
                    (f", downloaded {str(imported_at)[:10]}" if imported_at else "")
                if s is None:
                    s = by_key[key] = {"address": spelled or key, "key": key, "chain": chain, "kind": "list",
                                       "source": dataset, "basis": basis,
                                       "spelling_lost": not spelled and _case_sensitive(key)}
                else:
                    if spelled and s["spelling_lost"]:
                        s["address"], s["spelling_lost"] = spelled, False
                    if dataset not in s["source"].split(", "):
                        s["source"] += f", {dataset}"
            for s in by_key.values():
                seen.add(s["key"])
                out.append(s)
            if not by_key:
                notes.append("no list seeds: the imported sanctions lists name no address of this holder")
            elif any(s["spelling_lost"] for s in by_key.values()):
                notes.append(SPELLING_HINT)
    labels._load()
    from chainrecon.labels import entities as _entities
    for key, v in sorted(labels._KNOWN.items()):
        if (not isinstance(v, dict) or v.get("type") != "mixer" or labels.disputed_info(v)
                or v.get("source_kind") not in DOCUMENT_KINDS or key in seen):
            continue
        r = labels.entity(v.get("entity") or "")
        if not r or r["id"] != rec["id"]:
            continue
        chain = v.get("chain") or ""
        if chains and chain not in chains:
            continue
        seen.add(key)
        out.append({"address": _entities._original(key), "key": key, "chain": chain, "kind": "document",
                    "source": "known.json", "basis": str(v.get("source") or ""), "spelling_lost": False})
    if not out:
        checked = (rec.get("mixer") or {}).get("checked") or []
        notes.append("no published addresses found" + (f" (checked: {'; '.join(checked)})" if checked else ""))
    return {"seeds": out, "notes": notes}


def _case_sensitive(key: str) -> bool:
    """A lower-cased key of a chain that spells addresses with case (base58)."""
    return not re.match(r"^(0x|bc1|tb1|ltc1)", key) and bool(re.search(r"[a-z]", key))


def mixer_of(address: str) -> Optional[dict]:
    """The catalogue mixer an address is a seed of: its shown label's entity is the
    mixer's record (an official-list holder or a cited known.json entry). Local only."""
    hit = labels.lookup(address)
    ent = (hit or {}).get("entity")
    if not isinstance(ent, dict) or not ent.get("id") or ent.get("missing"):
        return None
    rec = labels.entity(ent["id"])
    return dict(rec) if rec and rec.get("mixer") else None


def name_of(entity_id: Optional[str]) -> str:
    rec = labels.entity(entity_id or "") if entity_id else None
    return rec["name"] if rec else (entity_id or "")


DEFAULT_MAX_ADDRESSES = 2_000      # a mixer is a service: the address cap is the bound (decision 4)


def grow(rec: dict, max_reads: Optional[int] = None, max_addresses: Optional[int] = None,
         fresh: Optional[bool] = None, progress=None) -> Dict[str, object]:
    """Grow (or, offline, show) the mixer's seeded cluster on each of its chains.

    {mixer: {id, name, mixer}, seeds, notes, clusters: {chain: cluster JSON or None}}.
    Caps are checked before anything is read; seeds whose spelling was lost are
    listed but not read."""
    from chainrecon import chains as _chains, cluster
    ma = DEFAULT_MAX_ADDRESSES if max_addresses is None else max_addresses
    wanted = list((rec.get("mixer") or {}).get("chains") or ["btc"])
    caps = {c: cluster.check_caps(c, ma, max_reads) for c in wanted}      # raises before any read
    sd = seeds(rec)
    out: Dict[str, object] = {"mixer": {"id": rec["id"], "name": rec["name"], "mixer": rec.get("mixer")},
                              "seeds": sd["seeds"], "notes": list(sd["notes"]), "clusters": {}}
    for chain in wanted:
        readable = [s for s in sd["seeds"] if s["chain"] == chain and not s["spelling_lost"]]
        stored = store_id = None
        from chainrecon import store
        store_id = store.cluster_seeded(chain, cluster.METHOD, rec["id"])
        if _chains.OFFLINE or not readable:
            stored = cluster.result(store.cluster_load(store_id), offline=_chains.OFFLINE) \
                if store_id is not None else None
            out["clusters"][chain] = stored
            continue
        out["clusters"][chain] = cluster.grow(readable[0]["address"], chain, caps[chain]["max_addresses"],
                                              caps[chain]["max_reads"], fresh, progress,
                                              seeds=readable, seed_entity=rec["id"])
    return out


LEAD_CHAINS = ("btc", "ltc", "doge", "bch")
METHOD = "mixer-cluster"


def _seed_words(source: str) -> str:
    s = source or ""
    if "ofac" in s:
        return "an OFAC-listed address"
    if s.startswith("os-"):
        return "a sanctions-listed address"
    if "known.json" in s:
        return "an address printed in a court or government document"
    return "a published address"


def lead(address: str, chain: Optional[str] = None) -> Optional[dict]:
    """The `mixer-cluster` lead for a member of a mixer's stored seeded cluster that
    is not itself a seed (decision 7), or None. Reads the store only."""
    import json
    from chainrecon import heuristics, store
    for ch in ([chain] if chain else LEAD_CHAINS):
        if ch not in LEAD_CHAINS:
            continue
        m = store.cluster_member(ch, "common-input", (address or "").strip())
        if not m or not m.get("seed_entity"):
            continue
        try:
            seeds_ = json.loads(m.get("seeds") or "[]")
        except ValueError:
            seeds_ = []
        if (m.get("distance") or 0) == 0 or any(s.get("address") == address for s in seeds_):
            return None                       # a seed: its own label speaks for it
        sources = sorted({x for s in seeds_ for x in str(s.get("source") or "").split(", ") if x})
        out = {"address": address, "chain": ch, "entity": m["seed_entity"], "name": name_of(m["seed_entity"]),
               "distance": m["distance"], "via_tx": m.get("via_tx") or "", "confidence": m.get("confidence") or "",
               "cluster_id": m["cluster_id"], "complete": bool(m.get("complete")),
               "seed_source": ", ".join(sources)}
        return heuristics.mark(out, METHOD)
    return None


def lead_line(ld: dict) -> str:
    """'probably a Blender.io wallet (heuristic: mixer-cluster, medium, 2 hops from an
    OFAC-listed address via <tx>)' — plain text; the caller escapes."""
    hops = ld.get("distance") or 0
    via = f" via {ld['via_tx']}" if ld.get("via_tx") else ""
    conf = f", {ld['confidence']}" if ld.get("confidence") else ""
    return (f"probably a {ld['name']} wallet (heuristic: {METHOD}{conf}, {hops} hop{'s' if hops != 1 else ''} "
            f"from {_seed_words(ld.get('seed_source') or '')}{via})")
