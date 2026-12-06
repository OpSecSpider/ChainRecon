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

from chainrecon import axelar, ibc
from chainrecon import chains, heuristics, poisoning, prices, render, spam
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
        if heuristics.is_payment(r):
            # the page draws nodes by these: one spelling per address, as in the key
            r["from"], r["to"] = frm, to
        if r.get("kind") == "dex":
            # a trade on the XRP Ledger's DEX or AMM: no counterparty to follow (add-xrp-chain decision 3)
            r.update(direction="out" if frm == me else "in", counterparty="", cp_label=None,
                     cp_type="unknown", cp_entity=None, dex_trade="XRP Ledger DEX trade")
            r.setdefault("noise", None)
            continue
        if r.get("kind") == "coinbase":
            # newly mined coins: no sender to follow or label (spec mining-pools)
            r.update(direction="in", counterparty="", cp_label=None, cp_type="unknown", cp_entity=None,
                     block_reward=render.block_reward_text(r.get("pool") or ""))
            r.setdefault("noise", None)
            continue
        if r.get("kind") == "script":
            # an input or output with no address: counted, no node to add (spec script-outputs)
            inc = to == me
            r.update(direction="in" if inc else "out", counterparty="", cp_label=None, cp_type="unknown",
                     cp_entity=None, script_output=render.script_text(r.get("script_type") or "", inc))
            r.setdefault("noise", None)
            continue
        if r.get("kind") == "fee":
            # a fee paid on XRPL EVM's Cosmos side: no counterparty to follow (spec xrplevm-cosmos-side)
            r.update(direction="out", counterparty="", cp_label=None, cp_type="unknown", cp_entity=None,
                     fee_text="Fee paid on the chain's Cosmos side")
            r.setdefault("noise", None)
            continue
        if r.get("kind") in ibc.MODULE_TEXT:
            # a staking reward, stake or governance deposit: the other end is a module
            # account, not an owner to follow (add-xrpl-evm-staking-rows decision 3)
            r.update(direction="in" if to == me else "out", counterparty="", cp_label=None,
                     cp_type="unknown", cp_entity=None, module_text=ibc.module_text(r, me))
            r.setdefault("noise", None)
            continue
        other = to if frm == me else frm
        if ibc.has_cosmos_side(chain) and ibc.is_foreign(other):
            # an IBC transfer: the other end is on a chain ChainRecon does not read, so no node
            d = ibc.detail_for(chain, me, r)
            out_ = frm == me
            g = {"dir": "out" if out_ else "in", "chain": chain, "chain_id": d.get("chain_id") or "",
                 "channel": d.get("channel") or "", "other": other, "token": r.get("symbol") or "",
                 "contract": r.get("contract") or "", "amount": r.get("value") or 0, "fee": 0, "count": 1}
            r.update(direction="out" if out_ else "in", counterparty="", cp_label=None, cp_type="unknown",
                     cp_entity=None, ibc_leg=ibc.leg_text(g), ibc_other=other)
            r.setdefault("noise", None)
            continue
        if frm == me:
            r["direction"], r["counterparty"] = "out", to
        else:
            r["direction"], r["counterparty"] = "in", frm
        cp = r["counterparty"]
        r["cp_label"] = _labels.label_of(cp) or None if cp else None
        r["cp_type"] = _labels.type_of(cp) if cp else "unknown"
        r["cp_entity"] = _labels.entity_of(cp) if cp else None
        if cp and r.get("hash") and axelar.is_axelar(cp, chain):
            # the other side of an Axelar transfer, from the store only (add-axelar-step-trace)
            r["axelar"] = axelar.row_info(chain, address, r["hash"])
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
        if r["noise"] is not None or not heuristics.is_payment(r) or not cp:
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


# Sort orders of a listing (add-transfers-sorting decision 1): rows and counterparty
# groups, the first of each the default (today's order).
ROW_SORTS = ("newest", "oldest", "amount_desc", "amount_asc", "usd_desc", "usd_asc")
GROUP_SORTS = ("count", "count_asc", "total", "total_asc", "usd", "usd_asc", "last", "last_asc")


def _ts(x: Dict, field: str = "timestamp") -> float:
    return x.get(field) or 0


def _by_symbol(items: List[Dict]) -> bool:
    # amounts of different symbols are never compared (decision 2)
    return len({i.get("symbol") or "" for i in items}) > 1


def sort_rows(rows: List[Dict], sort: str = "newest", usd: str = "usd") -> List[Dict]:
    """`rows` in the order `sort` names; ties by newest time, then key. An unknown
    USD (None) is last in both directions; `usd` names the field USD orders use
    (`usd_at` for USD on the date, add-historical-usd decision 5)."""
    if sort == "newest":
        return sorted(rows, key=lambda r: _ts(r), reverse=True)     # stable: today's order
    tie = lambda r: (-_ts(r), r.get("key") or "")
    if sort == "oldest":
        return sorted(rows, key=lambda r: (_ts(r), r.get("key") or ""))
    sign = -1 if sort.endswith("_desc") else 1
    if sort.startswith("amount"):
        grp = _by_symbol(rows)
        return sorted(rows, key=lambda r: ((r.get("symbol") or "") if grp else "",
                                           sign * (r.get("value") or 0), *tie(r)))
    return sorted(rows, key=lambda r: (r.get(usd) is None, sign * (r.get(usd) or 0), *tie(r)))


def sort_groups(items: List[Dict], sort: str = "count", usd: str = "usd") -> List[Dict]:
    """Counterparty groups in the order `sort` names; `count` is today's order
    (most transfers first, then the earliest); ties by the latest transfer, then
    counterparty and direction."""
    if sort == "count":
        return items
    sign = 1 if sort.endswith("_asc") else -1
    base = sort[:-4] if sort.endswith("_asc") else sort
    tie = lambda g: (-_ts(g, "last"), g.get("counterparty") or "", g.get("direction") or "")
    if base == "count":
        return sorted(items, key=lambda g: (sign * g["count"], *tie(g)))
    if base == "last":
        return sorted(items, key=lambda g: (sign * _ts(g, "last"), g.get("counterparty") or "",
                                            g.get("direction") or ""))
    if base == "total":
        grp = _by_symbol(items)
        return sorted(items, key=lambda g: ((g.get("symbol") or "") if grp else "", sign * (g.get("total") or 0),
                                            *tie(g)))
    return sorted(items, key=lambda g: (g.get(usd) is None, sign * (g.get(usd) or 0), *tie(g)))


def chronology(rows: List[Dict], page: int = 1, per_page: int = 50, sort: str = "newest",
               usd: str = "usd") -> Dict:
    """One page of `rows`, newest first unless `sort` says otherwise."""
    return _page(sort_rows(rows, sort, usd), page, per_page, "rows")


def groups(rows: List[Dict]) -> List[Dict]:
    """Rows per (counterparty, direction, symbol), most transfers first, then
    the earliest. Amounts are added only within one symbol. CoinJoin rows and
    block rewards are left out, as in every counterparty view (specs
    coinjoin-detection, mining-pools)."""
    agg: Dict[tuple, Dict] = {}
    for r in rows:
        if not heuristics.is_payment(r):
            continue
        sym = r.get("symbol") or ""
        k = (r.get("counterparty") or "", r.get("direction"), sym)
        ts = r.get("timestamp") or 0
        g = agg.get(k)
        if g is None:
            g = agg[k] = {"counterparty": k[0], "direction": k[1], "count": 0, "total": 0.0,
                          "symbol": sym, "first": ts, "last": ts,
                          "cp_label": r.get("cp_label"), "cp_type": r.get("cp_type", "unknown"),
                          "cp_entity": r.get("cp_entity"), "keys": []}
        g["count"] += 1
        g["total"] += r.get("value") or 0
        g["first"], g["last"] = min(g["first"], ts), max(g["last"], ts)
        g["keys"].append(r["key"])
    return sorted(agg.values(), key=lambda g: (-g["count"], g["first"], g["counterparty"], g["direction"]))


def counterparty(rows: List[Dict], page: int = 1, per_page: int = 50, sort: str = "count",
                 usd_field: str = "usd") -> Dict:
    """One page of the counterparty groups of `rows`, in the order `sort` names."""
    gs = groups(rows)
    usd = {r["key"]: r["usd"] for r in rows if "usd" in r}
    if usd:
        for g in gs:
            # every row of a group has one symbol and so one price: known for all or none
            us = [usd.get(k) for k in g["keys"]]
            g["usd"] = None if any(u is None for u in us) else round(sum(us), 2)
    at = {r["key"]: (r["usd_at"], r.get("usd_at_approx")) for r in rows if "usd_at" in r}
    if at:
        for g in gs:
            # the sum of the rows' known USD on their dates; ≈ when one is approximate or unknown
            us = [at.get(k, (None, False)) for k in g["keys"]]
            known = [u for u, _ in us if u is not None]
            g["usd_at"] = round(sum(known), 2) if known else None
            g["usd_at_approx"] = bool(known) and (len(known) < len(us) or any(a for _, a in us))
    return _page(sort_groups(gs, sort, usd_field), page, per_page, "groups")


def _page(items: List, page: int, per_page: int, name: str) -> Dict:
    total = len(items)
    start = (page - 1) * per_page
    return {"total": total, "page": page, "per_page": per_page,
            "pages_total": math.ceil(total / per_page), name: items[start:start + per_page]}


def listing(rows: Iterable[Dict], address: str, chain: str, view: str = "chronology",
            page: int = 1, per_page: int = 50, direction: str = "both",
            only: Optional[str] = None, noise: str = "hide",
            asset: Optional[Dict] = None, sort: Optional[str] = None,
            native_price: Optional[float] = None, pricer=None, day_pricer=None) -> Dict:
    """Annotated and classified rows filtered by direction and counterparty, noise
    hidden (counted in `hidden` by reason) unless `noise="show"`, then sorted (`sort`,
    the view's default when None) and cut into a page.
    Noise is judged on the whole listing: what the address paid decides look-alikes.
    With `pricer` (a callable {contracts} -> {contract: price or None}, asked once for
    the contracts listed) each row gets `usd` at today's price: native rows at
    `native_price`, token rows at their contract's price, None when unknown
    (add-transfers-sorting decision 3). With `day_pricer` (a callable [(contract, day)]
    -> {(contract.lower(), day): (price or None, approximate)}) each row also gets
    `usd_at`, its value on the transfer's UTC day, and `usd_at_approx`; USD orders then
    use it (add-historical-usd decision 5). Nothing here fetches; the caller's pricers may."""
    out = classify(annotate(rows, address, chain), chain, asset)
    if direction in ("in", "out"):
        out = [r for r in out if r["direction"] == direction]
    if only:
        cp = chains.norm_addr(only, chain)
        out = [r for r in out if r["counterparty"] == cp]
    hidden = {n: sum(1 for r in out if r["noise"] == n) for n in NOISE}
    if noise != "show":
        out = [r for r in out if r["noise"] is None]
    if pricer is not None:
        tp = pricer(sorted({_contract(r) for r in out if _contract(r)})) or {}
        for r in out:
            c = _contract(r)
            p = tp.get(c) if c else native_price
            r["usd"] = None if p is None else round((r.get("value") or 0) * p, 2)
    field = "usd"
    if day_pricer is not None:
        field = "usd_at"
        want = sorted({(r.get("contract") or "", prices.day_of(r.get("timestamp"))) for r in out
                       if r.get("timestamp")}, key=lambda x: (x[0].lower(), x[1]))
        dp = (day_pricer(want) or {}) if want else {}
        for r in out:
            p, approx = (dp.get((_contract(r), prices.day_of(r.get("timestamp"))), (None, False))
                         if r.get("timestamp") else (None, False))
            r["usd_at"] = None if p is None else round((r.get("value") or 0) * p, 2)
            r["usd_at_approx"] = bool(approx) and p is not None
    if view == "counterparty":
        sort = sort or GROUP_SORTS[0]
        res = counterparty(out, page, per_page, sort, field)
    else:
        sort = sort or ROW_SORTS[0]
        res = chronology(out, page, per_page, sort, field)
    res["hidden"] = hidden
    res["sort"] = sort
    return res


# ---------------------------------------------------------------- saved investigation files
# The page checks an opened file in `readInvestigation`; `case add-graph` and
# `/api/case-graph` check it here the same way (add-graph-summaries decision 5), and the
# selftest feeds the same files to both. A file is untrusted: only the fields named
# below are accepted, of their kind, and the whole file is refused on the first fault.
INV_FORMATS = (1, 2)
INV_MAX_BYTES = 10_000_000
STR_MAX = 1000
NOTE_MAX = 2000
NODE_FIELDS = {"id": "s", "short": "s", "type": "s", "label": "s?", "root": "b", "terminal": "b", "level": "n",
               "deadend": "s", "confidence": "s", "method": "s", "kind": "s", "note": "s", "protocol": "s",
               "txids": "S", "risk": "n", "history_cut": "o", "others": "o"}
ARROW_FIELDS = {"from": "s", "to": "s", "value": "n", "tx": "n", "usd": "n?", "memo": "s"}
ROW_FIELDS = {"key": "s", "hash": "s?", "from": "s", "to": "s", "value": "n", "symbol": "s", "timestamp": "n?",
              "counterparty": "s?", "cp_type": "s?", "cp_label": "s?"}
# A heuristic link the investigator added (add-tornado-linking decision 8): drawn as a
# dashed arrow, never a transfer, so it counts toward addresses and not transfers.
HEUR_FIELDS = {"method": "s", "confidence": "s", "from": "s", "to": "s", "pool": "s", "deposit_tx": "s",
               "withdrawal_tx": "s", "value": "n", "symbol": "s"}
HEUR_CONFIDENCE = ("high", "medium", "low")


def heuristic_step(h, max_tx: int = 10_000) -> Dict:
    """A heuristic step's link checked and copied (raises InvestigationError)."""
    x = _shaped(h, HEUR_FIELDS, tuple(HEUR_FIELDS), "a heuristic link", max_tx)
    if not x["method"].startswith("tornado-") or x["confidence"] not in HEUR_CONFIDENCE or x["from"] == x["to"]:
        raise InvestigationError("a heuristic link has a bad method, confidence or ends")
    return x


class InvestigationError(ValueError):
    pass


def _str(v) -> bool:
    return isinstance(v, str) and len(v) <= STR_MAX


def _num(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _field_ok(kind: str, v, max_tx: int) -> bool:
    if kind == "s":
        return _str(v)
    if kind == "s?":
        return v is None or _str(v)
    if kind == "n":
        return _num(v)
    if kind == "n?":
        return v is None or _num(v)
    if kind == "b":
        return isinstance(v, bool)
    if kind == "S":
        return isinstance(v, list) and len(v) <= max_tx and all(_str(x) for x in v)
    if kind == "o":
        return isinstance(v, dict) and len(v) <= 20 and all(
            x is None or _str(x) or _num(x) or isinstance(x, bool) for x in v.values())
    return False


def _shaped(o, fields: Dict[str, str], need, what: str, max_tx: int) -> Dict:
    if not isinstance(o, dict):
        raise InvestigationError(f"{what} is not an object")
    out = {}
    for k, kind in fields.items():
        if k not in o:
            if k in need:
                raise InvestigationError(f"{what} has no {k}")
            continue
        if not _field_ok(kind, o[k], max_tx):
            raise InvestigationError(f"{what} has a bad {k}")
        out[k] = o[k]
    return out


def drawn(seed: str, steps: List[Dict], fanout: int) -> Dict:
    """What a journal draws (add-graph-summaries decision 1): {"addresses": set of drawn
    addresses, "summaries": {id: {address, direction, symbol, members: {cp: [value, tx]}}}}.

    Each step's counterparties not drawn before it (the seed, step 0's nodes, expanded
    addresses and earlier steps' drawn addresses are) are ranked per direction and
    symbol by total value, then address; the first `fanout` are drawn, the rest
    summarised. A summarised address drawn by anything else leaves its summary.
    The page's `journalGraph` applies the same rule."""
    shown = {seed}
    for s in steps:
        if s.get("auto"):
            shown.update(n["id"] for n in s["graph"]["nodes"])
        elif "expand" in s:
            shown.update(s["addresses"])
        elif "heuristic" in s:
            shown.update((s["heuristic"]["from"], s["heuristic"]["to"]))
    pending = []
    for i, s in enumerate(steps):
        if s.get("auto") or "expand" in s or "heuristic" in s:
            continue
        a = s["address"]
        shown.add(a)
        grp: Dict[tuple, Dict[str, list]] = {}
        for r in s["edges"]:
            out = r["from"] == a
            cp = r["to"] if out else r["from"]
            if cp == a:
                continue
            m = grp.setdefault(("out" if out else "in", r["symbol"]), {}).setdefault(cp, [0.0, 0])
            m[0] += r["value"] or 0
            m[1] += 1
        now = set()
        for (d, sym), members in grp.items():
            new = sorted(((cp, v) for cp, v in members.items() if cp not in shown),
                         key=lambda kv: (-kv[1][0], kv[0]))
            now.update(cp for cp, _ in new[:fanout])
            rest = {cp: v for cp, v in new[fanout:]}
            if rest:
                pending.append((f"summary:{i}:{a}:{d}:{sym}", a, d, sym, rest))
        shown |= now
    summaries = {}
    for sid, a, d, sym, rest in pending:
        members = {cp: v for cp, v in rest.items() if cp not in shown}
        if members:
            summaries[sid] = {"address": a, "direction": d, "symbol": sym, "members": members}
    return {"addresses": shown, "summaries": summaries}


def check_investigation(f, limits: Optional[Dict] = None, chain_names=None) -> Dict:
    """A saved investigation file (the parsed JSON) checked as the page checks it.

    `limits`: caps to hold it to (default: the maximum caps). Returns {chain, seed,
    asset, saved, fanout, steps, addresses, transfers, file} where `file` holds only
    the accepted fields; raises InvestigationError naming the first fault."""
    caps = limits or {k: hi for k, (_, hi) in LIMIT_RANGES.items()}
    max_nodes, max_tx = caps["nodes"], caps["transfers"]
    caps_text = f"the file exceeds the graph caps (at most {max_nodes} addresses and {max_tx} transfers)"
    if not isinstance(f, dict) or f.get("chainrecon_steps") not in INV_FORMATS \
            or isinstance(f.get("chainrecon_steps"), bool):
        raise InvestigationError("not a ChainRecon investigation file (format 1 or 2)")
    fmt = f["chainrecon_steps"]
    if f.get("chain") not in (chain_names or chains.ALL_CHAINS):
        raise InvestigationError("unknown chain")
    for k in ("asset", "seed"):
        if not _str(f.get(k)) or not f[k]:
            raise InvestigationError(f"the file has a bad {k}")
    if "saved" in f and not _str(f["saved"]):
        raise InvestigationError("the file has a bad saved")
    fanout = LIMITS["fanout"]
    if fmt == 2:
        lo, hi = LIMIT_RANGES["fanout"]
        fo = f.get("fanout")
        if isinstance(fo, bool) or not isinstance(fo, int) or not lo <= fo <= hi:
            raise InvestigationError("the file has a bad fanout")
        fanout = fo
    if not isinstance(f.get("steps"), list):
        raise InvestigationError("the file has no steps")
    rows = 0                                 # the caps first, on raw counts
    for s in f["steps"]:
        if not isinstance(s, dict):
            raise InvestigationError("a step is not an object")
        if s.get("auto"):
            g = s.get("graph")
            if not isinstance(g, dict) or not isinstance(g.get("nodes"), list) or not isinstance(g.get("edges"), list):
                raise InvestigationError("the auto trace step has no graph")
            if len(g["nodes"]) > max_nodes or len(g["edges"]) > max_tx:
                raise InvestigationError(caps_text)
        elif fmt == 2 and "expand" in s:
            if not isinstance(s.get("addresses"), list) or len(s["addresses"]) > max_nodes:
                raise InvestigationError("an expand step has bad addresses")
        elif fmt == 2 and "heuristic" in s:
            if not isinstance(s.get("heuristic"), dict):
                raise InvestigationError("a heuristic step has no link")
        else:
            if not isinstance(s.get("edges"), list):
                raise InvestigationError("a step has no edges")
            rows += len(s["edges"])
            if rows > max_tx:
                raise InvestigationError(caps_text)
    keys, steps = set(), []
    for i, s in enumerate(f["steps"]):
        if s.get("auto"):
            if i != 0:
                raise InvestigationError("only the first step can be an auto trace")
            g, ids = s["graph"], set()
            if not _str(s.get("address")):
                raise InvestigationError("the auto trace step has a bad address")
            if not _str(g.get("symbol")) or g.get("direction") not in ("in", "out"):
                raise InvestigationError("the auto trace has a bad symbol or direction")
            cuts = g.get("history_cut", [])
            if not isinstance(cuts, list) or len(cuts) > max_nodes or not all(
                    _field_ok("o", c, max_tx) and _str(c.get("address")) for c in cuts):
                raise InvestigationError("the auto trace has a bad history_cut")
            nodes = []
            for n in g["nodes"]:
                x = _shaped(n, NODE_FIELDS, ("id",), "a node", max_tx)
                if x["id"] in ids:
                    raise InvestigationError("a node is listed twice")
                ids.add(x["id"])
                nodes.append(x)
            edges = [_shaped(e, ARROW_FIELDS, ("from", "to", "value"), "an arrow", max_tx) for e in g["edges"]]
            steps.append({"auto": True, "address": s["address"],
                          "graph": {"symbol": g["symbol"], "direction": g["direction"],
                                    "history_cut": [dict(c) for c in cuts], "nodes": nodes, "edges": edges}})
            continue
        if fmt == 2 and "expand" in s:
            if not _str(s.get("expand")) or not s["expand"].startswith("summary:"):
                raise InvestigationError("an expand step has a bad summary id")
            if not s["addresses"] or not all(_str(a) for a in s["addresses"]):
                raise InvestigationError("an expand step has bad addresses")
            steps.append({"expand": s["expand"], "addresses": list(s["addresses"])})
            continue
        if fmt == 2 and "heuristic" in s:
            steps.append({"heuristic": heuristic_step(s["heuristic"], max_tx)})
            continue
        if not _str(s.get("address")):
            raise InvestigationError("a step has a bad address")
        if not s["edges"]:
            raise InvestigationError("a step has no transfers")
        edges = []
        for r in s["edges"]:
            x = _shaped(r, ROW_FIELDS, ("key", "from", "to", "value", "symbol"), "a transfer", max_tx)
            if x["key"] in keys:
                raise InvestigationError("a transfer is listed twice")
            keys.add(x["key"])
            edges.append({k: x.get(k) for k in ROW_FIELDS})
        if not isinstance(s.get("keys"), list) or s["keys"] != [r["key"] for r in edges]:
            raise InvestigationError("a step's keys do not match its transfers")
        steps.append({"address": s["address"], "keys": [r["key"] for r in edges], "edges": edges})
    d = drawn(f["seed"], steps, fanout)
    auto = steps[0]["graph"] if steps and steps[0].get("auto") else None
    n_nodes = len(d["addresses"]) + len(d["summaries"]) + (
        sum(1 for n in auto["nodes"] if _num((n.get("others") or {}).get("count"))
            and n["others"]["count"] > 0) if auto else 0)
    # as the page counts: an auto-trace arrow's tx, plus added rows not on such an arrow
    # (a row added on an auto arrow is listed with it, its total already counted)
    on_auto = {(e["from"], e["to"], auto["symbol"]) for e in auto["edges"]} if auto else set()
    n_tx = sum(1 for s in steps if not s.get("auto") and "expand" not in s and "heuristic" not in s for r in s["edges"]
               if (r["from"], r["to"], r["symbol"]) not in on_auto)
    n_tx += sum(int(e.get("tx") or 0) for e in auto["edges"]) if auto else 0
    if n_nodes > max_nodes or n_tx > max_tx:
        raise InvestigationError(caps_text)
    notes = f.get("notes", {})
    if not isinstance(notes, dict) or len(notes) > max_nodes:
        raise InvestigationError("the file has bad notes")
    kept = {}
    for a, t in notes.items():
        if not isinstance(t, str):
            raise InvestigationError("a note is not text")
        if len(t) > NOTE_MAX:
            raise InvestigationError(f"a note is longer than {NOTE_MAX} characters")
        if a not in d["addresses"]:
            raise InvestigationError("a note is for an address not on the graph")
        if t.strip():
            kept[a] = t
    out = {"chainrecon_steps": fmt, "chain": f["chain"], "asset": f["asset"], "seed": f["seed"],
           "steps": steps, "notes": kept}
    if fmt == 2:
        out["fanout"] = fanout
    if "saved" in f:
        out["saved"] = f["saved"]
    return {"chain": f["chain"], "seed": f["seed"], "asset": f["asset"], "saved": f.get("saved", ""),
            "fanout": fanout, "steps": len(steps), "addresses": n_nodes, "transfers": n_tx, "file": out}


# ---------------------------------------------------------------- groups
# Drawn addresses with one entity, or in one stored common-input cluster, drawn as one
# node (add-graph-groups decision 2). Derived at draw time from the drawn graph and the
# facts (`graphfacts.facts`), never stored; the page's `groupGraph` applies the same rule
# and the selftest compares the two. Caps are counted on the graph before grouping.
GROUP_MODES = ("none", "entity", "cluster")


def group_key(fact: Optional[Dict], mode: str, chain: str) -> Optional[str]:
    if not fact:
        return None
    if mode == "entity" and fact.get("entity") and fact["entity"].get("id"):
        return "entity:" + str(fact["entity"]["id"])
    if mode == "cluster" and fact.get("cluster") and fact["cluster"].get("id") is not None:
        return f"cluster:{chain}:{fact['cluster']['id']}"
    return None


def group_label(kind: str, fact: Dict, n: int) -> str:
    if kind == "entity":
        return f"{fact['entity'].get('name') or fact['entity']['id']} · {n} addresses"
    k = fact["cluster"]
    return (f"Cluster {k['id']} · {k.get('method') or 'common-input'}, {k.get('confidence') or '?'} · "
            f"{n} of {k.get('size')} on graph" + ("" if k.get("complete") else " · incomplete") + " · heuristic")


def group_graph(graph: Dict, facts: Dict[str, Dict], mode: str, chain: str, seed: str,
           ungrouped: Iterable[str] = ()) -> Dict:
    """The graph `{nodes, edges, …}` with grouped members replaced by group nodes.

    Members: drawn addresses that are not the seed and not summary nodes, whose fact
    gives a key for the mode; a key with at least two members (and not ungrouped)
    becomes the node `group:<key>`. Arrows are re-pointed at groups and joined per
    (from, to, symbol); an arrow inside one group is dropped and counted as internal."""
    if mode not in ("entity", "cluster"):
        return graph
    skip = set(ungrouped)
    by_key: Dict[str, List[str]] = {}
    for n in graph["nodes"]:
        if n["id"] == seed or n.get("sum") or n.get("type") == "summary":
            continue
        k = group_key(facts.get(n["id"]), mode, chain)
        if k and k not in skip:
            by_key.setdefault(k, []).append(n["id"])
    by_key = {k: v for k, v in by_key.items() if len(v) >= 2}
    if not by_key:
        return graph
    gid = {a: "group:" + k for k, ms in by_key.items() for a in ms}
    nodes = {n["id"]: n for n in graph["nodes"]}
    out_nodes, made = [], {}
    for n in graph["nodes"]:
        g = gid.get(n["id"])
        if not g:
            out_nodes.append(n)
            continue
        if g in made:
            continue
        k = g[len("group:"):]
        ms = by_key[k]
        first = facts[ms[0]]
        kind = mode
        made[g] = {"id": g, "group": {"key": k, "kind": kind, "members": list(ms), "internal_tx": 0,
                                      "internal": [], "entity": first.get("entity") if kind == "entity" else None,
                                      "cluster": first.get("cluster") if kind == "cluster" else None},
                   "short": group_label(kind, first, len(ms)), "label": None,
                   "type": (nodes[ms[0]].get("type") or "unknown") if kind == "entity" else "cluster",
                   "root": False, "level": min(nodes[a].get("level", 0) for a in ms)}
        out_nodes.append(made[g])
    arrows: Dict[tuple, Dict] = {}
    for e in graph["edges"]:
        f, t = gid.get(e["from"], e["from"]), gid.get(e["to"], e["to"])
        if f == t and f in made:
            made[f]["group"]["internal_tx"] += int(e.get("tx") or 0)
            made[f]["group"]["internal"].append(e)
            continue
        key = (f, t, e.get("symbol"))
        a = arrows.get(key)
        if a is None:
            arrows[key] = (e if f == e["from"] and t == e["to"] else
                           dict(e, **{"from": f, "to": t, "rows": list(e.get("rows") or []), "joined": 1}))
            continue
        a["value"] = round((a.get("value") or 0) + (e.get("value") or 0), 8)
        a["tx"] = int(a.get("tx") or 0) + int(e.get("tx") or 0)
        a["usd"] = (a["usd"] + e["usd"]) if a.get("usd") is not None and e.get("usd") is not None else None
        a["rows"] = a["rows"] + list(e.get("rows") or [])
        a["auto"] = bool(a.get("auto")) and bool(e.get("auto"))
        a["left"] = bool(a.get("left")) and bool(e.get("left"))
        a["joined"] += 1
    return dict(graph, nodes=out_nodes, edges=list(arrows.values()))


def to_graph(f: Dict, facts: Optional[Dict[str, Dict]] = None, group: str = "none") -> Dict:
    """A checked investigation file (`check_investigation(...)["file"]`) as the graph
    the exporters and the case file take: the page's `journalGraph` in Python — drawn
    addresses, summaries as `summary` nodes with their members, one arrow per (from, to,
    symbol) with its rows, levels by hop from the seed — then grouped when asked
    (add-graph-groups decision 5). Labels and types come from `facts`, else the rows."""
    facts = facts or {}
    seed, steps = f["seed"], f.get("steps") or []
    fanout = f.get("fanout") or LIMITS["fanout"]
    d = drawn(seed, steps, fanout)
    base = steps[0]["graph"] if steps and steps[0].get("auto") else None
    nodes: Dict[str, Dict] = {}
    arrows: Dict[tuple, Dict] = {}

    def node(a: str) -> Dict:
        if a not in nodes:
            nodes[a] = {"id": a, "short": render.shorten(a) if len(a) > 18 else a, "type": "unknown", "label": ""}
        return nodes[a]
    if base:
        for n in base["nodes"]:
            nodes[n["id"]] = dict(n)
        for e in base["edges"]:
            arrows[(e["from"], e["to"], base.get("symbol"))] = dict(e, symbol=base.get("symbol"), auto=True, rows=[])
    for a in sorted(d["addresses"]):
        node(a)
    where = {}
    for sid, s in d["summaries"].items():
        step_i = int(sid.split(":")[1])
        for m in s["members"]:
            where[(step_i, s["direction"], s["symbol"], m)] = sid
        value = round(sum(v[0] for v in s["members"].values()), 8)
        tx = sum(v[1] for v in s["members"].values())
        n = len(s["members"])
        nodes[sid] = {"id": sid, "sum": True, "type": "summary", "short": f"+{n} addresses",
                      "label": f"+{n} addresses", "members": sorted(s["members"]),
                      "summary": {"count": n, "value": value, "transfers": tx, "address": s["address"],
                                  "direction": s["direction"], "symbol": s["symbol"]}}
    for i, s in enumerate(steps):
        if s.get("auto") or "expand" in s:
            continue
        if "heuristic" in s:
            h = s["heuristic"]
            arrows[(h["from"], h["to"], "heuristic")] = {
                "from": h["from"], "to": h["to"], "symbol": h["symbol"], "value": h["value"], "tx": 0, "usd": None,
                "rows": [], "summary": False, "left": True, "kind": "heuristic", "method": h["method"],
                "confidence": h["confidence"], "heuristic": dict(h)}
            continue
        for r in s["edges"]:
            out = r["from"] == s["address"]
            cp = r["to"] if out else r["from"]
            sid = where.get((i, "out" if out else "in", r["symbol"], cp))
            frm = sid if sid and not out else r["from"]
            to = sid if sid and out else r["to"]
            if not sid and cp in nodes:
                c = nodes[cp]
                if c.get("type") in (None, "unknown") and not c.get("label") and r.get("cp_type"):
                    c["type"], c["label"] = r["cp_type"], r.get("cp_label") or ""
            a = arrows.setdefault((frm, to, r["symbol"]), {"from": frm, "to": to, "symbol": r["symbol"], "value": 0,
                                                           "tx": 0, "usd": None, "rows": [], "summary": bool(sid)})
            a["rows"].append(r)
    for a in arrows.values():
        if not a.get("auto") and not a.get("heuristic"):
            a["tx"] = len(a["rows"])
            a["value"] = round(sum(float(r.get("value") or 0) for r in a["rows"]), 8)
    for a, n in nodes.items():
        fa = facts.get(a)
        if fa and not n.get("sum") and fa.get("label"):
            n["type"], n["label"] = fa.get("type") or n.get("type"), fa["label"]
    # hop distance from the seed over the arrows: receivers right, senders left
    adj: Dict[str, List[tuple]] = {}
    for a in arrows.values():
        adj.setdefault(a["from"], []).append((a["to"], 1))
        adj.setdefault(a["to"], []).append((a["from"], -1))
    lv, queue = {seed: 0}, [seed]
    for x in queue:
        for y, dd in adj.get(x, []):
            if y not in lv:
                lv[y] = lv[x] + dd
                queue.append(y)
    node(seed)
    out_nodes = [dict(n, root=n["id"] == seed, level=lv.get(n["id"], 0)) for n in nodes.values()]
    g = {"nodes": out_nodes, "edges": list(arrows.values()), "symbol": base.get("symbol", "") if base else "",
         "direction": "out", "history_cut": (base or {}).get("history_cut") or []}
    return group_graph(g, facts, group, f["chain"], seed) if group in ("entity", "cluster") else g
