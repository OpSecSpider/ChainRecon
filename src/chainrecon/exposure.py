"""In/out flows and direct exposure of one address (add-panel-overview-flows).

Overview's Profile card counts what came in and went out; the counterparties ring
groups the same rows by who the other side is. Both read the rows `/api/profile`
already read (native, newest first) and token rows already in the store; nothing
here fetches for direct exposure: the counterparties the address transacted with.
Indirect exposure (add-indirect-exposure) follows unlabelled counterparties hop by
hop to the next labelled one, reading one history per intermediary, on request only.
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


def _judge(cp: str, chain: str, seen: Dict, cache: Dict):
    """(category, info) of one counterparty: its label, else a stored cluster's (decision 5)."""
    if cp not in seen:
        hit = _labels.lookup(cp) if cp else None
        cat = category_of(cp, hit)
        info = {"label": hit["name"] if hit else None,
                "entity": _labels.entity_of(cp) if hit else None, "via": ""}
        if cat == "unknown":
            cl = _cluster_label(chain, cp, cache)
            if cl:
                cat = cl["category"]
                info = {"label": cl["label"], "entity": None, "via": "cluster", "member": cl["member"]}
        seen[cp] = {"category": cat, **info}
    info = dict(seen[cp])
    return info.pop("category"), info


def _row_judge(r: Dict, chain: str, seen: Dict, cache: Dict):
    """(counterparty, category, info) of one annotated row: block rewards are mining,
    IBC transfers a bridge, CoinJoin rounds a mixer, the rest judged by `_judge`."""
    if r.get("kind") == "coinbase":
        return "", "mining", {"label": r.get("pool") or "block reward", "entity": None, "via": ""}
    if r.get("ibc_other"):
        return r["ibc_other"], "bridge", {"label": "IBC transfer", "entity": None, "via": "", "foreign": True}
    if r.get("kind") == "coinjoin":
        return r.get("counterparty") or "", "mixer", {"label": "CoinJoin", "entity": None, "via": ""}
    cp = r.get("counterparty") or ""
    cat, info = _judge(cp, chain, seen, cache)
    return cp, cat, info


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
        cp, cat, info = _row_judge(r, chain, seen, cache)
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


# ------------------------------------------------------------ indirect exposure
# add-indirect-exposure: unlabelled counterparties followed hop by hop to the next
# labelled one, the value shared pro rata at each hop (a haircut, not FIFO).
MAX_HOPS = 3
DEFAULT_HOPS = 2
READS = 25                # intermediary histories read per request (CHAINRECON_EXPOSURE_READS)
READS_RANGE = (1, 200)
SMALL = 0.01              # a path under this share of the direction's unlabelled value stops
BUSY = 1000               # an intermediary with this many rows is an unlabelled service
METHOD = "pro-rata"
REASONS = {
    "hops": "hop limit reached", "reads": "read budget spent", "offline": "not stored (offline)",
    "small": "share too small to follow", "busy": "busy address (likely an unlabelled service)",
    "not_seen": "not seen moving on (older funds or a cut read)", "loop": "came back along its path",
    "error": "read failed",
}


class Offline(Exception):
    """The intermediary's history is not stored and nothing may be fetched."""


def reads_max() -> int:
    import os
    try:
        n = int(os.environ.get("CHAINRECON_EXPOSURE_READS", READS))
    except ValueError:
        n = READS
    return max(READS_RANGE[0], min(READS_RANGE[1], n))


def read_history(address: str, chain: str):
    """(rows, cut) of an intermediary: store first; offline and not stored → Offline."""
    from chainrecon import store, trace as trace_mod
    if chains.OFFLINE:
        key = chains.norm_addr(address, chain) if (chain in ("ton", "xrp", "bch") or chains.is_evm(chain)) else address
        if not chains.USE_STORE or store.age(chain, key, "") is None:
            raise Offline(address)
    rows = chains.transfers(address, chain, limit=BUSY)
    return rows, trace_mod.history_cut(address, chain)


def indirect(address: str, chain: str, rows: Iterable[Dict], hops: int = DEFAULT_HOPS,
             price: Optional[float] = None, reader=None, max_reads: Optional[int] = None) -> Dict:
    """Indirect exposure of the address's native rows (decisions 2–6): per direction the
    unlabelled value (`base`) split into the categories reached within `hops`
    intermediaries and the unresolved rest with its reasons. `reader(addr)` gives
    (rows, cut) of an intermediary; by default the store-first history read."""
    import heapq
    if not 1 <= hops <= MAX_HOPS:
        raise ValueError(f"hops must be 1–{MAX_HOPS}")
    reader = reader or (lambda a: read_history(a, chain))
    max_reads = reads_max() if max_reads is None else max_reads
    norm = lambda a: chains.norm_addr(a or "", chain)
    me = norm(address)
    seen: Dict[str, Dict] = {}
    cache: Dict = {}
    kept, _ = _split(_rows(list(rows), address, chain), me, chain)
    res = {d: {"base": 0.0, "groups": {}, "unresolved": {}} for d in ("in", "out")}
    starts: Dict = {}
    for r in kept:
        cp, cat, _info = _row_judge(r, chain, seen, cache)
        if cat != "unknown" or not cp:
            continue
        d = r["direction"]
        res[d]["base"] += r.get("value") or 0
        k = (d, norm(cp))
        t = r.get("timestamp") or 0
        s = starts.setdefault(k, {"address": cp, "value": 0.0, "time": t})
        s["value"] += r.get("value") or 0
        s["time"] = min(s["time"], t) if d == "out" else max(s["time"], t)
    heap, n = [], 0
    for (d, _k), s in starts.items():
        heapq.heappush(heap, (-s["value"], n, d, s["address"], s["value"], [s["address"]], s["time"]))
        n += 1
    histories: Dict[str, object] = {}
    errors: List[str] = []
    reads = 0

    def unresolved(d, reason, value):
        u = res[d]["unresolved"]
        u[reason] = u.get(reason, 0.0) + value

    def reach(d, cat, cp, info, value, path):
        g = res[d]["groups"].setdefault(cat, {"category": cat, "text": CATEGORY_TEXT[cat], "value": 0.0,
                                              "min_hops": len(path), "_cps": {}})
        g["value"] += value
        g["min_hops"] = min(g["min_hops"], len(path))
        c = g["_cps"].setdefault(norm(cp) if cp else "", {"address": cp, **info, "value": 0.0, "_paths": {}})
        c["value"] += value
        k = tuple(path)
        c["_paths"][k] = c["_paths"].get(k, 0.0) + value

    while heap:
        _neg, _n, d, x, amount, path, t = heapq.heappop(heap)
        base = res[d]["base"]
        nx = norm(x)
        if len(path) > hops:
            unresolved(d, "hops", amount)
            continue
        if base and amount < SMALL * base:
            unresolved(d, "small", amount)
            continue
        if nx == me or nx in {norm(p) for p in path[:-1]}:
            unresolved(d, "loop", amount)
            continue
        if nx not in histories:
            if reads >= max_reads:
                unresolved(d, "reads", amount)
                continue
            reads += 1
            try:
                xr, xcut = reader(x)
                histories[nx] = (list(xr), xcut)
            except Offline:
                histories[nx] = "offline"
                reads -= 1          # nothing was read: the budget is not spent
            except Exception as e:          # noqa: BLE001 — one failed read must not lose the rest
                histories[nx] = "error"
                errors.append(f"{x}: {e}"[:300])
        h = histories[nx]
        if isinstance(h, str):
            unresolved(d, h, amount)
            continue
        xr, xcut = h
        if xcut or len(xr) >= BUSY:
            unresolved(d, "busy", amount)
            continue
        window = []
        for r in _rows(xr, x, chain):
            if r.get("direction") != d or _is_self(r, nx, chain) or r.get("noise") in FAKE:
                continue
            rt = r.get("timestamp") or 0
            if (d == "out" and rt < t) or (d == "in" and rt > t):
                continue
            window.append(r)
        total = sum(r.get("value") or 0 for r in window)
        if total <= 0:
            unresolved(d, "not_seen", amount)
            continue
        scale = min(1.0, amount / total)
        if amount > total:
            unresolved(d, "not_seen", amount - total)
        nxt: Dict[str, Dict] = {}
        for r in window:
            share = (r.get("value") or 0) * scale
            if share <= 0:
                continue
            cp, cat, info = _row_judge(r, chain, seen, cache)
            ncp = norm(cp)
            if cp and (ncp == me or ncp in {norm(p) for p in path}):
                unresolved(d, "loop", share)
            elif cat == "unknown" and cp:
                rt = r.get("timestamp") or 0
                s = nxt.setdefault(ncp, {"address": cp, "value": 0.0, "time": rt})
                s["value"] += share
                s["time"] = min(s["time"], rt) if d == "out" else max(s["time"], rt)
            else:
                reach(d, cat, cp, info, share, path)
        for s in nxt.values():
            heapq.heappush(heap, (-s["value"], n, d, s["address"], s["value"], path + [s["address"]], s["time"]))
            n += 1

    def usd(v):
        u = prices.usd(v, price)
        return round(u, 2) if u is not None else None

    out = {"hops": hops, "reads": reads, "reads_max": max_reads, "method": METHOD,
           "small": SMALL, "busy": BUSY, "priced": price is not None, "errors": errors}
    for d in ("in", "out"):
        gs = []
        for g in res[d]["groups"].values():
            cps = sorted(g.pop("_cps").values(), key=lambda c: (-c["value"], c["address"]))
            for c in cps:
                paths = c.pop("_paths")
                best = max(paths, key=lambda k: (paths[k], -len(k)))   # the path that carried most
                c["path"], c["hops"], c["paths"] = list(best), len(best), len(paths)
                c["value"] = round(c["value"], 8)
                c["usd"] = usd(c["value"])
            g["value"] = round(g["value"], 8)
            g["usd"] = usd(g["value"])
            g["reached"] = len(cps)
            g["top"] = cps[:TOP]
            gs.append(g)
        un = [{"reason": k, "text": REASONS[k], "value": round(v, 8), "usd": usd(round(v, 8))}
              for k, v in sorted(res[d]["unresolved"].items(), key=lambda kv: -kv[1]) if v > 0]
        b = round(res[d]["base"], 8)
        out[d] = {"base": b, "usd": usd(b),
                  "groups": sorted(gs, key=lambda g: (-g["value"], CATEGORIES.index(g["category"]))),
                  "unresolved": un}
    return out


def answer(address: str, chain: str, rows: Iterable[Dict], price: Optional[float] = None,
           cut: Optional[dict] = None, hops: Optional[int] = None) -> Dict:
    """What `/api/exposure` and `chainrecon exposure --json` give: direct exposure, and
    indirect exposure within `hops` when it is not None."""
    rows = list(rows)
    res = group(address, chain, rows, price, cut=cut)
    if hops is not None:
        res["indirect"] = indirect(address, chain, rows, hops, price)
    res.update({"address": address, "chain": chain, "symbol": chains.symbol(chain),
                "categories": [{"category": c, "text": CATEGORY_TEXT[c]} for c in CATEGORIES]})
    return res
