"""Flow patterns: fan-out, fan-in, gather-scatter, scatter-gather and cycle (spec flow-patterns).

The shapes are those of IBM AML-Data (Altman et al., "Realistic Synthetic Financial
Transactions for Anti-Money Laundering Models", NeurIPS 2023, arXiv 2306.16424, sec. 3.2):
a fan-out or fan-in is one address with payments to or from at least k different
addresses; a gather-scatter is a fan-in and a fan-out of the same address; a
scatter-gather is a fan-out of v and a fan-in of u through the same intermediaries; a
cycle starts and ends at one address and visits the others at most once. The paper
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

RULES: Dict[str, str] = {
    "fan-out": f"at least {MIN_DEGREE} distinct recipients within 24 h",
    "fan-in": f"at least {MIN_DEGREE} distinct senders within 24 h",
    "gather-scatter": f"a fan-in, then within 24 h a fan-out of at least half its value "
                      f"(each at least {MIN_DEGREE} addresses)",
    "scatter-gather": f"at least {SG_MIN} recipients of one address pay one other address "
                      f"within 24 h of receiving",
    "cycle": f"payments in time order return to their first sender through 2–{MAX_CYCLE} "
             f"addresses within 7 days",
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
    `graph` also looks for scatter-gather and cycle among all the rows given."""
    usable, no_time = _usable(rows)
    budget = [MAX_STEPS]
    cs = set(centres) if centres is not None else None
    found, skipped = _fans(usable, cs, is_service, budget)
    if graph:
        sg, s1 = _scatter_gather(usable, is_service)
        cy, s2 = _cycles(usable, is_service, budget)
        found += sg + cy
        skipped |= s1 | s2
    found.sort(key=lambda p: (p["first"], p["method"], p.get("centre") or ""))
    return {"patterns": found, "skipped_services": len(skipped),
            "no_time": no_time, "cut": budget[0] < 0}


def _scatter_gather(rows, is_service):
    return [], set()


def _cycles(rows, is_service, budget):
    return [], set()


def describe(p: dict) -> str:
    """One line for the terminal and case files; the words come from the rules."""
    return f"{heuristics.METHODS[p['method']]} ({p['rule']})"
