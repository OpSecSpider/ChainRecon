"""Looking up an entity and the addresses known for it (add-entity-model decision 7).

`chainrecon labels entity QUERY` and `GET /api/entity` print what this module
returns. Everything is read from the shipped JSON (known.json, entities.json) and
`bulk_labels.sqlite`; nothing is fetched, so `--offline` changes nothing.

The JSON uses FollowTheMoney property names (`name`, `alias`, `jurisdiction`,
`website`) with the record's FtM `schema` (`Organization`, or `Person`/`Company`
for an OpenSanctions holder) and its `sanctions`, and lists addresses as
`CryptoWallet`-like objects (`publicKey`).
"""
import json
import re
from typing import Dict, Iterator, List, Optional, Tuple

from chainrecon import addresses, chains
from chainrecon.labels import bulk, icij, labels

LIMIT_DEFAULT, LIMIT_MAX = 50, 1000
CANDIDATES_MAX = 20


def find(query: str) -> List[dict]:
    """Entity records a query names: by id (also a curated `same_as` or a GraphSense
    alias id), else by a normalised name, alias or website host. One record when the
    query is unambiguous; several candidates otherwise; [] when none."""
    query = (query or "").strip()
    if not query:
        return []
    rec = labels.entity(query)
    if rec:
        return [rec]
    forms = {bulk.normalise(query)}
    host = bulk.host(query) if "." in query else ""
    if host:
        forms |= {host, bulk.normalise(host)}
    forms.discard("")
    ids = set()
    for f in forms:
        ids.update(bulk.entity_ids_for(f))
    ids.update(k for k, fs in labels._curated_forms().items() if fs & forms)
    found: Dict[str, dict] = {}
    for i in sorted(ids):
        r = labels.entity(i)
        if r:
            found.setdefault(r["id"], r)
    return sorted(found.values(), key=lambda r: (r["name"].lower(), r["id"]))


def _ids(rec: dict) -> List[str]:
    """Every id the entity's addresses may carry: its own, the GraphSense ids it is
    the same as, and the alias ids GraphSense lists for it."""
    out = [rec["id"]] + list(rec.get("same_as") or [])
    for g in rec.get("same_as") or []:
        stored = bulk.stored_entity(g)
        if stored:
            out += stored.get("aliases") or []
    out += rec.get("aliases") or []
    return list(dict.fromkeys(x for x in out if x))


_ORIGINAL: Dict[str, str] = {}


def _original(key: str) -> str:
    """A curated key as written in known.json: lookups lower-case keys, but
    base58 addresses (Bitcoin legacy, Tron, Solana, TON) are case-sensitive."""
    if not _ORIGINAL:
        try:
            raw = json.loads((labels._HERE / "known.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        for k, v in raw.items():
            if isinstance(v, dict) and v.get("chain") in ("ton", "xrp"):
                k = addresses.canonical(k, v["chain"])
            _ORIGINAL[k.lower()] = k
    return _ORIGINAL.get(key, key)


def case_lost(key: str) -> bool:
    """An imported key stored lower-case whose chain spells addresses with case
    (anything but EVM hex and bech32): shown as stored, marked."""
    return not re.match(r"^(0x|bc1|tb1|ltc1)", key) and key == key.lower() and bool(re.search(r"[a-z]", key))


def _chain_ok(key: str, chain: str, want: Optional[str]) -> bool:
    if not want:
        return True
    if chain:
        return chain == want
    # a curated EVM key without a chain is one label for every EVM chain
    return key.startswith("0x") and want in chains.EVM_CHAINS


def _known(rec: dict, want: Optional[str]) -> List[Tuple[str, str, dict]]:
    """(key, chain, entry) of curated labels naming the entity."""
    labels._load()
    out = []
    for key, v in labels._KNOWN.items():
        if not v.get("entity") or labels.disputed_info(v):
            continue
        r = labels.entity(v["entity"])
        if r and r["id"] == rec["id"]:
            chain = v.get("chain") or ("eth" if key.startswith("0x") else "")
            if _chain_ok(key, v.get("chain") or "", want):
                out.append((key, chain, v))
    return sorted(out, key=lambda t: (t[1], t[0]))


def _sql_rows(ids: List[str], want: Optional[str]) -> Iterator[Tuple[str, str, str]]:
    """(key, chain, dataset) from exchange sets, then imported attribution rows,
    in source order; streamed, not loaded whole."""
    c = bulk._db()
    if c is None or not ids:
        return
    marks = ",".join("?" * len(ids))
    chain_sql, chain_arg = ("AND l.chain = ?", [want]) if want else ("", [])
    yield from c.execute(f"SELECT l.key, l.chain, l.set_name FROM labels l JOIN sets s "
                         f"USING (set_name) WHERE s.entity IN ({marks}) {chain_sql} "
                         "ORDER BY l.chain, l.key", ids + chain_arg)
    chain_sql = "AND chain = ?" if want else ""
    yield from c.execute(f"SELECT key, chain, dataset FROM imported WHERE actor IN ({marks}) "
                         f"AND kind <> 'heuristic' {chain_sql} "
                         "ORDER BY strength DESC, chain, key, dataset", ids + chain_arg)


def _counts(ids: List[str], known: List[tuple], want: Optional[str]) -> dict:
    """Addresses per chain and per source, and the distinct total, counted in SQL
    (rows the user hid are left out)."""
    by_chain: Dict[str, int] = {}
    by_source: Dict[str, int] = {}
    seen = set()
    for key, chain, _ in known:
        seen.add(key)
        by_chain[chain] = by_chain.get(chain, 0) + 1
        by_source["known.json"] = by_source.get("known.json", 0) + 1
    hidden = bulk.hidden()
    c = bulk._db()
    if c is not None and ids:
        marks = ",".join("?" * len(ids))
        chain_sql, arg = ("AND l.chain = ?", [want]) if want else ("", [])
        c.execute("CREATE TEMP TABLE IF NOT EXISTS entity_keys (key TEXT PRIMARY KEY)")
        c.execute("DELETE FROM entity_keys")
        c.executemany("INSERT OR IGNORE INTO entity_keys VALUES (?)", [(k,) for k in seen])
        parts = [(f"SELECT l.key AS key, l.chain AS chain, l.set_name AS ds FROM labels l "
                  f"JOIN sets s USING (set_name) WHERE s.entity IN ({marks}) {chain_sql}",
                  ids + arg),
                 (f"SELECT key AS key, chain AS chain, dataset AS ds FROM imported "
                  f"WHERE actor IN ({marks}) AND kind <> 'heuristic' "
                  f"{'AND chain = ?' if want else ''}", ids + arg)]
        for sql, args in parts:
            for ds, n in c.execute(f"SELECT ds, COUNT(*) FROM ({sql}) GROUP BY ds", args):
                by_source[ds] = by_source.get(ds, 0) + n
        union = f"{parts[0][0]} UNION {parts[1][0]}"
        args = parts[0][1] + parts[1][1]
        # one address once, whichever sources hold it; curated keys counted above
        for chain, n in c.execute(
                f"SELECT chain, COUNT(DISTINCT key) FROM ({union}) "
                "WHERE key NOT IN (SELECT key FROM entity_keys) GROUP BY chain", args):
            by_chain[chain or "?"] = by_chain.get(chain or "?", 0) + n
        # the hide list is small: subtract the rows it hides
        for key, entries in hidden.items():
            for ds, chain in c.execute(f"SELECT ds, chain FROM ({union}) WHERE key = ?",
                                       args + [key]):
                if any(e["dataset"] in (ds, bulk.ALL_DATASETS) for e in entries):
                    by_source[ds] = by_source.get(ds, 1) - 1
                    by_chain[chain or "?"] = by_chain.get(chain or "?", 1) - 1
        # the temp-table writes opened a transaction on the shared connection; end
        # it, or its read lock keeps the next import in this process from writing
        c.commit()
    by_chain = {k: v for k, v in sorted(by_chain.items()) if v > 0}
    by_source = {k: v for k, v in sorted(by_source.items()) if v > 0}
    return {"by_chain": by_chain, "by_source": by_source, "total": sum(by_chain.values())}


def describe(query: str, chain: Optional[str] = None, limit: int = LIMIT_DEFAULT) -> Optional[dict]:
    """What `labels entity --json` prints: the entity and its addresses, or
    {"candidates": [...], "more": N} for an ambiguous query, or None."""
    if not 1 <= int(limit) <= LIMIT_MAX:
        raise ValueError(f"limit must be 1–{LIMIT_MAX}")
    if chain and chain not in chains.ALL_CHAINS:
        raise ValueError(f"unknown chain '{chain}'")
    recs = find(query)
    if not recs:
        return None
    if len(recs) > 1:
        return {"candidates": [{"id": r["id"], "name": r["name"]} for r in recs[:CANDIDATES_MAX]],
                "more": max(0, len(recs) - CANDIDATES_MAX)}
    rec = recs[0]
    ids = _ids(rec)
    known = _known(rec, chain)
    counts = _counts(ids, known, chain)
    listed, seen = [], set()

    def add(key: str, chain_of: str, curated: bool = False):
        if key in seen or len(listed) >= limit:
            return
        seen.add(key)
        shown = labels.lookup(key) or {}
        ent = shown.get("entity") or {}
        spelled = _original(key) if curated or labels.known_entry(key) else key
        listed.append({"publicKey": spelled, "chain": chain_of or "",
                       "case_lost": case_lost(spelled),
                       "label": shown.get("name", ""), "source": shown.get("dataset")
                       or ("known.json" if labels.known_entry(key) else ""),
                       "how": ent.get("how", "") if ent.get("id") == rec["id"] else "",
                       "entity": ent.get("id", "")})

    for key, chain_of, _ in known:
        add(key, chain_of, curated=True)
    if len(listed) < limit:
        for key, chain_of, ds in _sql_rows(ids, chain):
            if len(listed) >= limit:
                break
            if key not in seen and not bulk.hidden_entry(key, ds):
                add(key, chain_of)
    # FtM schema of the record: Organization for GraphSense and curated records,
    # the stored schema (Person, Company…) for a sanctions-list holder (add-opensanctions)
    return {"schema": rec.get("schema") or "Organization", "id": rec["id"], "name": rec["name"],
            "alias": list(rec.get("aliases") or []),
            "jurisdiction": list(rec.get("jurisdictions") or []),
            "website": rec.get("website") or "", "categories": list(rec.get("categories") or []),
            "same_as": list(rec.get("same_as") or []), "source": rec.get("source") or "",
            "topics": list(rec.get("topics") or []),
            # a source URL is given only when it is http(s) (add-opensanctions)
            "sanctions": [dict(s, sourceUrl=s.get("sourceUrl") if re.match(
                r"^https?://", s.get("sourceUrl") or "", re.I) else "")
                for s in rec.get("sanctions") or []],
            "lastmod": rec.get("lastmod") or "", "dataset": rec.get("dataset") or "",
            # add-icij-offshore-leaks: same-name ICIJ nodes, leads only; null if never imported
            "offshoreLeaks": icij.leads([rec["id"]] + list(rec.get("same_as") or [])),
            "counts": counts, "addresses": listed, "shown": len(listed),
            "total": counts["total"], "capped": counts["total"] > len(listed)}
