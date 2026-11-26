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
    ids = [x for x in rec.get("same_as") or [] if x]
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
