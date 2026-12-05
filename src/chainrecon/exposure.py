"""In/out flows and direct exposure of one address (add-panel-overview-flows).

Overview's Profile card counts what came in and went out; the counterparties ring
groups the same rows by who the other side is. Both read the rows `/api/profile`
already read (native, newest first) and token rows already in the store; nothing
here fetches. Direct exposure only: the counterparties the address transacted
with, as the outer ring of Chainalysis Reactor's exposure wheel. Following an
unlabelled counterparty to the next labelled one (indirect exposure) is not done.
"""
from typing import Dict, Iterable, List, Optional

from chainrecon import chains, heuristics, prices
from chainrecon.labels import labels as _labels

# ring categories, in the order a counterparty is judged and the legend lists them
CATEGORIES = ("sanctioned", "scam", "mixer", "exchange", "bridge", "mining",
              "service", "unknown", "none")
CATEGORY_TEXT = {
    "sanctioned": "Sanctioned", "scam": "Scam / hack", "mixer": "Mixer",
    "exchange": "Exchange", "bridge": "Bridge / swap", "mining": "Mining (block rewards)",
    "service": "Other service", "unknown": "Unlabelled",
    "none": "No counterparty (DEX trade, fee, staking…)",
}
# label types and risk categories behind each ring category (decision 4)
SANCTION_RISK = {"sanctions", "dprk", "terrorism"}
SCAM_RISK = {"scam", "hack", "ransomware", "darknet"}
TYPE_CATEGORY = {"sanctioned": "sanctioned", "scam": "scam", "mixer": "mixer",
                 "exchange": "exchange", "bridge": "bridge", "dex": "bridge"}
TOP = 10                  # counterparties listed per group
TOKENS = 10               # tokens listed in flows
CLUSTER_SCAN = 5000       # members of one stored cluster checked for a label
CLUSTER_METHOD = "common-input"


def category_of(address: str, hit: Optional[dict] = None) -> str:
    """The ring category of a labelled or unlabelled counterparty (decision 4)."""
    if not address:
        return "none"
    if hit is None:
        hit = _labels.lookup(address)
    if hit and hit.get("sanctioned_by"):
        return "sanctioned"
    cats = {c.get("category") for c in _labels.risk_categories(address, hit)}
    if cats & SANCTION_RISK:
        return "sanctioned"
    typ = hit["type"] if hit else "unknown"
    if typ in TYPE_CATEGORY and TYPE_CATEGORY[typ] in ("sanctioned", "scam"):
        return TYPE_CATEGORY[typ]
    if cats & SCAM_RISK:
        return "scam"
    if typ == "unknown":
        return "service" if hit else "unknown"
    return TYPE_CATEGORY.get(typ, "service")


def _rows(rows: Iterable[Dict], address: str, chain: str, asset: Optional[dict] = None) -> List[Dict]:
    """Annotated rows with noise marked, as the step listing judges them."""
    from chainrecon import steptrace
    return steptrace.classify(steptrace.annotate(rows, address, chain), chain, asset)


def _is_self(r: Dict, me: str, chain: str) -> bool:
    return (heuristics.is_payment(r) and r.get("kind") != "coinjoin"
            and chains.norm_addr(r.get("from") or "", chain) == me
            and chains.norm_addr(r.get("to") or "", chain) == me)


# noise left out of totals: no value moved to or from the owner. Dust is real money,
# however small (Axelar payouts of 0.001 XRP are dust too): kept and counted.
FAKE = ("fake_token", "lookalike")


def _split(rows: List[Dict], me: str, chain: str):
    """(kept rows, counts by reason): CoinJoin rounds, self-transfers and fakes left out;
    dust kept and counted."""
    kept, out = [], {"coinjoin": 0, "self": 0, "fake": 0, "dust": 0, "dust_in": 0, "dust_out": 0}
    for r in rows:
        if r.get("kind") == "coinjoin":
            out["coinjoin"] += 1
        elif _is_self(r, me, chain):
            out["self"] += 1
        elif r.get("noise") in FAKE:
            out["fake"] += 1
        else:
            if r.get("noise") == "dust":
                out["dust"] += 1
                out["dust_" + (r.get("direction") or "in")] += 1
            kept.append(r)
    return kept, out


def _side() -> Dict:
    return {"count": 0, "value": 0.0, "usd": None}


def flows(address: str, chain: str, rows: Iterable[Dict], token_rows: Optional[Iterable[Dict]] = None,
          price: Optional[float] = None, token_price: Optional[Dict[str, Optional[float]]] = None,
          limit: int = 1000, cut: Optional[dict] = None) -> Dict:
    """Incoming and outgoing native transfers (count, total, USD at `price`) and, from
    `token_rows` (already stored; None when none are), the same per token, top TOKENS by
    USD then count (decisions 2, 3). Left-out rows are counted by reason."""
    me = chains.norm_addr(address, chain)
    rows = list(rows)
    kept, left = _split(_rows(rows, address, chain), me, chain)
    res = {"in": _side(), "out": _side(), **left, "rows": len(rows),
           "cut": bool(cut) or len(rows) >= limit, "history_cut": cut,
           "tokens": [], "tokens_read": token_rows is not None, "token_fake": 0}
    for r in kept:
        s = res[r["direction"]]
        s["count"] += 1
        s["value"] += r.get("value") or 0
    for d in ("in", "out"):
        res[d]["value"] = round(res[d]["value"], 8)
        u = prices.usd(res[d]["value"], price)
        res[d]["usd"] = round(u, 2) if u is not None else None
    if token_rows is None:
        return res
    tk, tleft = _split(_rows(list(token_rows), address, chain, {"contract": "*"}), me, chain)
    res["token_fake"] = tleft["fake"]
    agg: Dict[str, Dict] = {}
    for r in tk:
        c = (r.get("contract") or "").lower()
        if not c:
            continue
        t = agg.setdefault(c, {"contract": r.get("contract") or "", "symbol": r.get("symbol") or "",
                               "in": 0.0, "out": 0.0, "in_count": 0, "out_count": 0})
        t[r["direction"]] += r.get("value") or 0
        t[r["direction"] + "_count"] += 1
    tp = token_price or {}
    for c, t in agg.items():
        p = tp.get(c)
        for d in ("in", "out"):
            t[d] = round(t[d], 8)
            u = prices.usd(t[d], p)
            t[d + "_usd"] = round(u, 2) if u is not None else None
    ordered = sorted(agg.values(), key=lambda t: (-((t["in_usd"] or 0) + (t["out_usd"] or 0)),
                                                  -(t["in_count"] + t["out_count"]), t["symbol"]))
    res["tokens"] = ordered[:TOKENS]
    res["tokens_total"] = len(ordered)
    return res


def _cluster_label(chain: str, address: str, cache: Dict) -> Optional[Dict]:
    """{category, label, member} of the stored cluster holding `address`, from its mixer
    or its closest labelled member, or None (decision 5). Store only."""
    from chainrecon import store
    if not chains.USE_STORE or not chains.is_utxo(chain):
        return None
    m = store.cluster_member(chain, CLUSTER_METHOD, address)
    if not m:
        return None
    cid = m["cluster_id"]
    if cid in cache:
        return cache[cid]
    found = None
    if m.get("seed_entity"):
        found = {"category": "mixer", "label": m["seed_entity"], "member": ""}
    else:
        k = store.cluster_load(cid) or {}
        for mem in (k.get("members") or [])[:CLUSTER_SCAN]:
            a = mem.get("address") or ""
            hit = _labels.lookup(a) if a and a != address else None
            if hit:
                found = {"category": category_of(a, hit), "label": hit["name"], "member": a}
                break
    cache[cid] = found
    return found


def group(address: str, chain: str, rows: Iterable[Dict], price: Optional[float] = None,
          limit: int = 1000, cut: Optional[dict] = None) -> Dict:
    """Native transfers per direction grouped by counterparty category (decisions 4–6):
    {in: [group], out: [group], priced, cut, history_cut, left out counts}; a group is
    {category, text, value, usd, txs, counterparties, top: [...]}, largest first."""
    me = chains.norm_addr(address, chain)
    rows = list(rows)
    kept, left = _split(_rows(rows, address, chain), me, chain)
    agg: Dict[str, Dict[str, Dict]] = {"in": {}, "out": {}}
    seen: Dict[str, Dict] = {}
    cache: Dict = {}
    for r in kept:
        d = r["direction"]
        if r.get("kind") == "coinbase":
            cp, cat, info = "", "mining", {"label": r.get("pool") or "block reward", "entity": None, "via": ""}
        elif r.get("ibc_other"):
            cp, cat, info = r["ibc_other"], "bridge", {"label": "IBC transfer", "entity": None, "via": "", "foreign": True}
        else:
            cp = r.get("counterparty") or ""
            if cp not in seen:
                hit = _labels.lookup(cp) if cp else None
                cat = category_of(cp, hit)
                info = {"label": hit["name"] if hit else None,
                        "entity": _labels.entity_of(cp) if hit else None, "via": ""}
                if cat == "unknown":
                    cl = _cluster_label(chain, cp, cache)
                    if cl:
                        cat = cl["category"]
                        info = {"label": cl["label"], "entity": None, "via": "cluster",
                                "member": cl["member"]}
                seen[cp] = {"category": cat, **info}
            info = dict(seen[cp])
            cat = info.pop("category")
        g = agg[d].setdefault(cat, {"category": cat, "text": CATEGORY_TEXT[cat], "value": 0.0,
                                    "txs": 0, "_cps": {}})
        g["value"] += r.get("value") or 0
        g["txs"] += 1
        c = g["_cps"].setdefault(cp, {"address": cp, **info, "value": 0.0, "txs": 0})
        c["value"] += r.get("value") or 0
        c["txs"] += 1
    out = {"priced": price is not None, "cut": bool(cut) or len(rows) >= limit,
           "history_cut": cut, "rows": len(rows), **left}
    for d in ("in", "out"):
        gs = []
        for g in agg[d].values():
            cps = sorted(g.pop("_cps").values(), key=lambda c: (-c["value"], -c["txs"], c["address"]))
            for c in cps:
                c["value"] = round(c["value"], 8)
                u = prices.usd(c["value"], price)
                c["usd"] = round(u, 2) if u is not None else None
            g["value"] = round(g["value"], 8)
            u = prices.usd(g["value"], price)
            g["usd"] = round(u, 2) if u is not None else None
            g["counterparties"] = len(cps)
            g["top"] = cps[:TOP]
            gs.append(g)
        out[d] = sorted(gs, key=lambda g: (-g["value"], CATEGORIES.index(g["category"])))
    return out
