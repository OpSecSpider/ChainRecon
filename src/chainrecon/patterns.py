"""Flow patterns: fan-out, fan-in, gather-scatter, scatter-gather, cycle, bipartite and stack
(spec flow-patterns).

The shapes are those of IBM AML-Data (Altman et al., "Realistic Synthetic Financial
Transactions for Anti-Money Laundering Models", NeurIPS 2023, arXiv 2306.16424, sec. 3.2):
a fan-out or fan-in is one address with payments to or from at least k different
addresses; a gather-scatter is a fan-in and a fan-out of the same address; a
scatter-gather is a fan-out of v and a fan-in of u through the same intermediaries; a
cycle starts and ends at one address and visits the others at most once; a bipartite is a
set of senders paying a set of recipients, and a stack is a bipartite with one more layer
(add-bipartite-stack-patterns). The paper
gives no thresholds; the ones below are ours (add-flow-patterns design decision 2) and
are printed with every result.

Every result is a heuristic lead (`heuristics.mark`): it never becomes a label, risk
points or a trace stop. `detect` is pure — rows in, results out, no network, store or
labels; callers pass `is_service` and drop noise first (`prepare`).
"""
from bisect import bisect_left, bisect_right
from statistics import mean, pstdev
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from chainrecon import heuristics

MIN_DEGREE = 5               # distinct counterparties for a fan
WINDOW = 24 * 3600           # seconds a fan, and each half-step of a scatter-gather, may take
GATHER_LAG = 24 * 3600       # a gather-scatter's fan-out starts at most this long after its fan-in
SG_MIN = 3                   # intermediaries of a scatter-gather
SG_MAX_RECIPIENTS = 100      # recipients of one centre looked at for a scatter-gather
MAX_CYCLE = 6                # addresses in a cycle
CYCLE_WINDOW = 7 * 24 * 3600
CYCLE_DUST = 0.01            # a two-address loop whose smaller payment is under this share of the larger
MAX_STEPS = 200_000          # search steps for cycles (and gather-scatter pairings)
SIMILAR_CV = 0.25            # coefficient of variation under which a fan's amounts are "similar"
MANY = 10                    # a fan this wide is `medium` whatever its amounts
MAX_TXIDS = 50
BP_MIN = 3                   # senders and recipients of a bipartite block
BP_LINKS = 2                 # counterparties each block member has on the other side

RULES: Dict[str, str] = {
    "fan-out": f"at least {MIN_DEGREE} distinct recipients within 24 h",
    "fan-in": f"at least {MIN_DEGREE} distinct senders within 24 h",
    "gather-scatter": f"a fan-in, then within 24 h a fan-out of at least half its value "
                      f"(each at least {MIN_DEGREE} addresses)",
    "scatter-gather": f"at least {SG_MIN} recipients of one address pay one other address "
                      f"within 24 h of receiving",
    "cycle": f"payments in time order return to their first sender through 2–{MAX_CYCLE} "
             f"addresses within 7 days",
    "bipartite": f"at least {BP_MIN} senders and {BP_MIN} recipients within 24 h, each paying or "
                 f"paid by at least {BP_LINKS} on the other side",
    "stack": f"two such blocks through at least {BP_MIN} shared middle addresses, the second within "
             f"24 h of the first and moving at least half the value",
}

Row = Dict
_NO_SERVICE: Callable[[str], bool] = lambda a: False


def prepare(rows: Iterable[Row], address: str, chain: str, asset: Optional[dict] = None) -> List[Row]:
    """One address's history with `from`/`to` normalised and noise marked, as the step
    panel marks it (add-flow-patterns decision 6). Rows are copied, not changed."""
    from chainrecon import steptrace
    out = steptrace.annotate([dict(r) for r in rows], address, chain)
    return steptrace.classify(out, chain, asset)


def _usable(rows: Iterable[Row]) -> Tuple[List[Row], int]:
    keep, no_time = [], 0
    for r in rows:
        if not heuristics.is_payment(r) or r.get("noise"):
            continue
        frm, to = r.get("from") or "", r.get("to") or ""
        if not frm or not to or frm == to or (r.get("value") or 0) <= 0:
            continue
        if not r.get("timestamp"):
            no_time += 1
            continue
        keep.append(r)
    return keep, no_time


def _confidence(amounts: List[float], degree: int) -> str:
    if degree >= MANY:
        return "medium"
    m = mean(amounts)
    return "medium" if m > 0 and pstdev(amounts) / m <= SIMILAR_CV else "low"


def _windows(pays: List[Row], other: str) -> List[Tuple[int, int, int]]:
    """(distinct, i, j) for every window pays[i:j] starting at pays[i] and lasting at most
    WINDOW, with at least MIN_DEGREE distinct `other` ends; `pays` sorted by time."""
    out, j, count = [], 0, {}
    for i in range(len(pays)):
        t0 = pays[i]["timestamp"]
        while j < len(pays) and pays[j]["timestamp"] - t0 <= WINDOW:
            k = pays[j][other]
            count[k] = count.get(k, 0) + 1
            j += 1
        if len(count) >= MIN_DEGREE:
            out.append((len(count), i, j))
        k = pays[i][other]
        count[k] -= 1
        if not count[k]:
            del count[k]
    return out


def _txids(rows: Iterable[Row]) -> List[str]:
    return list(dict.fromkeys(r["hash"] for r in rows if r.get("hash")))


def _fan(method: str, centre: str, pays: List[Row], other: str) -> dict:
    totals: Dict[str, float] = {}
    for r in pays:
        totals[r[other]] = totals.get(r[other], 0.0) + r["value"]
    tx = _txids(pays)
    return heuristics.mark({
        "centre": centre, "members": list(totals), "degree": len(totals),
        "first": pays[0]["timestamp"], "last": pays[-1]["timestamp"],
        "value": round(sum(totals.values()), 8), "symbol": pays[0].get("symbol") or "",
        "txids": tx[:MAX_TXIDS], "tx_count": len(tx),
        "confidence": _confidence(list(totals.values()), len(totals)), "rule": RULES[method]}, method)


def _densest(wins):
    # most distinct ends; ties: the earliest window
    return max(wins, key=lambda w: (w[0], -w[1])) if wins else None


def _gather_scatter(centre, ins, outs, fin, fout, budget):
    """The densest fan-in followed by a qualifying fan-out, or None."""
    starts = [r["timestamp"] for r in outs]
    best = None
    for d_in, i, j in sorted(fin, key=lambda w: (-w[0], w[1])):
        lo_t, hi_t = ins[i]["timestamp"], ins[j - 1]["timestamp"] + GATHER_LAG
        v_in = sum(r["value"] for r in ins[i:j])
        a, b = bisect_left(starts, lo_t), bisect_right(starts, hi_t)
        for d_out, k, m in fout:
            budget[0] -= 1
            if budget[0] < 0:
                return best
            if a <= k < b and sum(r["value"] for r in outs[k:m]) >= v_in / 2:
                if best is None or (d_in + d_out, -lo_t) > best[0]:
                    best = ((d_in + d_out, -lo_t), (i, j, k, m))
        if best:
            break
    return best


def _fans(rows: List[Row], centres: Optional[Set[str]], is_service, budget) -> Tuple[list, Set[str]]:
    by_out: Dict[Tuple[str, str], List[Row]] = {}
    by_in: Dict[Tuple[str, str], List[Row]] = {}
    for r in rows:
        sym = r.get("symbol") or ""
        by_out.setdefault((r["from"], sym), []).append(r)
        by_in.setdefault((r["to"], sym), []).append(r)
    keys = set(by_out) | set(by_in)
    if centres is not None:
        keys = {k for k in keys if k[0] in centres}
    found, skipped = [], set()
    for centre, sym in sorted(keys):
        outs = sorted(by_out.get((centre, sym), []), key=lambda r: r["timestamp"])
        ins = sorted(by_in.get((centre, sym), []), key=lambda r: r["timestamp"])
        fout, fin = _windows(outs, "to"), _windows(ins, "from")
        if not fout and not fin:
            continue
        if is_service(centre):
            skipped.add(centre)
            continue
        gs = _gather_scatter(centre, ins, outs, fin, fout, budget) if fin and fout else None
        if gs:
            i, j, k, m = gs[1]
            a, b = _fan("fan-in", centre, ins[i:j], "from"), _fan("fan-out", centre, outs[k:m], "to")
            found.append(heuristics.mark({
                "centre": centre, "members": a["members"] + [x for x in b["members"] if x not in a["members"]],
                "senders": a["members"], "recipients": b["members"],
                "degree": a["degree"] + b["degree"], "first": a["first"], "last": b["last"],
                "value": a["value"], "value_out": b["value"], "symbol": sym,
                "txids": list(dict.fromkeys(a["txids"] + b["txids"]))[:MAX_TXIDS],
                "tx_count": a["tx_count"] + b["tx_count"], "confidence": "medium",
                "rule": RULES["gather-scatter"]}, "gather-scatter"))
            continue
        d = _densest(fout)
        if d:
            found.append(_fan("fan-out", centre, outs[d[1]:d[2]], "to"))
        d = _densest(fin)
        if d:
            found.append(_fan("fan-in", centre, ins[d[1]:d[2]], "from"))
    return found, skipped


def detect(rows: Iterable[Row], *, centres: Optional[Iterable[str]] = None, graph: bool = False,
           is_service: Callable[[str], bool] = _NO_SERVICE) -> Dict:
    """{"patterns", "skipped_services", "no_time", "cut"} for payment rows whose `from`/`to`
    are already normalised (decision 1). `centres` limits fan and gather-scatter centres;
    `graph` also looks for scatter-gather, cycle, bipartite and stack among all the rows
    given."""
    usable, no_time = _usable(rows)
    budget = [MAX_STEPS]
    cs = set(centres) if centres is not None else None
    found, skipped = _fans(usable, cs, is_service, budget)
    if graph:
        sg, s1 = _scatter_gather(usable, is_service)
        cy, s2 = _cycles(usable, is_service, budget)
        bp, s3 = _bipartite(usable, is_service, budget)
        found += [p for p in sg if not _inside_stack(p, bp)] + cy + bp
        skipped |= s1 | s2 | s3
    found.sort(key=lambda p: (p["first"], p["method"], p.get("centre") or ""))
    return {"patterns": found, "skipped_services": len(skipped), "services": sorted(skipped),
            "no_time": no_time, "cut": budget[0] < 0}


def _scatter_gather(rows: List[Row], is_service) -> Tuple[list, Set[str]]:
    """v pays at least SG_MIN intermediaries within WINDOW, each of which pays the same u
    within WINDOW of receiving (decision 2). One result per (v, u, symbol)."""
    out_of: Dict[Tuple[str, str], List[Row]] = {}
    deg_in: Dict[Tuple[str, str], int] = {}
    deg_out: Dict[Tuple[str, str], int] = {}
    for r in rows:
        sym = r.get("symbol") or ""
        out_of.setdefault((r["from"], sym), []).append(r)
        deg_out[(r["from"], sym)] = deg_out.get((r["from"], sym), 0) + 1
        deg_in[(r["to"], sym)] = deg_in.get((r["to"], sym), 0) + 1
    for k in out_of:
        out_of[k].sort(key=lambda r: r["timestamp"])
    found, skipped = [], set()
    for (v, sym), pays in sorted(out_of.items()):
        if len({r["to"] for r in pays}) < SG_MIN:
            continue
        # u -> [(t_vm, m, row v->m, row m->u)]
        legs: Dict[str, List[tuple]] = {}
        seen_m: List[str] = []
        for a in pays:
            m = a["to"]
            if m not in seen_m:
                if len(seen_m) >= SG_MAX_RECIPIENTS:
                    continue
                seen_m.append(m)
            for b in out_of.get((m, sym), ()):
                u = b["to"]
                if u == v or u == m or not (a["timestamp"] <= b["timestamp"] <= a["timestamp"] + WINDOW):
                    continue
                legs.setdefault(u, []).append((a["timestamp"], m, a, b))
        for u, ls in sorted(legs.items()):
            if len({m for _, m, _, _ in ls}) < SG_MIN:
                continue
            if is_service(v) or is_service(u):
                skipped.add(v if is_service(v) else u)
                continue
            ls.sort(key=lambda x: x[0])
            best, j, count = None, 0, {}
            for i in range(len(ls)):        # densest WINDOW of v's legs
                while j < len(ls) and ls[j][0] - ls[i][0] <= WINDOW:
                    count[ls[j][1]] = count.get(ls[j][1], 0) + 1
                    j += 1
                if len(count) >= SG_MIN and (best is None or len(count) > best[0]):
                    best = (len(count), i, j)
                count[ls[i][1]] -= 1
                if not count[ls[i][1]]:
                    del count[ls[i][1]]
            if not best:
                continue
            part = ls[best[1]:best[2]]
            mids = list(dict.fromkeys(m for _, m, _, _ in part))
            if any(is_service(m) for m in mids):
                skipped.update(m for m in mids if is_service(m))
                continue
            exclusive = all(deg_in.get((m, sym)) == 1 and deg_out.get((m, sym)) == 1 for m in mids)
            first_legs = list({id(a): a for _, _, a, _ in part}.values())
            second = list({id(b): b for _, _, _, b in part}.values())
            tx = _txids(first_legs + second)
            found.append(heuristics.mark({
                "centre": v, "gatherer": u, "members": [v] + mids + [u], "intermediaries": mids,
                "degree": len(mids), "first": min(a["timestamp"] for a in first_legs),
                "last": max(b["timestamp"] for b in second),
                "value": round(sum(a["value"] for a in first_legs), 8),
                "value_out": round(sum(b["value"] for b in second), 8), "symbol": sym,
                "txids": tx[:MAX_TXIDS], "tx_count": len(tx),
                "confidence": "high" if exclusive else "medium", "rule": RULES["scatter-gather"]},
                "scatter-gather"))
    return found, skipped


def _cycles(rows: List[Row], is_service, budget) -> Tuple[list, Set[str]]:
    """Time-respecting loops of 2..MAX_CYCLE addresses within CYCLE_WINDOW (decision 2).
    One result per set of members and symbol: the earliest loop."""
    adj: Dict[Tuple[str, str], List[Row]] = {}
    for r in rows:
        adj.setdefault((r["from"], r.get("symbol") or ""), []).append(r)
    times: Dict[Tuple[str, str], List[int]] = {}
    for k in adj:
        adj[k].sort(key=lambda r: r["timestamp"])
        times[k] = [r["timestamp"] for r in adj[k]]
    best: Dict[tuple, List[Row]] = {}
    skipped: Set[str] = set()
    service = {}

    def svc(a):
        if a not in service:
            service[a] = bool(is_service(a))
        return service[a]

    for (start, sym) in sorted(adj):
        if svc(start):
            continue
        for first in adj[(start, sym)]:
            t0 = first["timestamp"]
            stack = [(first, [first], {start, first["to"]})]
            while stack:
                last, path, on = stack.pop()
                budget[0] -= 1
                if budget[0] < 0:
                    return _cycle_results(best), skipped
                node = last["to"]
                if svc(node):
                    skipped.add(node)
                    continue
                key = (node, sym)
                if key not in adj:
                    continue
                lo = bisect_left(times[key], last["timestamp"])
                hi = bisect_right(times[key], t0 + CYCLE_WINDOW)
                for nxt in adj[key][lo:hi]:
                    if nxt is last or nxt.get("hash") and nxt.get("hash") == last.get("hash"):
                        continue
                    to = nxt["to"]
                    if to == start:
                        loop = path + [nxt]
                        members = tuple(sorted({r["from"] for r in loop}))
                        k = (members, sym)
                        if len(loop) == 2:
                            a, b = loop[0]["value"], loop[1]["value"]
                            if min(a, b) < CYCLE_DUST * max(a, b):
                                continue
                        if k not in best or best[k][0]["timestamp"] > t0:
                            best[k] = loop
                    elif to not in on and len(path) + 1 < MAX_CYCLE:
                        stack.append((nxt, path + [nxt], on | {to}))
    return _cycle_results(best), skipped


def _cycle_results(best: Dict[tuple, List[Row]]) -> list:
    out = []
    for (members, sym), loop in sorted(best.items(), key=lambda kv: kv[1][0]["timestamp"]):
        tx = _txids(loop)
        order = [r["from"] for r in loop]
        out.append(heuristics.mark({
            "centre": order[0], "members": order, "degree": len(order),
            "first": loop[0]["timestamp"], "last": loop[-1]["timestamp"],
            "value": round(loop[0]["value"], 8), "returned": round(loop[-1]["value"], 8), "symbol": sym,
            "txids": tx[:MAX_TXIDS], "tx_count": len(tx),
            "confidence": "low" if len(order) == 2 else "medium", "rule": RULES["cycle"]}, "cycle"))
    return out


def _inside_stack(sg: dict, blocks: list) -> bool:
    """A scatter-gather whose centre, intermediaries and gatherer are sender, middle and
    recipient of one stack in the same symbol and time is part of that stack
    (add-bipartite-stack-patterns decision 2) and is not listed on its own."""
    for st in blocks:
        if (st["method"] == "stack" and st["symbol"] == sg["symbol"] and sg["centre"] in st["senders"]
                and sg["gatherer"] in st["recipients"] and set(sg["intermediaries"]) <= set(st["middle"])
                and st["first"] <= sg["first"] and sg["last"] <= st["last"]):
            return True
    return False


def _core(edges: Set[Tuple[str, str]]) -> Set[Tuple[str, str]]:
    """The (BP_LINKS, BP_LINKS)-core of a sender → recipient edge set: drop senders with
    fewer than BP_LINKS recipients and recipients with fewer than BP_LINKS senders until
    nothing changes (add-bipartite-stack-patterns decision 1)."""
    edges = set(edges)
    while True:
        outs: Dict[str, int] = {}
        ins: Dict[str, int] = {}
        for s, r in edges:
            outs[s] = outs.get(s, 0) + 1
            ins[r] = ins.get(r, 0) + 1
        keep = {(s, r) for s, r in edges if outs[s] >= BP_LINKS and ins[r] >= BP_LINKS}
        if keep == edges:
            return edges
        edges = keep


def _components(edges: Set[Tuple[str, str]]) -> List[Set[Tuple[str, str]]]:
    """Connected components of a bipartite edge set; an address is one vertex as sender
    and another as recipient."""
    near: Dict[tuple, List[tuple]] = {}
    for s, r in edges:
        near.setdefault(("s", s), []).append(("r", r))
        near.setdefault(("r", r), []).append(("s", s))
    seen: Set[tuple] = set()
    out = []
    for v in sorted(near):
        if v in seen:
            continue
        comp, todo = set(), [v]
        seen.add(v)
        while todo:
            x = todo.pop()
            comp.add(x)
            for y in near[x]:
                if y not in seen:
                    seen.add(y)
                    todo.append(y)
        out.append({(s, r) for s, r in edges if ("s", s) in comp})
    return out


def _blocks(edges: Set[Tuple[str, str]]) -> List[Set[Tuple[str, str]]]:
    """Blocks of at least BP_MIN × BP_MIN in the core; an address on both sides of one
    block is taken out and the core recomputed."""
    out, todo = [], _components(_core(edges))
    while todo:
        comp = todo.pop()
        both = {s for s, _ in comp} & {r for _, r in comp}
        if both:
            todo += _components(_core({(s, r) for s, r in comp if s not in both and r not in both}))
            continue
        if len({s for s, _ in comp}) >= BP_MIN and len({r for _, r in comp}) >= BP_MIN:
            out.append(comp)
    return out


def _bipartite(rows: List[Row], is_service, budget) -> Tuple[list, Set[str]]:
    """Dense sender → recipient blocks within WINDOW (add-bipartite-stack-patterns
    decisions 1, 3, 4). One result per set of payments; overlapping candidates keep the
    one with the most edges (ties: earliest)."""
    service: Dict[str, bool] = {}

    def svc(a):
        if a not in service:
            service[a] = bool(is_service(a))
        return service[a]

    by_sym: Dict[str, List[Row]] = {}
    for r in rows:
        by_sym.setdefault(r.get("symbol") or "", []).append(r)
    skipped: Set[str] = set()
    per_sym: List[Tuple[str, Dict[frozenset, List[Row]]]] = []
    for sym, pays in sorted(by_sym.items()):
        pays.sort(key=lambda r: r["timestamp"])
        cands: Dict[frozenset, List[Row]] = {}
        per_sym.append((sym, cands, pays))
        j, prev_j = 0, -1
        for i in range(len(pays)):
            while j < len(pays) and pays[j]["timestamp"] - pays[i]["timestamp"] <= WINDOW:
                j += 1
            if j == prev_j:              # a subset of the previous window: its core is inside that one's
                continue
            prev_j = j
            win = pays[i:j]
            budget[0] -= len(win)
            if budget[0] < 0:
                return _block_results(per_sym), skipped
            if len({r["from"] for r in win}) < BP_MIN or len({r["to"] for r in win}) < BP_MIN:
                continue
            edges, outs, ins = set(), {}, {}
            for r in win:
                outs.setdefault(r["from"], set()).add(r["to"])
                ins.setdefault(r["to"], set()).add(r["from"])
            for r in win:
                a, b = r["from"], r["to"]
                if svc(a) or svc(b):
                    for x, side in ((a, outs), (b, ins)):
                        if svc(x) and len(side.get(x, ())) >= BP_LINKS:
                            skipped.add(x)
                    continue
                edges.add((a, b))
            for block in _blocks(edges):
                part = [r for r in win if (r["from"], r["to"]) in block]
                key = frozenset(id(r) for r in part)
                if not any(key <= k for k in cands):
                    for k in [k for k in cands if k <= key]:
                        del cands[k]
                    cands[key] = part
    return _block_results(per_sym), skipped


def _block_results(per_sym) -> list:
    """Candidates that share no payment, most edges first (ties: earliest); then pairs of
    them joined into stacks (decision 2)."""
    out = []
    for sym, cands, pays in per_sym:
        chosen: List[List[Row]] = []
        taken: Set[int] = set()
        for part in sorted(cands.values(), key=lambda p: (-len({(r["from"], r["to"]) for r in p}),
                                                         p[0]["timestamp"])):
            ids = {id(r) for r in part}
            if ids & taken:
                continue
            taken |= ids
            chosen.append(part)
        chosen.sort(key=lambda p: p[0]["timestamp"])
        used: Set[int] = set()
        for a, b1 in enumerate(chosen):
            if a in used:
                continue
            for b in range(len(chosen)):
                if b == a or b in used:
                    continue
                b2 = chosen[b]
                if not b1[0]["timestamp"] <= b2[0]["timestamp"] <= b1[-1]["timestamp"] + GATHER_LAG:
                    continue
                middle = [m for m in dict.fromkeys(r["to"] for r in b1) if m in {r["from"] for r in b2}]
                if len(middle) < BP_MIN:
                    continue
                v_in = sum(r["value"] for r in b1 if r["to"] in middle)
                v_out = sum(r["value"] for r in b2 if r["from"] in middle)
                if v_out < v_in / 2:
                    continue
                used |= {a, b}
                out.append(_stack(b1, b2, middle, v_in, v_out, sym, pays))
                break
        out += [_block(part, sym) for i, part in enumerate(chosen) if i not in used]
    return out


def _stack(b1: List[Row], b2: List[Row], middle: List[str], v_in: float, v_out: float,
           sym: str, pays: List[Row]) -> dict:
    inside = {id(r) for r in b1 + b2}
    mid = set(middle)
    exclusive = not any(id(r) not in inside and (r["from"] in mid or r["to"] in mid) for r in pays)
    senders = list(dict.fromkeys(r["from"] for r in b1))
    recipients = list(dict.fromkeys(r["to"] for r in b2))
    part = sorted(b1 + b2, key=lambda r: r["timestamp"])
    tx = _txids(part)
    return heuristics.mark({
        "centre": None, "members": list(dict.fromkeys(senders + middle + recipients)),
        "senders": senders, "middle": middle, "recipients": recipients,
        "degree": len({(r["from"], r["to"]) for r in part}), "payments": len(part),
        "first": part[0]["timestamp"], "last": part[-1]["timestamp"],
        "value": round(v_in, 8), "value_out": round(v_out, 8), "symbol": sym,
        "txids": tx[:MAX_TXIDS], "tx_count": len(tx),
        "confidence": "high" if exclusive else "medium", "rule": RULES["stack"]}, "stack")


def _block(part: List[Row], sym: str) -> dict:
    senders = list(dict.fromkeys(r["from"] for r in part))
    recipients = list(dict.fromkeys(r["to"] for r in part))
    pairs = {(r["from"], r["to"]) for r in part}
    tx = _txids(part)
    return heuristics.mark({
        "centre": None, "members": senders + recipients, "senders": senders, "recipients": recipients,
        "degree": len(pairs), "payments": len(part),
        "first": part[0]["timestamp"], "last": part[-1]["timestamp"],
        "value": round(sum(r["value"] for r in part), 8), "symbol": sym,
        "txids": tx[:MAX_TXIDS], "tx_count": len(tx),
        "confidence": "medium" if len(pairs) == len(senders) * len(recipients) else "low",
        "rule": RULES["bipartite"]}, "bipartite")


SERVICE_TYPES = ("exchange", "mixer", "bridge", "dex", "service")


def is_service(address: str, chain: str) -> bool:
    """Fanning in and out is this address's business (decision 3): a service label, a
    THORChain/MAYAChain router, a Chainflip vault, or a custodial mixer's stored cluster."""
    from chainrecon import chainflip, mixers, thorchain
    from chainrecon.labels import labels
    return (labels.type_of(address) in SERVICE_TYPES or thorchain.is_router(address, chain)
            or chainflip.is_vault(address, chain) or bool(mixers.lead(address, chain)))


def of_address(address: str, chain: str, rows: Iterable[Row], asset: Optional[dict] = None) -> Dict:
    """Fans and gather-scatter of one address over the history a command already read."""
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    if is_service(me, chain):
        return {"patterns": [], "skipped_services": 1, "services": [me], "no_time": 0, "cut": False}
    return detect(prepare(rows, address, chain, asset), centres={me},
                  is_service=lambda a: is_service(a, chain))


def of_graph(histories: Dict[str, List[Row]], chain: str, asset: Optional[dict],
             centres: Iterable[str], drawn: Iterable[str]) -> Dict:
    """Patterns of a trace (decision 4): fans and gather-scatter of the expanded
    addresses (`centres`) over every row read for them; scatter-gather, cycle, bipartite and
    stack over the rows whose both ends are drawn. `histories` maps each expanded address to the
    rows the walk read for it — nothing is read here."""
    from chainrecon import chains
    norm = lambda a: chains.norm_addr(a, chain)
    merged: Dict[str, Row] = {}
    noisy: Set[str] = set()
    for address, rows in histories.items():
        for r in prepare(rows, address, chain, asset):
            k = r.get("key") or id(r)
            if r.get("noise"):
                noisy.add(k)
            merged.setdefault(k, r)
    rows = [r for k, r in merged.items() if k not in noisy]
    svc = {}

    def service(a):
        if a not in svc:
            svc[a] = is_service(a, chain)
        return svc[a]

    fans = detect(rows, centres={norm(c) for c in centres}, is_service=service)
    shown = {norm(a) for a in drawn}
    shapes = detect([r for r in rows if r.get("from") in shown and r.get("to") in shown],
                    centres=set(), graph=True, is_service=service)
    services = sorted(set(fans["services"]) | set(shapes["services"]))
    found = sorted(fans["patterns"] + shapes["patterns"], key=lambda p: (p["first"], p["method"], p.get("centre") or ""))
    return {"patterns": found, "skipped_services": len(services), "services": services,
            "no_time": fans["no_time"], "cut": fans["cut"] or shapes["cut"]}


def as_json(res: Optional[Dict], short: Callable[[str], str] = lambda a: a) -> Dict:
    """Results with their line and description, for /api/* (the page escapes them)."""
    if not res:
        return {"items": [], "notes": [], "cut": False}
    return {"items": [dict(p, line=line(p, short), description=describe(p)) for p in res["patterns"]],
            "notes": notes(res), "cut": res["cut"]}


def by_address(res: Optional[Dict]) -> Dict[str, List[str]]:
    """{address: [methods]} of the results it is centre or member of."""
    out: Dict[str, List[str]] = {}
    for p in (res or {}).get("patterns", []):
        for a in dict.fromkeys(([p["centre"]] if p.get("centre") else []) + list(p.get("members") or [])):
            if p["method"] not in out.setdefault(a, []):
                out[a].append(p["method"])
    return out


def finding(p: dict, price: Optional[float]) -> dict:
    """The trace finding for one result: risk 0, no label (spec flow-patterns)."""
    from chainrecon import prices, render
    return heuristics.mark({
        "address": p.get("centre") or p["members"][0], "type": "pattern", "label": line(p, render.shorten),
        "pattern": p["method"], "confidence": p["confidence"], "members": list(p["members"]),
        "first": p["first"], "last": p["last"], "rule": p["rule"], "txids": list(p["txids"]),
        "risk": 0, "value_reached": p["value"], "symbol": p["symbol"],
        "usd_reached": prices.usd(p["value"], price), "tx_count": p["tx_count"]}, p["method"])


def span(seconds: int) -> str:
    seconds = max(0, int(seconds))
    if seconds < 3600:
        return f"{max(1, seconds // 60)} min"
    if seconds < 2 * 86400:
        return f"{seconds // 3600} h"
    return f"{seconds // 86400} days"


def _amount(v: float, sym: str) -> str:
    return f"{v:,.6g} {sym}".strip()


def line(p: dict, short: Callable[[str], str] = lambda a: a) -> str:
    """One line for a result; addresses pass through `short` (callers escape them)."""
    m, took = p["method"], span(p["last"] - p["first"])
    if m == "fan-out":
        what = f"fan-out: {p['degree']} recipients in {took}, {_amount(p['value'], p['symbol'])}"
    elif m == "fan-in":
        what = f"fan-in: {p['degree']} senders in {took}, {_amount(p['value'], p['symbol'])}"
    elif m == "gather-scatter":
        what = (f"gather-scatter: {len(p['senders'])} senders, then {len(p['recipients'])} recipients "
                f"in {took}, {_amount(p['value'], p['symbol'])} in, {_amount(p['value_out'], p['symbol'])} out")
    elif m == "scatter-gather":
        what = (f"scatter-gather: {short(p['centre'])} → {p['degree']} addresses → {short(p['gatherer'])} "
                f"in {took}, {_amount(p['value'], p['symbol'])}")
    elif m == "bipartite":
        what = (f"bipartite: {len(p['senders'])} senders → {len(p['recipients'])} recipients, "
                f"{p['payments']} payments in {took}, {_amount(p['value'], p['symbol'])}")
    elif m == "stack":
        what = (f"stack: {len(p['senders'])} senders → {len(p['middle'])} addresses → "
                f"{len(p['recipients'])} recipients in {took}, {_amount(p['value'], p['symbol'])} in, "
                f"{_amount(p['value_out'], p['symbol'])} out")
    else:
        what = (f"cycle: {' → '.join(short(a) for a in p['members'] + [p['members'][0]])} in {took}, "
                f"{_amount(p['value'], p['symbol'])} out, {_amount(p['returned'], p['symbol'])} back")
    if m in ("fan-out", "fan-in", "gather-scatter") and p.get("centre") and short(p["centre"]) != p["centre"]:
        what = f"{short(p['centre'])} {what}"
    return f"{what} — confidence {p['confidence']} [{heuristics.tag(m)}]"


def notes(res: Dict) -> List[str]:
    """What the search left out, in words."""
    out = []
    n = res.get("skipped_services") or 0
    if n:
        out.append(f"{n} service address{'es' if n != 1 else ''} not checked for patterns: "
                   "fanning in and out is their business")
    if res.get("no_time"):
        out.append(f"{res['no_time']} transfer(s) without a time left out of the pattern search")
    if res.get("cut"):
        out.append(f"pattern search cut at {MAX_STEPS:,} steps; the patterns shown are those found so far")
    return out


def describe(p: dict) -> str:
    """One line for the terminal and case files; the words come from the rules."""
    return f"{heuristics.METHODS[p['method']]} ({p['rule']})"
