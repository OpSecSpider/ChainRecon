"""Export a traced fund-flow graph for the tools analysts already use.

    GEXF     — Gephi's own format, and the one to use with it: the layout,
               colours, sizes and edge thickness are in its viz: elements,
               which Gephi applies on open.
    GraphML  — yEd, Cytoscape (and Gephi): nodes keep their label, kind, hop and
               explorer link; edges their amount, USD value, transfer count and
               exchange memo, so a layout can be coloured and sized by them.
               Gephi also reads the layout and look from it: each node carries
               a position (the web UI's left-to-right flow, one column per hop),
               a size and the web UI's colour for its kind, and each edge a
               weight from its value, so the file opens as a readable picture
               instead of a scatter of black dots.
    CSV      — one row per edge with both ends' labels and kinds: Maltego's
               "Import Graph from Table" (map `from` and `to` to a
               cryptocurrency-address entity), Neo4j's LOAD CSV, a spreadsheet.

Both take the dict `trace.build_graph` returns, the same graph the web UI draws, or a
step graph turned into that shape (`steptrace.to_graph`). Every export carries what this
machine knows about each address — entity, stored cluster, risk (add-graph-groups
decision 5) — and the counterparties a trace left out as one `summary` node each.
"""
import csv
import io
import math
from collections import defaultdict
from typing import Dict, Optional, Tuple
from xml.sax.saxutils import quoteattr as _quoteattr

from chainrecon import chains, untrusted

# the web UI's colours for each kind of address; "unknown" is darker than the web
# UI's grey, which vanishes on Gephi's white background
COLORS = {"exchange": (63, 223, 135), "mixer": (196, 140, 255), "sanctioned": (255, 107, 96),
          "scam": (255, 107, 96), "bridge": (63, 216, 232), "dex": (77, 157, 255),
          "service": (77, 157, 255), "coinjoin": (240, 120, 200),
          "lightning-channel": (245, 185, 66), "xmr-atomic-swap": (255, 138, 61), "unknown": (96, 108, 128),
          "summary": (255, 200, 87), "cluster": (77, 157, 255)}
NOTABLE = {"exchange", "mixer", "sanctioned", "scam", "bridge", "coinjoin", "lightning-channel", "xmr-atomic-swap"}
X_STEP, Y_STEP = 360.0, 150.0

# x, y, size, r, g, b (nodes) and weight (edges) are the names Gephi's GraphML
# importer takes as position, size, colour and edge weight
NODE_KEYS = [("label", "string"), ("kind", "string"), ("hop", "int"), ("root", "boolean"),
             ("trail_ends", "boolean"), ("history_cut", "string"), ("chain", "string"),
             ("explorer", "string"),
             ("x", "float"), ("y", "float"), ("size", "float"), ("r", "int"), ("g", "int"), ("b", "int"),
             ("entity_id", "string"), ("entity_name", "string"), ("cluster_id", "string"),
             ("cluster_confidence", "string"), ("risk", "int"), ("risk_categories", "string"),
             ("count", "int"), ("value", "double"), ("transfers", "int"), ("members", "string"),
             ("patterns", "string")]
FACT_KEYS = ("entity_id", "entity_name", "cluster_id", "cluster_confidence", "risk", "risk_categories")
EDGE_KEYS = [("amount", "double"), ("symbol", "string"), ("usd", "double"), ("transfers", "int"),
             ("memo", "string"), ("weight", "double")]
CSV_HEAD = ["from", "from_label", "from_kind", "to", "to_label", "to_kind", "amount", "symbol",
            "usd", "transfers", "memo", "chain", "from_explorer", "to_explorer",
            "from_history_cut", "to_history_cut",
            # added by add-graph-groups after the existing columns, so old imports keep their positions
            "from_entity", "from_cluster", "from_risk", "to_entity", "to_cluster", "to_risk",
            # added by add-flow-patterns, after the others
            "from_patterns", "to_patterns"]

# Memos, labels and explorer names come from the chain or from imported datasets,
# where anyone can write "=HYPERLINK(...)" or "<script>": cells go through
# untrusted.csv, XML text through untrusted.xml (design.md decision 9).
csv_safe = untrusted.csv
escape = untrusted.xml


def quoteattr(v) -> str:
    return _quoteattr(untrusted.xml_text(v))


def _facts_attrs(f: dict) -> dict:
    ent, k = f.get("entity") or {}, f.get("cluster") or {}
    return {"entity_id": ent.get("id") or "", "entity_name": ent.get("name") or ent.get("id") or "",
            "cluster_id": "" if k.get("id") is None else str(k["id"]),
            "cluster_confidence": k.get("confidence") or "",
            "risk": f.get("risk"),
            "risk_categories": ", ".join(c.get("category", "") for c in f.get("risk_categories") or [])}


def _summary_node(n: dict, direction: str) -> tuple:
    """A traced node's `others` (counterparties left out by branching) as a node and an edge."""
    o = n["others"]
    who = "senders" if direction == "in" else "recipients"
    sid = f"others:{n['id']}:{direction}"
    node = {"id": sid, "type": "summary", "label": f"+{o.get('count', 0)} {who}", "short": f"+{o.get('count', 0)} {who}",
            "level": n.get("level", 0) + 1, "summary": {"count": o.get("count", 0), "value": o.get("value") or 0,
                                                       "transfers": o.get("tx") or 0}}
    a, b = (sid, n["id"]) if direction == "in" else (n["id"], sid)
    edge = {"from": a, "to": b, "value": o.get("value") or 0, "tx": o.get("tx") or 0, "usd": o.get("usd")}
    return node, edge


def _unsuppressed_label(address: str):
    from chainrecon.labels import chainabuse
    saved, chainabuse._SUPPRESS[0] = chainabuse._SUPPRESS[0], 0
    try:
        return chainabuse.label(address)
    finally:
        chainabuse._SUPPRESS[0] = saved


def prepare(graph: dict, chain: str, facts: Optional[Dict[str, dict]] = None) -> dict:
    """The graph with each address node's facts and the trace's left-out counterparties
    as summary nodes. Facts come from this machine's databases (graphfacts), never the
    network; `facts` given (a step graph's) are used as they are. Idempotent."""
    if graph.get("_prepared"):
        return graph
    from chainrecon import graphfacts
    nodes, edges = [dict(n) for n in graph.get("nodes", [])], list(graph.get("edges", []))
    addrs = [n["id"] for n in nodes if n.get("type") not in ("summary", "coinjoin") and not n.get("summary")
             and not n.get("group") and not str(n["id"]).startswith(("coinjoin:", "others:", "summary:", "group:"))]
    from chainrecon.labels import chainabuse
    with chainabuse.suppressed():
        # add-chainabuse-reports decision 6: exports carry nothing from Chainabuse — a node
        # labelled only by stored reports goes out unlabelled, its facts read without them
        got = dict(facts) if facts is not None else graphfacts.facts(chain, addrs)
        for n in nodes:
            if n["id"] not in addrs or not chainabuse.has(n["id"]):
                continue
            with_reports = _unsuppressed_label(n["id"])
            if with_reports and n.get("label") == with_reports["name"]:
                n.update(label="", type="unknown", risk_categories=[])
            if n["id"] in got:
                got[n["id"]] = graphfacts.facts(chain, [n["id"]])[n["id"]]
    extra_n, extra_e = [], []
    for n in nodes:
        if n["id"] in got:
            n["facts"] = _facts_attrs(got[n["id"]])
        if n.get("others") and (n["others"].get("count") or 0) > 0:
            sn, se = _summary_node(n, graph.get("direction", "out"))
            extra_n.append(sn)
            extra_e.append(se)
    return dict(graph, nodes=nodes + extra_n, edges=edges + extra_e, _prepared=True)


def layout(graph: dict) -> Dict[str, Tuple[float, float]]:
    """Positions like the web UI's: one column per hop from the investigated
    address, money flowing left to right, and each column ordered by where its
    nodes' neighbours one hop closer sit, so lines cross as little as possible."""
    level = {n["id"]: n.get("level", 0) for n in graph.get("nodes", [])}
    closer = defaultdict(list)                  # node -> its neighbours one hop nearer the root
    for e in graph.get("edges", []):
        a, b = e["from"], e["to"]
        if level.get(a, 0) < level.get(b, 0):
            closer[b].append(a)
        elif level.get(b, 0) < level.get(a, 0):
            closer[a].append(b)
    columns = defaultdict(list)
    for i, lv in level.items():
        columns[lv].append(i)
    y: Dict[str, float] = {}
    for lv in sorted(columns):
        def anchor(i):
            ys = [y[p] for p in closer[i] if p in y]
            return sum(ys) / len(ys) if ys else 0.0
        order = sorted(columns[lv], key=lambda i: (anchor(i), i))
        for j, i in enumerate(order):
            y[i] = (j - (len(order) - 1) / 2) * Y_STEP
    # traced backwards the hops run against the money: mirror, so arrows still point right
    sign = -1 if graph.get("direction") == "in" else 1
    return {i: (sign * lv * X_STEP, -y[i]) for i, lv in level.items()}


def _explorer(n: dict, chain: str) -> str:
    """A CoinJoin step is no address: link its first round transaction instead."""
    if n.get("type") == "coinjoin":
        return chains.tx_url(n["txids"][0], chain) if n.get("txids") else ""
    return chains.explorer_url(n["id"], chain)


def _kind(n: dict) -> str:
    """A dead end (spec trace-dead-ends) is an address whose kind is the heuristic's method."""
    return n.get("deadend") or n.get("type") or "unknown"


def _cut_attr(n: dict) -> str:
    """'5 pages, 5000 tx, 4982 dust, back to 2025-02-22' for a node whose history
    was cut at the page cap, else empty (add-evm-history-paging decision 5)."""
    c = n.get("history_cut")
    if not c:
        return ""
    back = f", back to {c['oldest_date']}" if c.get("oldest_date") else ""
    if c.get("token"):
        return f"{c['pages']} pages, {c['rows']} token transfers, {c['dust']} dust or fake{back}"
    return f"{c['pages']} pages, {c['rows']} tx, {c['dust']} dust{back}"


def _node_attrs(n: dict, chain: str, pos: Tuple[float, float]) -> dict:
    kind = _kind(n)
    r, g, b = COLORS.get(kind, COLORS["unknown"])
    size = 50.0 if n.get("root") else 36.0 if kind in NOTABLE else 28.0
    f = n.get("facts") or {}
    sm = n.get("summary") if isinstance(n.get("summary"), dict) else {}
    return {"label": n.get("label") or n.get("short") or n["id"], "kind": kind,
            "hop": n.get("level", 0), "root": bool(n.get("root")), "trail_ends": bool(n.get("terminal")),
            "history_cut": _cut_attr(n), "chain": chain, "explorer": "" if kind == "summary" else _explorer(n, chain),
            "x": round(pos[0], 1), "y": round(pos[1], 1), "size": size, "r": r, "g": g, "b": b,
            **{k: f.get(k) for k in FACT_KEYS},
            "count": sm.get("count"), "value": sm.get("value"), "transfers": sm.get("transfers"),
            "members": ", ".join(n.get("members") or (n.get("group") or {}).get("members") or []) or None,
            # flow patterns the address is centre or member of (spec flow-patterns): leads
            "patterns": ", ".join(n.get("patterns") or [])}


def _edge_attrs(e: dict, symbol: str) -> dict:
    value = e.get("usd") if e.get("usd") is not None else (e.get("value") or 0)
    return {"amount": e.get("value") or 0, "symbol": symbol, "usd": e.get("usd"),
            "transfers": e.get("tx") or 0, "memo": e.get("memo") or "",
            # thickness by order of magnitude, 0.5 ($1) to 3 ($1B): kept well under the node
            # sizes, or a large transfer's line covers the addresses it joins
            "weight": round(0.5 + 2.5 * min(1.0, math.log10(1 + abs(value)) / 9), 2)}


def _val(v, kind: str) -> str:
    if v is None:
        return ""
    if kind == "boolean":
        return "true" if v else "false"
    return escape(str(v))


def to_graphml(graph: dict, chain: str) -> str:
    """GraphML 1.0, directed: money flows along the edges."""
    graph = prepare(graph, chain)
    symbol = graph.get("symbol", "")
    pos = layout(graph)
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<graphml xmlns="http://graphml.graphdrawing.org/xmlns">']
    for k, t in NODE_KEYS:
        out.append(f'  <key id="n_{k}" for="node" attr.name="{k}" attr.type="{t}"/>')
    for k, t in EDGE_KEYS:
        out.append(f'  <key id="e_{k}" for="edge" attr.name="{k}" attr.type="{t}"/>')
    out.append(f'  <graph id={quoteattr("ChainRecon " + chain)} edgedefault="directed">')
    for n in graph.get("nodes", []):
        out.append(f'    <node id={quoteattr(n["id"])}>')
        for (k, t), v in zip(NODE_KEYS, _node_attrs(n, chain, pos[n["id"]]).values()):
            if v not in (None, ""):
                out.append(f'      <data key="n_{k}">{_val(v, t)}</data>')
        out.append("    </node>")
    for i, e in enumerate(graph.get("edges", [])):
        out.append(f'    <edge id="e{i}" source={quoteattr(e["from"])} target={quoteattr(e["to"])}>')
        for (k, t), v in zip(EDGE_KEYS, _edge_attrs(e, symbol).values()):
            if v not in (None, ""):
                out.append(f'      <data key="e_{k}">{_val(v, t)}</data>')
        out.append("    </edge>")
    out += ["  </graph>", "</graphml>", ""]
    return "\n".join(out)


def to_gexf(graph: dict, chain: str) -> str:
    """GEXF, Gephi's own format: the layout, colour, size and edge thickness go in
    its viz: elements, which Gephi always applies on open; the data rides along
    as attributes, ready for its filters and partitions."""
    graph = prepare(graph, chain)
    symbol = graph.get("symbol", "")
    pos = layout(graph)
    node_cols = [("kind", "string"), ("hop", "integer"), ("root", "boolean"), ("trail_ends", "boolean"),
                 ("history_cut", "string"), ("chain", "string"), ("explorer", "string"),
                 ("entity_id", "string"), ("entity_name", "string"), ("cluster_id", "string"),
                 ("cluster_confidence", "string"), ("risk", "integer"), ("risk_categories", "string"),
                 ("count", "integer"), ("value", "double"), ("transfers", "integer"), ("members", "string"),
                 ("patterns", "string")]
    edge_cols = [("amount", "double"), ("symbol", "string"), ("usd", "double"), ("transfers", "integer"),
                 ("memo", "string")]
    out = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<gexf xmlns="http://www.gexf.net/1.2draft" xmlns:viz="http://www.gexf.net/1.2draft/viz" '
           'version="1.2">',
           f'  <meta><creator>ChainRecon</creator><description>{escape(chain)} fund flow, '
           f'{escape(graph.get("direction", "out"))}</description></meta>',
           '  <graph defaultedgetype="directed" mode="static">',
           '    <attributes class="node">']
    out += [f'      <attribute id="{k}" title="{k}" type="{t}"/>' for k, t in node_cols]
    out += ['    </attributes>', '    <attributes class="edge">']
    out += [f'      <attribute id="{k}" title="{k}" type="{t}"/>' for k, t in edge_cols]
    out += ['    </attributes>', '    <nodes>']
    for n in graph.get("nodes", []):
        a = _node_attrs(n, chain, pos[n["id"]])
        out.append(f'      <node id={quoteattr(n["id"])} label={quoteattr(a["label"])}>')
        out.append("        <attvalues>" + "".join(
            f'<attvalue for="{k}" value={quoteattr(_val(a[k], t) if t == "boolean" else str(a[k]))}/>'
            for k, t in node_cols if a[k] is not None) + "</attvalues>")
        out.append(f'        <viz:size value="{a["size"]}"/>')
        out.append(f'        <viz:position x="{a["x"]}" y="{a["y"]}" z="0.0"/>')
        out.append(f'        <viz:color r="{a["r"]}" g="{a["g"]}" b="{a["b"]}" a="1.0"/>')
        out.append("      </node>")
    out += ['    </nodes>', '    <edges>']
    for i, e in enumerate(graph.get("edges", [])):
        a = _edge_attrs(e, symbol)
        label = f"{a['amount']:,.4f} {symbol}".rstrip()
        out.append(f'      <edge id="{i}" source={quoteattr(e["from"])} target={quoteattr(e["to"])} '
                   f'weight="{a["weight"]}" label={quoteattr(label)}>')
        out.append("        <attvalues>" + "".join(
            f'<attvalue for="{k}" value={quoteattr(str(a[k]))}/>' for k, _ in edge_cols
            if a[k] not in (None, "")) + "</attvalues>")
        out.append(f'        <viz:thickness value="{a["weight"]}"/>')
        out.append('        <viz:color r="200" g="205" b="215" a="1.0"/>')     # lighter than any node
        out.append("      </edge>")
    out += ['    </edges>', '  </graph>', '</gexf>', '']
    return "\n".join(out)


def to_csv(graph: dict, chain: str) -> str:
    """One row per edge, both ends described — what a link-analysis import wants."""
    graph = prepare(graph, chain)
    symbol = graph.get("symbol", "")
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_HEAD)
    for e in graph.get("edges", []):
        a, b = nodes.get(e["from"], {"id": e["from"]}), nodes.get(e["to"], {"id": e["to"]})
        ea = _edge_attrs(e, symbol)
        w.writerow([csv_safe(c) for c in (
            e["from"], a.get("label") or "", _kind(a),
            e["to"], b.get("label") or "", _kind(b),
            ea["amount"], symbol, "" if ea["usd"] is None else ea["usd"], ea["transfers"],
            ea["memo"], chain, "" if _kind(a) == "summary" else _explorer(a, chain),
            "" if _kind(b) == "summary" else _explorer(b, chain), _cut_attr(a), _cut_attr(b),
            *_csv_facts(a), *_csv_facts(b), ", ".join(a.get("patterns") or []), ", ".join(b.get("patterns") or []))])
    return buf.getvalue()


def _csv_facts(n: dict) -> tuple:
    f = n.get("facts") or {}
    return (f.get("entity_name") or "", f.get("cluster_id") or "", "" if f.get("risk") is None else f["risk"])


FORMATS = {"gexf": (to_gexf, "application/gexf+xml"), "graphml": (to_graphml, "application/graphml+xml"),
           "csv": (to_csv, "text/csv")}


def render(graph: dict, chain: str, fmt: str) -> str:
    if fmt not in FORMATS:
        raise ValueError(f"unknown export format '{fmt}' — use one of: {', '.join(FORMATS)}")
    return FORMATS[fmt][0](graph, chain)
