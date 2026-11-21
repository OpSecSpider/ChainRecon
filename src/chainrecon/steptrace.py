"""Transfer listings for step-by-step tracing in the web UI (add-step-trace-ui).

The page grows a graph only with transfers the investigator picked, so every
listed transfer needs a key that names it the same way wherever it is seen:
in the listing of either of its addresses, in the page's journal and in a
saved investigation file. This module turns `chains.transfers` rows into such
keyed rows, says which way each went and to whom, and cuts them into pages
(chronology) or groups per counterparty.

Nothing here fetches: the rows come from the caller, read the way `trace`
reads them.
"""
import math
from typing import Dict, Iterable, List, Optional

from chainrecon import chains, poisoning, spam
from chainrecon.labels import labels as _labels

# Step-graph caps (add-graph-summaries decision 4): drawn addresses (a summary node
# counts as one), transfers in the journal, counterparties drawn per step, direction
# and symbol before the rest collapse into a summary. Set by `chainrecon serve`.
LIMITS = {"nodes": 300, "transfers": 3000, "fanout": 20}
LIMIT_RANGES = {"nodes": (50, 1000), "transfers": (100, 10000), "fanout": (5, 100)}
LIMIT_OPTIONS = {"nodes": "--graph-nodes", "transfers": "--graph-transfers", "fanout": "--graph-fanout"}


def limits(nodes: Optional[int] = None, transfers: Optional[int] = None,
           fanout: Optional[int] = None) -> Dict[str, int]:
    """The caps with the given values in place of the defaults; ValueError naming
    the option and its range when a value is outside it."""
    out = dict(LIMITS)
    for k, v in (("nodes", nodes), ("transfers", transfers), ("fanout", fanout)):
        if v is None:
            continue
        lo, hi = LIMIT_RANGES[k]
        if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
            raise ValueError(f"{LIMIT_OPTIONS[k]} must be a whole number from {lo} to {hi}")
        out[k] = v
    return out


def _contract(row: Dict) -> str:
    # as the store files token rows: by contract, lower case ("" for the native asset)
    return (row.get("contract") or "").lower()


def keyed(rows: Iterable[Dict], chain: str) -> List[Dict]:
    """Copies of `rows`, each with its `key` (decision 1 of the design).

    `<hash>:<from>:<to>:<contract>:<n>`, addresses as `chains.norm_addr` gives
    them; `n` numbers rows equal in the first four parts (one transaction can
    move the same token twice between the same two addresses). So that `n` is
    the same in the listing of either address and on every read, equal rows are
    numbered in the order of their value and time, then of the read.
    CoinJoin rows are `coinjoin:<hash>:<n>`: a round is not a payment between
    its owners, and one round gives one address several rows.
    """
    out = [dict(r) for r in rows]
    parts: Dict[tuple, List[int]] = {}
    for i, r in enumerate(out):
        h = r.get("hash") or ""
        if r.get("kind") == "coinjoin":
            base = ("coinjoin", h)
        else:
            base = (h, chains.norm_addr(r.get("from") or "", chain),
                    chains.norm_addr(r.get("to") or "", chain), _contract(r))
        parts.setdefault(base, []).append(i)
    for base, idx in parts.items():
        idx.sort(key=lambda i: (out[i].get("value") or 0, out[i].get("timestamp") or 0, i))
        for n, i in enumerate(idx):
            out[i]["key"] = ":".join(base) + f":{n}"
    return out


def annotate(rows: Iterable[Dict], address: str, chain: str) -> List[Dict]:
    """Keyed rows with `from` / `to` as `chains.norm_addr` gives them (CoinJoin
    rows keep theirs), `direction` (`out` when the address sent, else `in`),
    `counterparty` and its `cp_label` / `cp_type` (the labels the trace uses)."""
    me = chains.norm_addr(address, chain)
    out = keyed(rows, chain)
    for r in out:
        frm = chains.norm_addr(r.get("from") or "", chain)
        to = chains.norm_addr(r.get("to") or "", chain)
        if r.get("kind") != "coinjoin":
            # the page draws nodes by these: one spelling per address, as in the key
            r["from"], r["to"] = frm, to
        if frm == me:
            r["direction"], r["counterparty"] = "out", to
        else:
            r["direction"], r["counterparty"] = "in", frm
        cp = r["counterparty"]
        r["cp_label"] = _labels.label_of(cp) or None if cp else None
        r["cp_type"] = _labels.type_of(cp) if cp else "unknown"
        r.setdefault("noise", None)
    return out


NOISE = ("fake_token", "lookalike", "dust")


def _tail(address: str, chain: str) -> str:
    # every resemblance poisoning.resemblance accepts shares at least the last two
    # characters of the address body, so look-alikes are only looked for among these
    return poisoning._body(address, chain)[-2:]


def classify(rows: List[Dict], chain: str, asset: Optional[Dict] = None) -> List[Dict]:
    """Set `noise` on annotated `rows` of one listing (decision 4 of the design).

    The first that applies: `fake_token` (a token `spam.verdict` marks junk),
    `lookalike` (a counterparty the address never sent a real transfer to, that
    resembles one it did, as `poisoning.resemblance` judges; a weak resemblance
    counts only for a zero or dust row, the bait), `dust` (received below
    `spam.dust_threshold`; what the address sent itself is never dust). Rows are
    only marked: the panel hides them, nothing else reads the mark.
    """
    limit = spam.dust_threshold(chain, asset)
    for r in rows:
        r["noise"] = None
        if r.get("kind") == "coinjoin":
            continue                   # mixing, not a payment: the CoinJoin panel explains it
        c = r.get("contract") or ""
        if c and spam.verdict(chain, c, r.get("symbol") or "", r.get("name") or "",
                              bool(r.get("flagged"))):
            r["noise"] = "fake_token"
    small = lambda r: (r.get("value") or 0) <= 0 or (r.get("value") or 0) < limit
    paid: Dict[str, List[str]] = {}
    for r in rows:
        cp = r.get("counterparty")
        if cp and r.get("direction") == "out" and r["noise"] is None and not small(r):
            paid.setdefault(_tail(cp, chain), [])
            if cp not in paid[_tail(cp, chain)]:
                paid[_tail(cp, chain)].append(cp)
    paid_all = {cp for v in paid.values() for cp in v}
    seen: Dict[str, Optional[str]] = {}
    for r in rows:
        cp = r.get("counterparty")
        if r["noise"] is not None or r.get("kind") == "coinjoin" or not cp:
            continue
        if cp not in paid_all:
            if cp not in seen:
                found = [poisoning.resemblance(cp, p, chain) for p in paid.get(_tail(cp, chain), ())]
                seen[cp] = "strong" if "strong" in found else ("weak" if "weak" in found else None)
            if seen[cp] == "strong" or (seen[cp] == "weak" and small(r)):
                r["noise"] = "lookalike"
                continue
        if r.get("direction") == "in" and small(r):
            r["noise"] = "dust"
    return rows


def chronology(rows: List[Dict], page: int = 1, per_page: int = 50) -> Dict:
    """One page of `rows`, newest first."""
    ordered = sorted(rows, key=lambda r: r.get("timestamp") or 0, reverse=True)
    return _page(ordered, page, per_page, "rows")


def groups(rows: List[Dict]) -> List[Dict]:
    """Rows per (counterparty, direction, symbol), most transfers first, then
    the earliest. Amounts are added only within one symbol. CoinJoin rows are
    left out, as in every counterparty view (spec coinjoin-detection)."""
    agg: Dict[tuple, Dict] = {}
    for r in rows:
        if r.get("kind") == "coinjoin":
            continue
        sym = r.get("symbol") or ""
        k = (r.get("counterparty") or "", r.get("direction"), sym)
        ts = r.get("timestamp") or 0
        g = agg.get(k)
        if g is None:
            g = agg[k] = {"counterparty": k[0], "direction": k[1], "count": 0, "total": 0.0,
                          "symbol": sym, "first": ts, "last": ts,
                          "cp_label": r.get("cp_label"), "cp_type": r.get("cp_type", "unknown"),
                          "keys": []}
        g["count"] += 1
        g["total"] += r.get("value") or 0
        g["first"], g["last"] = min(g["first"], ts), max(g["last"], ts)
        g["keys"].append(r["key"])
    return sorted(agg.values(), key=lambda g: (-g["count"], g["first"], g["counterparty"], g["direction"]))


def counterparty(rows: List[Dict], page: int = 1, per_page: int = 50) -> Dict:
    """One page of the counterparty groups of `rows`."""
    return _page(groups(rows), page, per_page, "groups")


def _page(items: List, page: int, per_page: int, name: str) -> Dict:
    total = len(items)
    start = (page - 1) * per_page
    return {"total": total, "page": page, "per_page": per_page,
            "pages_total": math.ceil(total / per_page), name: items[start:start + per_page]}


def listing(rows: Iterable[Dict], address: str, chain: str, view: str = "chronology",
            page: int = 1, per_page: int = 50, direction: str = "both",
            only: Optional[str] = None, noise: str = "hide",
            asset: Optional[Dict] = None) -> Dict:
    """Annotated and classified rows filtered by direction and counterparty, noise
    hidden (counted in `hidden` by reason) unless `noise="show"`, then cut into a page.
    Noise is judged on the whole listing: what the address paid decides look-alikes."""
    out = classify(annotate(rows, address, chain), chain, asset)
    if direction in ("in", "out"):
        out = [r for r in out if r["direction"] == direction]
    if only:
        cp = chains.norm_addr(only, chain)
        out = [r for r in out if r["counterparty"] == cp]
    hidden = {n: sum(1 for r in out if r["noise"] == n) for n in NOISE}
    if noise != "show":
        out = [r for r in out if r["noise"] is None]
    res = (counterparty if view == "counterparty" else chronology)(out, page, per_page)
    res["hidden"] = hidden
    return res
