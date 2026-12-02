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
context, with one exception (add-incident-address-labels): an address block
whose source is a law-enforcement or court source of its record gives its
addresses a built-in official-tier label (`hacks-le`) and the `hack` / `dprk`
risk categories (`le_rows`). Name links, known.json entries and blocks from
victim or vendor sources never add a label or change a risk score.
"""
import json
import re
from pathlib import Path
from typing import Dict, List, Optional

from chainrecon import addresses as addrs
from chainrecon import config

PATH = Path(__file__).parent / "labels" / "hacks.json"

# Resource limits (proposal "Caps")
MAX_RECORDS = 1_000
MAX_BYTES = 2_000_000
MAX_ROWS = 1_000        # address rows `hacks show` prints or returns

PRIMARY_KINDS = ("victim", "vendor", "law-enforcement", "court")
SOURCE_KINDS = PRIMARY_KINDS + ("research",)
VICTIM_KINDS = ("exchange", "bridge", "defi", "wallet", "custodian", "chain", "other")
# chains an address block may name: ChainRecon's chain ids
ADDRESS_CHAINS = tuple(config.CHAINS) + ("btc", "ltc", "doge", "bch", "tron", "sol", "ton")

# the fields of an address block that are not chains; `labels: false` keeps a
# law-enforcement block from labelling (add-incident-address-labels decision 1)
BLOCK_FIELDS = ("source", "role", "labels")
# source kinds whose address blocks label (add-incident-address-labels decision 1)
LABEL_KINDS = ("law-enforcement", "court")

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
            if "labels" in b and not isinstance(b["labels"], bool):
                raise CatalogueError(rid, "addresses", "a block's labels must be true or false")
            for ch, lst in b.items():
                if ch in BLOCK_FIELDS:
                    continue
                if ch not in ADDRESS_CHAINS or not isinstance(lst, list) or not lst:
                    raise CatalogueError(rid, "addresses", f"unknown chain or empty list: {ch}")
                if ch not in chains:
                    raise CatalogueError(rid, "addresses", f"chain {ch} not in the record's chains")
                for a in lst:
                    ok, why = addrs.validate(a, ch) if isinstance(a, str) else (False, "not text")
                    if ok and eip55 and a.startswith("0x"):
                        ok, why = addrs.check_eip55(a)
                    if not ok:
                        raise CatalogueError(rid, "addresses", f"{ch} {a}: {why}")
    # Two incidents may share an alias, or one alias may begin another's (Ronin
    # 2022 and a later Ronin incident): a label whose name fits both is linked
    # to neither and counted as ambiguous (decision 3).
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
    global _CACHE, _CITED, _LE
    _CACHE = None
    _CITED = None
    _LE = None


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


# ---------------------------------------------------------------- addresses (decision 3)

# what one row of `imported` must be to be linked by name
_HACK_SQL = ("SELECT key, chain, spelled, dataset, name, category, type FROM imported "
             "WHERE category LIKE '%hack%' OR category LIKE '%heist%' OR category LIKE '%exploit%'")
NO_LINK_DATASETS = {"os-us_fbi_lazarus_crypto", "hacks-le"}   # one actor, many incidents: never linked by name

_CITED: Optional[Dict[str, List[dict]]] = None


def _cited_index() -> Dict[str, List[dict]]:
    """lower-case address → cited rows: the record's address blocks and the
    known.json entries naming an incident."""
    global _CITED
    if _CITED is None:
        from chainrecon.labels import labels
        idx: Dict[str, List[dict]] = {}
        for r in catalogue():
            for b in r.get("addresses") or []:
                for ch, lst in b.items():
                    if ch in BLOCK_FIELDS:
                        continue
                    labels_ = labelling_source(r, b) is not None
                    for a in lst:
                        idx.setdefault(a.lower(), []).append(
                            {"incident": r["id"], "address": a, "chain": ch, "link": "cited",
                             "via": "catalogue", "source": b["source"], "role": b["role"], "labels": labels_})
        seed = json.loads((Path(labels.__file__).parent / "known.json").read_text(encoding="utf-8"))
        one_chain = {r["id"]: r["chains"][0] for r in catalogue() if len(r["chains"]) == 1}
        for a, v in seed.items():
            if isinstance(v, dict) and v.get("incident"):
                # EVM entries in known.json name no chain: the incident's own, when it names one
                chain = v.get("chain") or one_chain.get(v["incident"], "")
                idx.setdefault(a.lower(), []).append(
                    {"incident": v["incident"], "address": a, "chain": chain, "link": "cited",
                     "via": "known.json", "source": str(v.get("source") or ""), "role": str(v.get("name") or ""),
                     "labels": False})
        _CITED = idx
    return _CITED


# ---------------------------------------------------------------- law-enforcement labels
# (add-incident-address-labels decisions 1, 2, 4)

LE_DATASET = "hacks-le"
LE_TITLE = "Hack incidents — law-enforcement citations"
LE_LICENCE = "facts cited from a public notice (ChainRecon catalogue)"
LE_SOURCE = "ChainRecon hack catalogue (labels/hacks.json), law-enforcement and court address lists"

_LE: Optional[Dict[str, List[dict]]] = None


def labelling_source(rec: dict, block: dict) -> Optional[dict]:
    """The record's law-enforcement or court source a block cites, when the
    block labels its addresses; None for victim/vendor blocks and `labels: false`."""
    if block.get("labels") is False:
        return None
    return next((s for s in rec.get("sources") or [] if s["url"] == block["source"] and s["kind"] in LABEL_KINDS),
                None)


def dprk_by_law(rec: dict) -> bool:
    """Whether a law-enforcement or court source of the record attributes it to DPRK."""
    att = rec.get("attribution") or {}
    return (str(att.get("actor") or "").startswith("DPRK")
            and any(s["url"] == att.get("url") and s["kind"] in LABEL_KINDS for s in rec.get("sources") or []))


def short_role(role: str) -> str:
    """A block's role up to its first `;` (the rest is a curator's note)."""
    return role.split(";", 1)[0].strip()


def source_short(src: dict) -> str:
    """A source's own label: its title up to the first `:`."""
    return src["title"].split(":", 1)[0].strip() or "law enforcement"


def le_name(rec: dict, block: dict) -> str:
    return f"{rec['name']} hack ({rec['date']}) — {short_role(block['role'])}"


def le_rows() -> Dict[str, List[dict]]:
    """lower-case address → built-in `hacks-le` rows, shaped like
    `bulk.imported_rows` rows (without `hidden`), plus `incident`, `role`,
    `basis` and `dprk`. Built once from the shipped catalogue; nothing is
    downloaded or stored."""
    global _LE
    if _LE is None:
        idx: Dict[str, List[dict]] = {}
        for rec in catalogue():
            dprk = dprk_by_law(rec)
            for b in rec.get("addresses") or []:
                src = labelling_source(rec, b)
                if src is None:
                    continue
                basis = f"{source_short(src)}: {rec['name']} ({short_role(b['role'])})"
                for ch, lst in b.items():
                    if ch in BLOCK_FIELDS:
                        continue
                    for a in lst:
                        key = a.lower()
                        if any(r["incident"] == rec["id"] for r in idx.get(key, [])):
                            continue
                        idx.setdefault(key, []).append({
                            "key": key, "dataset": LE_DATASET, "chain": ch, "name": le_name(rec, b),
                            "type": "scam", "category": "hack", "upstream": src["title"], "licence": LE_LICENCE,
                            "imported_at": rec["checked"], "lastmod": rec["checked"],
                            "confidence": "authority_data", "strength": 3, "kind": "attribution", "actor": "",
                            "sanction": "", "entity_name": "", "entity_how": "", "spelled": a,
                            "title": LE_TITLE, "source": LE_SOURCE, "source_kind": "official-list",
                            "url": b["source"], "incident": rec["id"], "role": b["role"],
                            "basis": basis, "dprk": dprk})
        _LE = idx
    return _LE


def le_rows_for(address: str) -> List[dict]:
    """Copies of the `hacks-le` rows of one address (empty for most)."""
    return [dict(r) for r in le_rows().get((address or "").strip().lower(), [])]


def _forms() -> List[tuple]:
    """(normalised alias, incident id, chains) for every alias in the catalogue."""
    from chainrecon.labels import bulk
    return [(bulk.normalise(a), r["id"], set(r["chains"])) for r in catalogue() for a in r.get("names") or []]


def _is_hack(row: dict) -> bool:
    from chainrecon import risk
    return risk.label_category(row["dataset"], row.get("category") or "", row.get("type") or "") == "hack"


def name_match(row: dict, forms: Optional[List[tuple]] = None) -> tuple:
    """The incidents an imported row's name fits: ([ids], ambiguous?). A row is
    considered only when it is typed as a hack, is not from a dataset that names
    one actor for many incidents, and its chain is one of the incident's chains
    (any chain when the record names none)."""
    from chainrecon.labels import bulk
    if row["dataset"] in NO_LINK_DATASETS or not _is_hack(row):
        return [], False
    name = bulk.normalise(row.get("name") or "")
    if not name:
        return [], False
    hits = sorted({rid for form, rid, chains in (forms if forms is not None else _forms())
                   if form and name.startswith(form) and (not chains or (row.get("chain") or "") in chains)})
    if len(hits) > 1:
        return [], True
    return hits, False


def _hack_rows() -> List[dict]:
    from chainrecon.labels import bulk
    c = bulk._db()
    if c is None or not bulk._has_table(c, "imported"):
        return []
    cols = ("key", "chain", "spelled", "dataset", "name", "category", "type")
    return [dict(zip(cols, r)) for r in c.execute(_HACK_SQL).fetchall()]


def _fits(forms: List[tuple]):
    """Each imported hack row the user did not hide whose name fits at least
    one alias on that alias's chains, with the incidents it fits: (row, [ids])."""
    from chainrecon.labels import bulk
    for row in _hack_rows():
        if row["dataset"] in NO_LINK_DATASETS or not _is_hack(row):
            continue
        name = bulk.normalise(row.get("name") or "")
        if not name:
            continue
        hits = sorted({rid for form, rid, chains in forms
                       if form and name.startswith(form) and (not chains or (row.get("chain") or "") in chains)})
        if hits and not bulk.hidden_entry(row["key"], row["dataset"]):
            yield row, hits


def _cited_by_incident() -> Dict[str, List[dict]]:
    out: Dict[str, List[dict]] = {}
    seen = set()
    for rows in _cited_index().values():
        for row in rows:
            k = (row["incident"], row["address"].lower(), row["via"])
            if k not in seen:
                seen.add(k)
                out.setdefault(row["incident"], []).append(dict(row))
    return out


def _linked_row(rid: str, row: dict) -> dict:
    return {"incident": rid, "address": row.get("spelled") or row["key"], "chain": row.get("chain") or "",
            "link": "name", "via": row["dataset"], "upstream_name": row.get("name") or "",
            "category": row.get("category") or ""}


def addresses(incident_id: str) -> dict:
    """The incident's addresses: `cited` rows (catalogue blocks and known.json)
    and `linked` rows (imported hack labels whose name fits one alias of this
    incident only), plus how many hack labels fit this incident and another
    (`ambiguous`). Name links are read from the local labels database on every
    call and never stored."""
    rid = find(incident_id)["id"]
    cited = _cited_by_incident().get(rid, [])
    cited_keys = {r["address"].lower() for r in cited}
    linked, ambiguous = [], 0
    for row, hits in _fits(_forms()):
        if rid not in hits:
            continue
        if len(hits) > 1:
            ambiguous += 1
        elif row["key"].lower() not in cited_keys:
            linked.append(_linked_row(rid, row))
    linked.sort(key=lambda r: (r["chain"], r["via"], r["upstream_name"], r["address"]))
    return {"incident": rid, "cited": cited, "linked": linked, "ambiguous": ambiguous}


def counts() -> Dict[str, dict]:
    """incident id → {"cited", "linked", "ambiguous"} for every incident, in one
    read of the labels database (what `hacks list` shows)."""
    cited = _cited_by_incident()
    out = {r["id"]: {"cited": len(cited.get(r["id"], [])), "linked": 0, "ambiguous": 0} for r in catalogue()}
    keys = {rid: {x["address"].lower() for x in rows} for rid, rows in cited.items()}
    for row, hits in _fits(_forms()):
        if len(hits) > 1:
            for rid in hits:
                out[rid]["ambiguous"] += 1
        elif row["key"].lower() not in keys.get(hits[0], set()):
            out[hits[0]]["linked"] += 1
    return out


def since_ok(rec: dict, since: str) -> bool:
    """Whether the incident happened on or after SINCE (YYYY, YYYY-MM or
    YYYY-MM-DD), compared at the precision of the record's own date: a record
    dated "2024" is kept for --since 2024-06."""
    d = rec["date"]
    return d >= since[:len(d)]


def valid_date(s: str) -> bool:
    return bool(_DATE.match(s or ""))


def for_address(address: str) -> List[dict]:
    """The incidents an address belongs to, each with how it is linked: cited
    rows first, then name links from the address's own imported hack labels.
    Empty when it belongs to none."""
    from chainrecon.labels import bulk
    a = (address or "").strip()
    out = [dict(r) for r in _cited_index().get(a.lower(), [])]
    have = {r["incident"] for r in out}
    forms = _forms()
    for row in bulk.imported_rows(a):
        if row.get("hidden"):
            continue
        hits, _ = name_match(row, forms)
        for rid in hits:
            if rid not in have:
                have.add(rid)
                out.append(_linked_row(rid, row))
    return out


LABELS_NOTE = "labelled (law-enforcement source)"
CONTEXT_NOTE = ("name links, known.json citations and victim or vendor citations are context: they add no label "
                "and no risk; a law-enforcement or court citation labels the address (dataset hacks-le)")

LINK_CAVEAT = "linked by name — the upstream label's name matches the incident; not checked against a post-mortem"


def describe(row: dict) -> str:
    """One row of for_address() as the incident line of `labels why` (design
    decisions 4 and 5): the incident, its date, its id and how the address is
    tied to it. Says what a source states, never that the address is the hacker."""
    rec = find(row["incident"])
    head = f"{rec['name']}, {rec['date']} ({rec['id']})"
    if row["link"] == "cited" and row["via"] == "known.json":
        return f"{head} — cited in known.json"
    if row["link"] == "cited":
        line = f"{head} — cited in the catalogue: {row['role']}, per {row['source']}"
        return f"{line} — {LABELS_NOTE}" if row.get("labels") else line
    return f'{head} — linked by name from {row["via"]} "{row["upstream_name"]}"'


def evidence(address: str) -> List[dict]:
    """for_address() rows, each with its incident line (`line`) and the
    incident's name and date: what `labels why` and cases print."""
    out = []
    for row in for_address(address):
        rec = find(row["incident"])
        out.append(dict(row, name=rec["name"], date=rec["date"], line=describe(row)))
    return out


def summary(rec: dict) -> str:
    """What the sources state about an incident, in one line (design decision 5):
    name, date, stated loss and who attributes it to whom."""
    line = f"{rec['name']} ({rec['date']})"
    if rec.get("loss"):
        line += f": {rec['loss']['stated']}"
    att = rec.get("attribution")
    if att:
        line += f"; attributed to {att['actor']} by {att['by']}"
    return line


MAX_CASE_INCIDENTS = 50   # incidents a case lists (design decision 4)


def touched(places: List[dict], limit: int = MAX_CASE_INCIDENTS) -> dict:
    """The incidents a case touches: each incident with a cited or name-linked
    address among PLACES ({address, chain, where}: the case's addresses and the
    addresses of its step graphs), with the case addresses that tie it.

    Returns {incidents: [{id, name, date, head, ties: [{address, chain, where,
    link, via, upstream_name?, role?, source?, line}]}], more}: newest incident
    first, at most `limit`, `more` counting the rest. Offline; context only."""
    seen: Dict[str, List[dict]] = {}
    places_by_key: Dict[str, List[dict]] = {}
    for p in places:
        a = str(p.get("address") or "").strip()
        if a:
            places_by_key.setdefault(a.lower(), []).append(p)
    for key, ps in places_by_key.items():
        for row in for_address(ps[0]["address"]):
            for p in ps:
                tie = {k: v for k, v in row.items() if k not in ("incident", "category")}
                tie.update(address=p["address"], chain=p.get("chain") or row.get("chain") or "",
                           where=p.get("where") or "", line=describe(row))
                if tie not in seen.setdefault(row["incident"], []):
                    seen[row["incident"]].append(tie)
    out = []
    for rec in catalogue():            # newest first
        ties = seen.get(rec["id"])
        if ties:
            ties.sort(key=lambda t: (t["link"] != "cited", t["address"].lower(), t["where"]))
            out.append({"id": rec["id"], "name": rec["name"], "date": rec["date"],
                        "head": f"{rec['name']}, {rec['date']} ({rec['id']})", "ties": ties})
    return {"incidents": out[:limit], "more": max(0, len(out) - limit)}


CASE_NOTE = ("Incidents come from ChainRecon's curated catalogue and the local labels database. Name links, "
             "known.json citations and victim or vendor citations are context: they add no label and change no risk "
             "score. A law-enforcement or court citation also labels the address (dataset hacks-le). An address "
             "missing here may still come from a hack.")


def tie_text(t: dict) -> str:
    """How one case address is tied to an incident, as one line of text."""
    if t["link"] == "cited" and t["via"] == "known.json":
        how = "cited in known.json"
    elif t["link"] == "cited":
        how = f"cited in the catalogue: {t.get('role')}, per {t.get('source')}"
        if t.get("labels"):
            how += f" — {LABELS_NOTE}"
    else:
        how = f'linked by name from {t["via"]} "{t.get("upstream_name")}"'
    return f"{t['where']} — {how}" if t.get("where") else how


def check_known(seed: Dict[str, dict]) -> List[str]:
    """Problems with `known.json` entries that name an incident: unknown ids.
    Empty when every `incident` is in the catalogue."""
    known_ids = ids()
    return [f"{a}: unknown incident {v['incident']!r}" for a, v in seed.items()
            if isinstance(v, dict) and "incident" in v and v["incident"] not in known_ids]
