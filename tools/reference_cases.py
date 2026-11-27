"""Reference cases: real thefts replayed offline (spec reference-cases).

Each case lives in `tools/fixtures/cases/<case>/`:

* `case.json` — `incident` (an id in ChainRecon's hacks catalogue), seed, chain, window (`from`/`until`, UTC dates), trace parameters
  (`direction`, `depth`, `branching`), `sources`, cited `facts`, `truncated`
  (addresses the refresh tool cut at a cap) and free-text `notes`;
* `<address>.json` — that address's upstream history inside the window, trimmed:
  `{"txlist": [...], "txlistinternal": [...]}` (Etherscan) or `{"txs": [...]}`
  (mempool.space Esplora), design.md decision 1;
* `expected.json` — the trace output the owner accepted (decision 3).

Both `selftest.py` and `tools/refresh_reference_cases.py` use this module, so the
accepted output and the check cannot drift apart (decision 7). Nothing here
touches the network: `replayed()` makes every request fail and counts attempts.

The caller must hold ChainRecon's real `bitcoin.transfers` (selftest stubs it in
early sections and restores it before calling here).
"""
import contextlib
import difflib
import io
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent / "fixtures" / "cases"
OWN_FILES = ("case.json", "expected.json")
FACT_KINDS = ("root-type", "sends-to", "reaches-type", "fan-out", "reaches-any")
MAX_DEPTH, MAX_BRANCHING = 4, 5
FINDING_KEYS = ("address", "type", "kind", "method", "confidence", "label", "value_reached", "tx_count")
TREE_WIDTH = 200
ACCEPT_CMD = "python3 tools/refresh_reference_cases.py --expect {name}"

# requests attempted during the last replay (should stay empty)
NETWORK_CALLS = []
# addresses the last replay read that the case has not frozen (should stay empty)
MISSING = []


# ---------------------------------------------------------------- loading

def names(root: Path = ROOT):
    """Case names: folders holding a case.json."""
    return sorted(p.name for p in Path(root).iterdir() if (p / "case.json").is_file()) \
        if Path(root).is_dir() else []


def load(name: str, root: Path = ROOT) -> dict:
    d = Path(root) / name
    case = json.loads((d / "case.json").read_text(encoding="utf-8"))
    case["name"], case["dir"] = name, d
    return case


def key(address: str, chain: str) -> str:
    """How an address names its fixture file: EVM lowercase, others as they are."""
    return address.lower() if chain not in ("btc",) else address


def histories(case: dict) -> dict:
    """{address: upstream history} of every frozen address in the case."""
    out = {}
    for p in sorted(Path(case["dir"]).glob("*.json")):
        if p.name in OWN_FILES:
            continue
        out[key(p.stem, case["chain"])] = json.loads(p.read_text(encoding="utf-8"))
    return out


def day(s: str) -> int:
    return int(datetime.strptime(s, "%Y-%m-%d").replace(tzinfo=timezone.utc).timestamp())


def window(case: dict):
    """[start, end) in unix seconds; `until` is the window's last whole day."""
    return day(case["from"]), day(case["until"]) + 86400


def items(chain: str, data: dict):
    """(txid, unix time) of every frozen item of one address."""
    if chain == "btc":
        for tx in data.get("txs") or []:
            yield tx.get("txid"), int((tx.get("status") or {}).get("block_time") or 0)
    else:
        for part in ("txlist", "txlistinternal"):
            for tx in data.get(part) or []:
                yield tx.get("hash"), int(tx.get("timeStamp") or 0)


def problems(case: dict, data: dict = None) -> list:
    """What makes a case invalid (spec: cited and bounded): one line each."""
    out = []
    if not case.get("seed"):
        out.append("no seed address")
    inc = case.get("incident")
    if inc is not None:
        from chainrecon import hacks
        if not isinstance(inc, str) or inc not in hacks.ids():
            out.append(f"incident {inc!r} is not in the hacks catalogue (chainrecon hacks list)")
    if not [s for s in case.get("sources") or [] if (s or {}).get("url")]:
        out.append("no source for the seed address")
    if case.get("chain") not in ("eth", "btc"):
        out.append(f"chain {case.get('chain')!r} is not one reference cases support (eth, btc)")
    if case.get("direction", "out") not in ("out", "in"):
        out.append(f"direction {case.get('direction')!r}")
    if not 1 <= int(case.get("depth", 3)) <= MAX_DEPTH:
        out.append(f"depth {case.get('depth')} outside 1..{MAX_DEPTH}")
    if not 1 <= int(case.get("branching", 3)) <= MAX_BRANCHING:
        out.append(f"branching {case.get('branching')} outside 1..{MAX_BRANCHING}")
    for f in case.get("facts") or []:
        if f.get("kind") not in FACT_KINDS:
            out.append(f"fact of unknown kind {f.get('kind')!r}")
        if not f.get("source"):
            out.append(f"fact {f.get('kind')} has no source")
    try:
        start, end = window(case)
    except (KeyError, TypeError, ValueError):
        out.append("no valid window (from/until as YYYY-MM-DD)")
        return out
    for addr, hist in (histories(case) if data is None else data).items():
        for txid, t in items(case["chain"], hist):
            if not start <= t < end:
                out.append(f"{addr}: {txid} at {t} is outside the window {case['from']}..{case['until']}")
    return out


def incident_line(case: dict) -> str:
    """The case's incident as `hacks show` states it, or "" when the case names none.
    KeyError-free: an unknown id is reported by problems()."""
    from chainrecon import hacks
    inc = case.get("incident")
    rec = next((r for r in hacks.catalogue() if r["id"] == inc), None) if isinstance(inc, str) else None
    return f"incident   : {hacks.summary(rec)} ({rec['id']})" if rec else ""


# ---------------------------------------------------------------- replay

def _block(row):
    b = row.get("blockNumber")
    return int(b) if b not in (None, "") else None


def _page(rows, limit, sort, startblock=None, endblock=None):
    """One Etherscan list request over frozen rows (design.md decision 3): rows with
    startblock <= blockNumber <= endblock (both inclusive; a row without a block
    number is kept), ordered by block then time, at most min(limit, Etherscan's
    largest page) rows — the page size the live request asks."""
    from chainrecon.fetchers import etherscan
    lo = None if startblock is None else int(startblock)
    hi = None if endblock is None else int(endblock)
    kept = [r for r in rows or []
            if _block(r) is None or ((lo is None or _block(r) >= lo) and (hi is None or _block(r) <= hi))]
    kept.sort(key=lambda r: (_block(r) or 0, int(r.get("timeStamp") or 0)), reverse=(sort != "asc"))
    return kept[:max(1, min(int(limit), etherscan.MAX_OFFSET))]


@contextlib.contextmanager
def replayed(case: dict, data: dict = None, use_store: bool = False, fetch=None):
    """Fetchers answer from the case's frozen histories; every request fails.

    With `fetch(address) -> history` (the refresh tool), an address missing from
    `data` is fetched once and added to it, and requests are allowed.
    """
    import requests
    from chainrecon import chains, prices
    from chainrecon.fetchers import etherscan, bitcoin
    data = histories(case) if data is None else data
    chain = case["chain"]

    def of(address):
        k = key(address, chain)
        if k not in data and fetch is not None:
            data[k] = fetch(address)
        if k not in data and k not in MISSING and not chains.OFFLINE:
            MISSING.append(k)
        return data.get(k) or {}

    def get_txs(address, chain="eth", limit=1000, sort="desc", startblock=None, endblock=None):
        return _page(of(address).get("txlist"), limit, sort, startblock, endblock)

    def get_internal_txs(address, chain="eth", limit=1000, sort="desc", startblock=None, endblock=None):
        return _page(of(address).get("txlistinternal"), limit, sort, startblock, endblock)

    def raw_txs(address, max_txs=500, chain="btc"):
        txs = of(address).get("txs") or []
        return sorted(txs, key=lambda t: int((t.get("status") or {}).get("block_time") or 0),
                      reverse=True)[:max_txs]

    def no_network(*a, **k):
        NETWORK_CALLS.append(a[1] if len(a) > 1 else (a[0] if a else k.get("url")))
        raise requests.ConnectionError("network is not used in a reference-case replay")

    patches = [
        (etherscan, "get_txs", get_txs), (etherscan, "get_internal_txs", get_internal_txs),
        (etherscan, "get_token_txs", lambda *a, **k: []),
        (bitcoin, "raw_txs", raw_txs),
        # the Lightning index tells today's state, not the window's (design decision 2)
        (bitcoin, "lightning_channels", lambda txids: {}),
        (prices, "native_price", lambda chain="eth": None),
        (prices, "token_price", lambda *a, **k: None),
        (chains, "USE_STORE", use_store), (chains, "OFFLINE", False),
    ]
    if fetch is None:
        patches += [(requests, "get", no_network), (requests.Session, "request", no_network)]
    saved = [(obj, name, getattr(obj, name)) for obj, name, _ in patches]
    del NETWORK_CALLS[:]
    del MISSING[:]
    try:
        for obj, name, value in patches:
            setattr(obj, name, value)
        yield
    finally:
        for obj, name, value in saved:
            setattr(obj, name, value)


def tree_lines(tree) -> list:
    from rich.console import Console
    buf = io.StringIO()
    Console(file=buf, width=TREE_WIDTH, color_system=None, force_terminal=False,
            legacy_windows=False, highlight=False).print(tree)
    return [line.rstrip() for line in buf.getvalue().splitlines()]


def _finding(f: dict) -> dict:
    out = {k: f.get(k) for k in FINDING_KEYS if f.get(k) is not None}
    if isinstance(out.get("value_reached"), float):
        out["value_reached"] = round(out["value_reached"], 8)
    return out


def _graph(g: dict) -> dict:
    nodes = sorted([n["id"], n.get("type"), bool(n.get("terminal")),
                    n.get("deadend") or n.get("protocol"), n.get("level")] for n in g["nodes"])
    edges = sorted([e["from"], e["to"], round(float(e.get("value") or 0), 8), e.get("tx")]
                   for e in g["edges"])
    return {"nodes": nodes, "edges": edges}


def run(case: dict, data: dict = None, fetch=None, use_store: bool = False, offline: bool = False) -> dict:
    """Trace the case over its frozen data: what `trace`, case files and /api/trace show.

    `use_store` keeps what is read in the local store; `offline` then answers
    from the store only, as `--offline` does (the fetchers are not asked).
    """
    from chainrecon import trace, chains
    from chainrecon.labels import labels
    seed, chain = case["seed"], case["chain"]
    direction = case.get("direction", "out")
    depth, branching = int(case.get("depth", 3)), int(case.get("branching", 3))
    with replayed(case, data, use_store=use_store, fetch=fetch):
        chains.OFFLINE = offline
        tree, findings = trace.build(seed, chain, depth, branching, None, direction)
        graph = trace.build_graph(seed, chain, depth, branching, None, direction)
        flows = chains.flows(seed, chain, 1000, direction)
        seed_type = labels.type_of(seed)
    return {"tree": tree_lines(tree),
            "findings": sorted((_finding(f) for f in findings),
                               key=lambda f: json.dumps(f, sort_keys=True)),
            "graph": _graph(graph),
            "flows": [[to, val, cnt] for to, val, cnt in flows],
            "seed_type": seed_type, "network_calls": list(NETWORK_CALLS), "missing": list(MISSING)}


def accepted(result: dict) -> dict:
    """The part of a result kept in expected.json."""
    return {k: result[k] for k in ("tree", "findings", "graph")}


def text(acc: dict) -> list:
    """Line form of accepted output, for diffs."""
    lines = list(acc.get("tree") or [])
    lines.append("-- findings")
    lines += [json.dumps(f, sort_keys=True, ensure_ascii=False) for f in acc.get("findings") or []]
    lines.append("-- graph nodes")
    lines += [json.dumps(n, ensure_ascii=False) for n in (acc.get("graph") or {}).get("nodes") or []]
    lines.append("-- graph edges")
    lines += [json.dumps(e, ensure_ascii=False) for e in (acc.get("graph") or {}).get("edges") or []]
    return lines


def expected(case: dict):
    p = Path(case["dir"]) / "expected.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None


def diff(case: dict, result: dict) -> list:
    """Changed lines against expected.json (empty when equal)."""
    exp = expected(case)
    if exp is None:
        return ["no expected.json yet — " + ACCEPT_CMD.format(name=case["name"])]
    return list(difflib.unified_diff(text(exp), text(accepted(result)),
                                     "expected.json", "replay", lineterm="", n=1))


def accept(case: dict, result: dict) -> Path:
    p = Path(case["dir"]) / "expected.json"
    p.write_text(json.dumps(accepted(result), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return p


# ---------------------------------------------------------------- facts

def facts(case: dict, result: dict) -> list:
    """[(fact, ok, detail)] for every cited fact of the case (design decision 4)."""
    chain = case["chain"]
    norm = (lambda a: a.lower()) if chain != "btc" else (lambda a: a)
    flows = {norm(to): val for to, val, _ in result["flows"]}
    nodes = {n[0]: n for n in result["graph"]["nodes"]}
    out = []
    for f in case.get("facts") or []:
        k = f.get("kind")
        if k == "root-type":
            ok, detail = result["seed_type"] == f["type"], f"seed type {result['seed_type']}"
        elif k == "sends-to":
            missing = [a for a in f["addresses"] if norm(a) not in flows]
            ok, detail = not missing, f"missing {missing}" if missing else f"all {len(f['addresses'])} paid"
        elif k == "reaches-type":
            hit = [x["address"] for x in result["findings"] if x.get("type") == f["type"]] + \
                  [n[0] for n in nodes.values() if n[1] == f["type"] and n[2]]
            ok, detail = bool(hit), f"reached {sorted(set(hit))[:3]}" if hit else "not reached"
        elif k == "fan-out":
            n = sum(1 for v in flows.values() if f["min"] <= v <= f["max"])
            ok, detail = n >= f["at_least"], f"{n} counterparties of {f['min']}..{f['max']}"
        elif k == "reaches-any":
            hit = [a for a in f["addresses"] if norm(a) in nodes]
            ok, detail = bool(hit), f"reached {hit[:3]}" if hit else "none reached"
        else:
            ok, detail = False, f"unknown kind {k!r}"
        out.append((f, ok, detail))
    return out
