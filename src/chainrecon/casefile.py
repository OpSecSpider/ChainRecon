"""A case as a file to hand over: its addresses, notes and step graphs (add-graph-groups).

`chainrecon case export NAME` writes <NAME>-case.json, <NAME>-case.html and, with the
`pdf` extra, <NAME>-case.pdf. Unlike `report`, nothing is traced or fetched: the case
file, the label database and `transfers.sqlite` are all it reads, so `--offline`
changes nothing. Labels, entities and clusters are this machine's at export time and
the files say so with the date.

The HTML follows report.py: one file, no script but the inert JSON block, a
Content-Security-Policy, every chain-derived or imported text escaped, links only to
http(s) explorers. Bounds: at most MAX_ROWS transfers per graph in HTML and PDF (the
JSON holds all); the PDF draws a graph of at most PDF_MAX_NODES drawn nodes.
Largest structure: one stored graph (≤ 10 MB) at a time with its facts.
"""
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from chainrecon import __version__, chains, graphfacts, steptrace, untrusted
from chainrecon import case as case_mod
from chainrecon.labels import domains as domains_mod

MAX_ROWS = 1000
PDF_MAX_NODES = 150
FORMAT = 1
CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"

_e = untrusted.html


def _safe_url(u: str) -> str:
    u = str(u or "")
    return u if u.lower().startswith(("https://", "http://")) else "#"


def _when(ts) -> str:
    try:
        return datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    except (TypeError, ValueError, OverflowError, OSError):
        return str(ts or "—")


def _amount(v) -> str:
    try:
        return f"{float(v):,.8f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return "—"


def _choose(case: dict, numbers: Optional[List[int]]) -> List[dict]:
    have = {g.get("n"): g for g in case.get("graphs") or [] if isinstance(g, dict)
            and isinstance(g.get("n"), int) and not isinstance(g.get("n"), bool)}
    if not numbers:
        return [have[n] for n in sorted(have)]
    out = []
    for n in numbers:
        if n not in have:
            raise case_mod.CaseError(f"graph {n}: case {case.get('name')} has no graph {n}")
        out.append(have[n])
    return out


def _transfers(f: dict) -> List[dict]:
    """Every transfer of a stored graph: the rows of its steps, then an auto trace's arrows."""
    rows = []
    for s in f.get("steps") or []:
        if s.get("auto"):
            for e in s["graph"]["edges"]:
                rows.append({"from": e["from"], "to": e["to"], "value": e.get("value"),
                             "symbol": s["graph"].get("symbol"), "tx": e.get("tx"), "auto": True})
        elif "expand" not in s:
            rows += [dict(r) for r in s["edges"]]
    return rows


def graph_patterns(chain: str, rows: List[dict], drawn: List[str]) -> dict:
    """The seven flow patterns over a stored graph's transfers (spec flow-patterns): every
    drawn address may be a centre. Local only — labels for services, no request."""
    from chainrecon import patterns
    norm = lambda a: chains.norm_addr(a or "", chain)
    own = [dict(r, **{"from": norm(r.get("from")), "to": norm(r.get("to"))}) for r in rows]
    return patterns.detect(own, centres={norm(a) for a in drawn}, graph=True,
                           is_service=lambda a: patterns.is_service(a, chain))


def graph_data(entry: dict, group: str = "none") -> dict:
    """One stored graph checked again, drawn, with facts for its drawn and summarised addresses."""
    try:
        r = steptrace.check_investigation(entry.get("graph"))
    except steptrace.InvestigationError as e:
        raise case_mod.CaseError(f"graph {entry.get('n')}: {e}")
    f = r["file"]
    plain = steptrace.to_graph(f)
    addrs = [n["id"] for n in plain["nodes"] if not n.get("sum")]
    members = [m for n in plain["nodes"] if n.get("sum") for m in n.get("members") or []]
    facts = graphfacts.facts(f["chain"], addrs + members)
    for n in plain["nodes"]:          # no local label: the one the saved rows carried (what the page showed)
        fa = facts.get(n["id"])
        if fa is not None and not fa.get("label") and n.get("label") and not n.get("sum"):
            facts[n["id"]] = dict(fa, label=n["label"], type=n.get("type") or fa.get("type"),
                                  label_from="the saved graph")
    drawn = steptrace.to_graph(f, facts, group)
    summaries = []
    for n in plain["nodes"]:
        if n.get("sum"):
            s = n["summary"]
            summaries.append({"id": n["id"], "address": s["address"], "direction": s["direction"],
                              "symbol": s["symbol"], "count": s["count"], "value": s["value"],
                              "members": [{"address": m, "label": (facts.get(m) or {}).get("label")}
                                          for m in n["members"]]})
    return {"n": entry.get("n"), "title": entry.get("title") or "", "added": entry.get("added"),
            "chain": f["chain"], "asset": f["asset"], "seed": f["seed"], "saved": f.get("saved") or "",
            "addresses": r["addresses"], "transfers": r["transfers"], "steps": r["steps"],
            "fanout": f.get("fanout"), "group": group, "notes": dict(f.get("notes") or {}),
            "facts": facts, "drawn": drawn, "summaries": summaries, "rows": _transfers(f),
            "patterns": _patterns_json(graph_patterns(f["chain"], _transfers(f), addrs))}


def _patterns_json(res: dict) -> dict:
    from chainrecon import patterns, render
    return dict(patterns.as_json(res, render.shorten), rules={m: patterns.describe({"method": m, "rule": r})
                                                               for m, r in patterns.RULES.items()})


def places(case: dict, numbers: Optional[List[int]] = None) -> List[dict]:
    """Every address the case holds, with where: its address list, then the drawn
    and summarised addresses of its step graphs (a graph that fails its check is
    skipped here; `collect` reports it). What "Incidents touched" looks at."""
    out = [{"address": a.get("address", ""), "chain": a.get("chain", ""),
            "where": f"case address ({a.get('role') or 'other'})"}
           for a in case.get("addresses") or [] if isinstance(a, dict)]
    try:
        chosen = _choose(case, numbers)
    except case_mod.CaseError:
        chosen = []
    for g in chosen:
        try:
            f = steptrace.check_investigation(g.get("graph"))["file"]
        except steptrace.InvestigationError:
            continue
        for n in steptrace.to_graph(f)["nodes"]:
            ids = (n.get("members") or []) if n.get("sum") else [n["id"]]
            out += [{"address": a, "chain": f["chain"], "where": f"graph {g.get('n')}"} for a in ids]
    return out


def incidents(case: dict, numbers: Optional[List[int]] = None) -> dict:
    """add-hacks-catalogue decision 4: the incidents the case's addresses touch."""
    from chainrecon import hacks
    return dict(hacks.touched(places(case, numbers)), note=hacks.CASE_NOTE)


CHAINABUSE_NOTE = ("Victim reports stored on this machine from Chainabuse (chainabuse.com), asked with the "
                   "investigator's own key: count, categories, dates, reported losses and links to each report. "
                   "Report texts are not copied here; open the links. A report is a claim by the person who "
                   "made it; \"trusted\" means Chainabuse registered the reporter as a trusted contributor.")
CHAINABUSE_MAX_LINKS = 50


def chainabuse_reports(case: dict, numbers: Optional[List[int]] = None) -> dict:
    """add-chainabuse-reports decision 6: the stored answers for the case's addresses —
    never descriptions, never a request."""
    from chainrecon.labels import chainabuse
    rows = []
    for p in places(case, numbers):
        a = p["address"]
        if not a or any(r["query"] == chainabuse.query_key(a) for r in rows):
            continue
        f = chainabuse.fact(a)
        if not f:
            continue
        rows.append({"address": a, "chain": p["chain"], "where": p["where"], "query": f["query"],
                     "line": f["line"], "asked": f["asked"], "count": f["count"], "shown": f["shown"],
                     "categories": [list(c) for c in f["categories"]], "trusted": f["trusted"],
                     "checked": f["checked"], "losses": [list(x) for x in f["losses"]],
                     "first": f["first"], "last": f["last"], "links": f["links"][:CHAINABUSE_MAX_LINKS]})
    return {"addresses": rows, "note": CHAINABUSE_NOTE}


def _losses_text(losses) -> str:
    return ", ".join(f"{amt:,.6g} {asset}" for asset, amt in losses)


def collect(name: str, numbers: Optional[List[int]] = None, group: str = "none") -> dict:
    """Everything the case file shows; CaseError (nothing written) on any fault."""
    if group not in steptrace.GROUP_MODES:
        raise case_mod.CaseError(f"--group must be one of: {', '.join(steptrace.GROUP_MODES)}")
    case = case_mod.load(name)
    chosen = _choose(case, numbers)
    graphs = [graph_data(g, group) for g in chosen]
    by_chain: Dict[str, List[str]] = {}
    for a in case.get("addresses") or []:
        by_chain.setdefault(a.get("chain", ""), []).append(a.get("address", ""))
    afacts = {c: graphfacts.facts(c, al) for c, al in by_chain.items() if c in chains.ALL_CHAINS}
    addresses = [dict(a, facts=(afacts.get(a.get("chain")) or {}).get(a.get("address")))
                 for a in case.get("addresses") or []]
    as_of = graphfacts.as_of()
    return {"chainrecon_case_file": FORMAT, "tool": f"ChainRecon {__version__}",
            "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "facts_as_of": as_of or datetime.now(timezone.utc).strftime("%Y-%m-%d"),
            "facts_note": "labels, entities and clusters as on this machine on "
                          + (as_of or datetime.now(timezone.utc).strftime("%Y-%m-%d"))
                          + ("" if as_of else " (no label datasets imported)"),
            "case": {"name": case.get("name"), "created": case.get("created"), "updated": case.get("updated"),
                     "addresses": addresses, "notes": case.get("notes") or []},
            "group": group, "graphs": graphs,
            # add-phishing-domains decision 8: sites named in the notes, from the local list
            "domains": domains_mod.case_domains(case),
            # add-hacks-catalogue decision 4: incidents the case's addresses touch (context only)
            "incidents": incidents(case, numbers),
            # add-chainabuse-reports decision 6: stored reports, links only
            "chainabuse": chainabuse_reports(case, numbers)}


# ------------------------------------------------------------------ HTML

_COLOUR = {"exchange": "#15803d", "mixer": "#7c3aed", "sanctioned": "#b91c1c", "scam": "#b91c1c",
           "bridge": "#0891b2", "dex": "#2563eb", "service": "#2563eb", "coinjoin": "#db2777",
           "summary": "#b45309", "cluster": "#2563eb", "unknown": "#64748b"}


def _name(n: dict) -> str:
    if n.get("group") or n.get("sum"):
        return n.get("short") or n["id"]
    return n.get("label") or ("subject" if n.get("root") else "unlabelled")


def svg(g: dict, chain: str) -> str:
    """Layered left-to-right drawing: one column per hop from the seed (senders left)."""
    nodes = g["nodes"]
    if not nodes:
        return "<p class='muted'>Nothing to draw.</p>"
    W, H, COL, ROW, PAD = 230, 46, 300, 70, 20
    lo = min(n.get("level", 0) for n in nodes)
    cols: Dict[int, List[dict]] = {}
    for n in nodes:
        cols.setdefault(n.get("level", 0) - lo, []).append(n)
    ypos: Dict[str, float] = {}
    for c in sorted(cols):
        def parent_y(n):
            ys = [ypos[e["from"]] for e in g["edges"] if e["to"] == n["id"] and e["from"] in ypos]
            ys += [ypos[e["to"]] for e in g["edges"] if e["from"] == n["id"] and e["to"] in ypos]
            return (sum(ys) / len(ys) if ys else 0, n["id"])
        cols[c].sort(key=parent_y)
        for i, n in enumerate(cols[c]):
            ypos[n["id"]] = i
    tallest = max(len(v) for v in cols.values())
    width, height = PAD * 2 + (max(cols) + 1) * COL - (COL - W), PAD * 2 + tallest * ROW
    xy = {}
    for c, ns in cols.items():
        top = PAD + (tallest - len(ns)) * ROW / 2
        for i, n in enumerate(ns):
            xy[n["id"]] = (PAD + c * COL, top + i * ROW)
    out = [f'<svg viewBox="0 0 {width} {height}" width="{width}" role="img" aria-label="Step graph" '
           'xmlns="http://www.w3.org/2000/svg"><defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" '
           'markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
           'fill="#94a3b8"/></marker></defs>']
    for e in g["edges"]:
        if e["from"] not in xy or e["to"] not in xy:
            continue
        (x1, y1), (x2, y2) = xy[e["from"]], xy[e["to"]]
        fwd = x2 >= x1
        sx, tx = (x1 + W, x2) if fwd else (x1, x2 + W)
        sy, ty = y1 + H / 2, y2 + H / 2
        mid = (sx + tx) / 2
        dash = ' stroke-dasharray="5 4"' if e.get("summary") else ""
        out.append(f'<path d="M{sx},{sy} C{mid},{sy} {mid},{ty} {tx - (2 if fwd else -2)},{ty}" fill="none" '
                   f'stroke="#94a3b8" stroke-width="1.5"{dash} marker-end="url(#arr)"/>')
        n_tx = max(int(e.get("tx") or 0), len(e.get("rows") or []))
        label = f"{_amount(e.get('value'))} {e.get('symbol') or g.get('symbol') or ''} · {n_tx} tx"
        out.append(f'<text x="{mid}" y="{(sy + ty) / 2 - 5}" text-anchor="middle" class="edge">{_e(label)}</text>')
    for n in nodes:
        x, y = xy[n["id"]]
        kind = "summary" if n.get("sum") else n.get("type") or "unknown"
        colour = _COLOUR.get(kind, _COLOUR["unknown"])
        dash = ' stroke-dasharray="5 4"' if n.get("sum") or (n.get("group") or {}).get("kind") == "cluster" else ""
        name = _name(n)
        sub = n.get("short") if not (n.get("group") or n.get("sum")) else (
            "heuristic group" if (n.get("group") or {}).get("kind") == "cluster" else
            "entity group" if n.get("group") else "summary")
        box = (f'<title>{_e(name + chr(10) + n["id"])}</title>'
               f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="8" fill="{colour}" fill-opacity="0.10" '
               f'stroke="{colour}" stroke-width="{3 if n.get("root") else 1.4}"{dash}/>'
               f'<text x="{x + 10}" y="{y + 19}" class="nname">{_e(name[:34])}</text>'
               f'<text x="{x + 10}" y="{y + 36}" class="naddr">{_e(str(sub)[:36])}</text>')
        if n.get("sum") or n.get("group"):
            out.append(f"<g>{box}</g>")
        else:
            out.append(f'<a href="{_e(_safe_url(chains.explorer_url(n["id"], chain)))}" target="_blank" '
                       f'rel="noopener">{box}</a>')
    out.append("</svg>")
    return "".join(out)


_CSS = """
:root{--fg:#0f172a;--muted:#64748b;--line:#e2e8f0;--bg:#fff;--card:#f8fafc}
@media (prefers-color-scheme:dark){:root{--fg:#e2e8f0;--muted:#94a3b8;--line:#334155;--bg:#0b1120;--card:#111827}}
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--fg);background:var(--bg);
 max-width:1100px;margin:0 auto;padding:24px 16px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:19px;margin:30px 0 10px;border-bottom:1px solid var(--line);padding-bottom:4px}
h3{font-size:16px;margin:20px 0 8px}.muted{color:var(--muted)}
.mono{font-family:ui-monospace,Consolas,monospace;font-size:13px;word-break:break-all}
.box{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:10px 0}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}td.num{text-align:right;white-space:nowrap}
.graph{overflow-x:auto;border:1px solid var(--line);border-radius:10px;padding:8px;background:var(--card)}
svg text{fill:var(--fg);font-family:system-ui,sans-serif}svg .edge{font-size:11px;fill:var(--muted)}
svg .nname{font-size:12px;font-weight:600}svg .naddr{font-size:11px;font-family:ui-monospace,Consolas,monospace}
a{color:#2563eb}.pill{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;border:1px solid var(--line)}
.note{white-space:pre-wrap}
@media print{:root{--fg:#000;--muted:#444;--line:#bbb;--bg:#fff;--card:#fff}body{max-width:none;padding:0}
 .graph{overflow:visible}a{color:inherit;text-decoration:none}}
"""


def _addr_link(a: str, chain: str) -> str:
    return (f'<a class="mono" href="{_e(_safe_url(chains.explorer_url(a, chain)))}" target="_blank" '
            f'rel="noopener">{_e(a)}</a>')


def _facts_cells(f: Optional[dict]) -> str:
    f = f or {}
    ent = (f.get("entity") or {})
    k = f.get("cluster") or {}
    cl = (f"cluster {k['id']} · {k.get('size')} addresses · {k.get('confidence')}"
          + ("" if k.get("complete") else " · incomplete") + " (heuristic)") if k else ""
    cats = ", ".join(c.get("category", "") for c in f.get("risk_categories") or [])
    return (f"<td>{_e(f.get('label') or '')}{' <span class=pill>' + _e(f.get('type')) + '</span>' if f.get('type') not in (None, 'unknown') else ''}</td>"
            f"<td>{_e(ent.get('name') or ent.get('id') or '')}</td><td>{_e(cl)}</td>"
            f"<td class='num'>{_e(f.get('risk') if f.get('risk') is not None else '')}</td><td>{_e(cats)}</td>")


def _graph_html(g: dict, json_name: str) -> List[str]:
    c = g["chain"]
    P = [f"<h2>Graph {_e(g['n'])}{(' — ' + _e(g['title'])) if g['title'] else ''}</h2>",
         f"<p class='muted'>chain {_e(c)} · asset {_e(g['asset'])} · seed <span class='mono'>{_e(g['seed'])}</span> · "
         f"saved {_e(g['saved'] or '—')} · added to the case {_e(_when(g['added']))} · {_e(g['addresses'])} addresses · "
         f"{_e(g['transfers'])} transfers · {_e(g['steps'])} steps"
         + (f" · grouped by {_e(g['group'])}" if g["group"] != "none" else "") + "</p>",
         f"<div class='graph'>{svg(g['drawn'], c)}</div>"]
    if g["notes"]:
        P.append("<h3>Notes on addresses</h3><table><tr><th>address</th><th>note</th></tr>")
        P += [f"<tr><td>{_addr_link(a, c)}</td><td class='note'>{_e(t)}</td></tr>" for a, t in g["notes"].items()]
        P.append("</table>")
    P += _patterns_html(g.get("patterns") or {})
    drawn_ids = [n["id"] for n in g["drawn"]["nodes"] if not n.get("sum") and not n.get("group")]
    grouped = [m for n in g["drawn"]["nodes"] if n.get("group") for m in n["group"]["members"]]
    P.append("<h3>Addresses on the graph</h3><table><tr><th>address</th><th>label</th><th>entity</th>"
             "<th>cluster</th><th class='num'>risk</th><th>risk categories</th></tr>")
    for a in drawn_ids + grouped:
        P.append(f"<tr><td>{_addr_link(a, c)}</td>{_facts_cells(g['facts'].get(a))}</tr>")
    P.append("</table>")
    groups = [n for n in g["drawn"]["nodes"] if n.get("group")]
    if groups:
        P.append("<h3>Groups</h3>")
        for n in groups:
            P.append(f"<div class='box'><b>{_e(n['short'])}</b><br><span class='muted'>"
                     + ("addresses that co-signed inputs — likely one wallet, not certain"
                        if n["group"]["kind"] == "cluster" else "the entity each address's own label names")
                     + f"; {_e(n['group']['internal_tx'])} transfers between them</span><br>"
                     + " ".join(f"<span class='mono'>{_e(m)}</span>" for m in n["group"]["members"]) + "</div>")
    if g["summaries"]:
        P.append("<h3>Summaries (addresses not drawn one by one)</h3>")
        for s in g["summaries"]:
            P.append(f"<div class='box'><b>+{_e(s['count'])} addresses</b> · {_e(s['direction'])} of "
                     f"<span class='mono'>{_e(s['address'])}</span> · {_e(_amount(s['value']))} {_e(s['symbol'])}<br>"
                     + "<br>".join(f"{_addr_link(m['address'], c)}{(' — ' + _e(m['label'])) if m['label'] else ''}"
                                   for m in s["members"]) + "</div>")
    rows = g["rows"]
    P.append("<h3>Transfers</h3><table><tr><th>time</th><th>from</th><th>to</th><th class='num'>value</th>"
             "<th>transaction</th></tr>")
    for r in rows[:MAX_ROWS]:
        tx = (f'<a class="mono" href="{_e(_safe_url(chains.tx_url(r["hash"], c)))}" target="_blank" rel="noopener">'
              f'{_e(str(r["hash"])[:18])}…</a>' if r.get("hash") else
              f"<span class='muted'>auto trace: {_e(r.get('tx'))} tx</span>")
        P.append(f"<tr><td>{_e(_when(r['timestamp']) if r.get('timestamp') else '—')}</td>"
                 f"<td class='mono'>{_e(r['from'])}</td><td class='mono'>{_e(r['to'])}</td>"
                 f"<td class='num'>{_e(_amount(r.get('value')))} {_e(r.get('symbol') or '')}</td><td>{tx}</td></tr>")
    P.append("</table>")
    if len(rows) > MAX_ROWS:
        P.append(f"<p class='muted'>{len(rows) - MAX_ROWS} more transfers in {_e(json_name)}</p>")
    return P


PATTERNS_INTRO = ("Shapes of the flows on this graph (spec flow-patterns). Each is a lead, not an "
                  "attribution: no address gets a label or risk points from it.")


def _patterns_html(pj: dict) -> List[str]:
    items, notes = pj.get("items") or [], pj.get("notes") or []
    if not items and not notes:
        return []
    from chainrecon import heuristics
    P = [f"<h3>Flow patterns</h3><p class='muted'>{_e(PATTERNS_INTRO)}</p>"]
    for m in dict.fromkeys(p["method"] for p in items):
        P.append(f"<p><span class='pill'>{_e(heuristics.tag(m))}</span> {_e(pj['rules'][m])}.</p>")
    if items:
        P.append("<ul>" + "".join(f"<li>{_e(p['line'])}</li>" for p in items) + "</ul>")
    P += [f"<p class='muted'>{_e(n)}</p>" for n in notes]
    return P


def _domains_lines(dd: dict) -> List[tuple]:
    """(domain, verdict text, where found) per domain in the notes, for HTML and PDF."""
    return [(r["domain"], r["text"], ", ".join(domains_mod.where_text(w, _when) for w in r["found_in"]))
            for r in dd.get("domains") or []]


def _domains_note(dd: dict) -> str:
    if not dd.get("list"):
        return domains_mod.NO_LIST
    lists = "; ".join(f"{s['title']} (downloaded {s['downloaded']}, licence {s['licence']})"
                      for s in dd.get("sources") or [])
    return (f"Checked against {lists} on this machine. A listed site is a fact about the website; it "
            "labels no address. A site missing from the lists may still be phishing; ScamSniffer's public "
            "list lags by 7 days.")


def _domains_html(dd: dict) -> List[str]:
    rows = _domains_lines(dd)
    if not rows:
        return []
    # domains are shown as text, never as links (untrusted text, decision 8)
    P = ["<h2>Domains in notes</h2>", f"<p class='muted'>{_e(_domains_note(dd))}</p>",
         "<table><tr><th>domain</th><th>verdict</th><th>found in</th></tr>"]
    P += [f"<tr><td class='mono'>{_e(dom)}</td><td>{_e(t)}</td><td>{_e(w)}</td></tr>" for dom, t, w in rows]
    P.append("</table>")
    if dd.get("more"):
        P.append(f"<p class='muted'>{dd['more']} more domains in the notes are not listed here.</p>")
    return P


def _tie_html(t: dict) -> str:
    """How a case address is tied to an incident; upstream names escaped, the source URL through _safe_url."""
    from chainrecon import hacks
    if t["link"] == "cited" and t["via"] == "known.json":
        return "cited in known.json"
    if t["link"] == "cited":
        src = str(t.get("source") or "")
        return (f"cited in the catalogue: {_e(t.get('role'))}, per <a href=\"{_e(_safe_url(src))}\" target=\"_blank\" "
                f"rel=\"noopener\">{_e(src)}</a>" + (f" — {_e(hacks.LABELS_NOTE)}" if t.get("labels") else ""))
    return (f"linked by name from {_e(t['via'])} &quot;{_e(t.get('upstream_name'))}&quot; "
            "<span class='muted'>(not checked against a post-mortem)</span>")


def _incidents_html(inc: dict) -> List[str]:
    rows = inc.get("incidents") or []
    if not rows:
        return []
    P = ["<h2>Incidents touched</h2>", f"<p class='muted'>{_e(inc.get('note') or '')}</p>",
         "<table><tr><th>incident</th><th>case address</th><th>where</th><th>how it is tied</th></tr>"]
    for r in rows:
        for i, t in enumerate(r["ties"]):
            P.append(f"<tr><td>{_e(r['head']) if i == 0 else ''}</td>"
                     f"<td>{_addr_link(t['address'], t['chain'] or 'eth')}</td><td>{_e(t['where'])}</td>"
                     f"<td>{_tie_html(t)}</td></tr>")
    P.append("</table>")
    if inc.get("more"):
        P.append(f"<p class='muted'>{_e(inc['more'])} more incidents are touched and not listed.</p>")
    return P


def _chainabuse_html(cb: dict) -> List[str]:
    rows = cb.get("addresses") or []
    if not rows:
        return []
    P = ["<h2>Chainabuse reports</h2>", f"<p class='muted'>{_e(cb.get('note') or '')}</p>",
         "<table><tr><th>address</th><th>where</th><th>reports</th><th>dates</th><th>reported losses</th>"
         "<th>reports on chainabuse.com</th></tr>"]
    for r in rows:
        links = " ".join(f"<a href=\"{_e(_safe_url(u))}\" target=\"_blank\" rel=\"noopener\">{i + 1}</a>"
                         for i, u in enumerate(r["links"]))
        more = f" <span class='muted'>(first {len(r['links'])} of {r['count']})</span>" if len(r["links"]) < r["count"] else ""
        dates = r["first"] + (f" … {r['last']}" if r["last"] and r["last"] != r["first"] else "")
        P.append(f"<tr><td>{_addr_link(r['address'], r['chain'] or 'eth')}</td><td>{_e(r['where'])}</td>"
                 f"<td>{_e(r['line'])} <span class='muted'>(asked {_e(r['asked'])})</span></td><td>{_e(dates)}</td>"
                 f"<td>{_e(_losses_text(r['losses']))}</td><td>{links}{more}</td></tr>")
    P.append("</table>")
    return P


def render_html(d: dict, raw: str, digest: str, json_name: str, pdf_note: str = "") -> str:
    c = d["case"]
    P = ["<!doctype html><html lang='en'><head><meta charset='utf-8'>",
         f"<meta http-equiv='Content-Security-Policy' content=\"{CSP}\">",
         "<meta name='viewport' content='width=device-width,initial-scale=1'>",
         f"<title>Case {_e(c['name'])}</title><style>{_CSS}</style></head><body>",
         f"<h1>Case file: {_e(c['name'])}</h1>",
         f"<p class='muted'>Generated {_e(d['generated'])} by {_e(d['tool'])} · case created {_e(_when(c['created']))}, "
         f"updated {_e(_when(c['updated']))} · {_e(d['facts_note'])}. Nothing was fetched to write this file.</p>"]
    if pdf_note:
        P.append(f"<p class='muted'>{_e(pdf_note)}</p>")
    P.append("<h2>Addresses</h2>")
    if c["addresses"]:
        P.append("<table><tr><th>role</th><th>chain</th><th>address</th><th>label</th><th>entity</th><th>cluster</th>"
                 "<th class='num'>risk</th><th>risk categories</th><th>last snapshot</th><th>note</th></tr>")
        for a in c["addresses"]:
            snap = a.get("snapshot") or {}
            s = (f"{_amount(snap.get('balance'))} · last transfer {_when(snap['last_seen'])}"
                 if snap.get("last_seen") else (snap.get("error") or "—")) if snap else "—"
            P.append(f"<tr><td>{_e(a.get('role'))}</td><td>{_e(a.get('chain'))}</td>"
                     f"<td>{_addr_link(a.get('address', ''), a.get('chain', 'eth'))}</td>"
                     f"{_facts_cells(a.get('facts'))}<td>{_e(s)}</td><td class='note'>{_e(a.get('note') or '')}</td></tr>")
        P.append("</table>")
    else:
        P.append("<p class='muted'>No addresses in this case.</p>")
    if c["notes"]:
        P.append("<h2>Notes</h2><table><tr><th>time</th><th>note</th></tr>")
        P += [f"<tr><td>{_e(_when(n.get('at')))}</td><td class='note'>{_e(n.get('text'))}</td></tr>"
              for n in c["notes"] if isinstance(n, dict)]
        P.append("</table>")
    P += _domains_html(d.get("domains") or {})
    P += _incidents_html(d.get("incidents") or {})
    P += _chainabuse_html(d.get("chainabuse") or {})
    if not d["graphs"]:
        P.append("<p class='muted'>This case has no step graphs (add one with chainrecon case add-graph).</p>")
    for g in d["graphs"]:
        P += _graph_html(g, json_name)
    P.append("<h2>How to read this file</h2><p class='muted'>Each step graph was built in the ChainRecon web UI "
             "from transfers the investigator chose. Summaries stand for addresses not drawn one by one. Entity "
             "groups join addresses whose own label names the same entity; cluster groups are a heuristic "
             "(common-input) and may be wrong. Labels, entities, clusters and risk are this machine's on the date "
             "above and never change what the chain shows.</p>")
    P.append(f"<p class='muted'>The raw data is in {_e(json_name)} (SHA-256 of the JSON: "
             f"<span class='mono'>{digest}</span>) and embedded below for analysts.</p>")
    P.append("<script type='application/json' id='case-data'>" + raw.replace("<", "\\u003c") + "</script></body></html>")
    return "".join(P)


def _json(d: dict) -> Tuple[str, str]:
    raw = json.dumps(d, indent=2, ensure_ascii=False, default=str)
    return raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()


def write(name: str, out_dir: Path, numbers: Optional[List[int]] = None, group: str = "none") -> Dict:
    """Write the case file; {paths: [...], pdf_note}. CaseError before anything is written."""
    d = collect(name, numbers, group)
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", str(d["case"]["name"] or "case")).lstrip(".") or "case"
    raw, digest = _json(d)
    json_name = f"{stem}-case.json"
    pdf_bytes, pdf_note = None, ""
    try:
        pdf_bytes = render_pdf(d)
    except Exception as e:  # PdfError: no fpdf2 or no font — the HTML says why
        from chainrecon import pdf as pdf_mod
        pdf_note = "no PDF: " + ("install the pdf extra" if not pdf_mod.available() else str(e))
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    (out_dir / json_name).write_bytes(raw.encode("utf-8"))
    paths.append(out_dir / json_name)
    html_p = out_dir / f"{stem}-case.html"
    html_p.write_text(render_html(d, raw, digest, json_name, pdf_note), encoding="utf-8")
    paths.append(html_p)
    if pdf_bytes:
        (out_dir / f"{stem}-case.pdf").write_bytes(pdf_bytes)
        paths.append(out_dir / f"{stem}-case.pdf")
    return {"paths": paths, "pdf_note": pdf_note, "digest": digest}


def _layout(g: dict) -> Tuple[Dict[str, Tuple[int, int]], int, int]:
    """(column, row) per node like svg(): columns by hop from the seed, rows by neighbours."""
    nodes = g["nodes"]
    lo = min(n.get("level", 0) for n in nodes)
    cols: Dict[int, List[dict]] = {}
    for n in nodes:
        cols.setdefault(n.get("level", 0) - lo, []).append(n)
    ypos: Dict[str, float] = {}
    for c in sorted(cols):
        def near(n):
            ys = [ypos[e["from"]] for e in g["edges"] if e["to"] == n["id"] and e["from"] in ypos]
            ys += [ypos[e["to"]] for e in g["edges"] if e["from"] == n["id"] and e["to"] in ypos]
            return (sum(ys) / len(ys) if ys else 0, n["id"])
        cols[c].sort(key=near)
        for i, n in enumerate(cols[c]):
            ypos[n["id"]] = i
    tallest = max(len(v) for v in cols.values())
    pos = {}
    for c, ns in cols.items():
        off = (tallest - len(ns)) / 2
        for i, n in enumerate(ns):
            pos[n["id"]] = (c, i + off)
    return pos, max(cols) + 1, tallest


_RGB = {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k, v in _COLOUR.items()}


def _latin(s) -> str:
    """Courier (addresses, hashes) holds Latin-1 only: anything else becomes '?'."""
    return str(s).encode("latin-1", "replace").decode("latin-1")


def _pdf_graph(p, g: dict) -> None:
    """The step graph on its own landscape page, drawn with rectangles, lines and plain text."""
    pos, ncols, nrows = _layout(g)
    p.add_page(orientation="L")
    left, top = p.l_margin, p.t_margin + 8
    W, H = p.w - p.l_margin - p.r_margin, p.h - top - p.b_margin - 4
    cw, rh = W / ncols, H / max(nrows, 1)
    bw, bh = min(cw * 0.72, 62), min(rh * 0.7, 11)
    fs = max(3.2, min(7.5, bh * 0.75))
    xy = {i: (left + c * cw, top + r * rh) for i, (c, r) in pos.items()}
    p.set_draw_color(148, 163, 184)
    p.set_line_width(0.25)
    for e in g["edges"]:
        if e["from"] not in xy or e["to"] not in xy:
            continue
        (x1, y1), (x2, y2) = xy[e["from"]], xy[e["to"]]
        fwd = x2 >= x1
        sx, tx = (x1 + bw, x2) if fwd else (x1, x2 + bw)
        sy, ty = y1 + bh / 2, y2 + bh / 2
        if e.get("summary"):
            p.set_dash_pattern(dash=1.2, gap=1)
        p.line(sx, sy, tx, ty)
        p.set_dash_pattern()
        d = 1.4 if fwd else -1.4
        p.set_fill_color(148, 163, 184)
        p.polygon([(tx, ty), (tx - d, ty - 0.8), (tx - d, ty + 0.8)], style="F")
    for n in g["nodes"]:
        x, y = xy[n["id"]]
        kind = "summary" if n.get("sum") else n.get("type") or "unknown"
        r, gg, b = _RGB.get(kind, _RGB["unknown"])
        p.set_draw_color(r, gg, b)
        p.set_line_width(0.6 if n.get("root") else 0.3)
        if n.get("sum") or (n.get("group") or {}).get("kind") == "cluster":
            p.set_dash_pattern(dash=1, gap=0.8)
        p.rect(x, y, bw, bh, style="D")
        p.set_dash_pattern()
        p.set_font("body", "B", fs)
        p.set_xy(x + 0.8, y + 0.4)
        p.cell(bw - 1.6, bh / 2, _name(n)[:40])
        p.set_font("Courier", "", fs * 0.9)
        p.set_xy(x + 0.8, y + bh / 2)
        sub = n["id"] if not (n.get("sum") or n.get("group")) else (
            "heuristic group" if (n.get("group") or {}).get("kind") == "cluster" else
            "entity group" if n.get("group") else "summary")
        p.cell(bw - 1.6, bh / 2 - 0.4, _latin((sub[:14] + "..." + sub[-6:]) if len(sub) > 23 else sub))
    p.set_line_width(0.2)
    p.set_draw_color(0)


def render_pdf(d: dict) -> bytes:
    """The case file as an A4 PDF: plain text, tables and drawn shapes only (security.md:
    no markup reaches fpdf2). PdfError when fpdf2 or a font is missing."""
    from chainrecon import pdf as pdf_mod
    c = d["case"]
    p = pdf_mod.document(f"Case {c['name']}")

    def W():
        return p.w - p.l_margin - p.r_margin

    def text(s, size=9.5, bold=False, h=4.8):
        p.set_font("body", "B" if bold else "", size)
        p.multi_cell(W(), h, str(s), new_x="LMARGIN", new_y="NEXT")

    def h2(s):
        p.ln(2)
        text(s, 12.5, True, 7)
        p.set_draw_color(150)
        p.line(p.l_margin, p.get_y(), p.l_margin + W(), p.get_y())
        p.ln(1.5)

    def mono(s, size=6.6):
        p.set_font("Courier", "", size)
        p.multi_cell(W(), 3.4, _latin(s), new_x="LMARGIN", new_y="NEXT")

    def facts_line(f):
        f = f or {}
        ent, k = f.get("entity") or {}, f.get("cluster") or {}
        parts = [f.get("label") or "unlabelled"]
        if ent:
            parts.append("entity " + str(ent.get("name") or ent.get("id")))
        if k:
            parts.append(f"cluster {k['id']} ({k.get('confidence')}, heuristic"
                         + ("" if k.get("complete") else ", incomplete") + ")")
        if f.get("risk") is not None:
            parts.append(f"risk {f['risk']}")
        cats = ", ".join(x.get("category", "") for x in f.get("risk_categories") or [])
        if cats:
            parts.append(cats)
        return " · ".join(parts)

    text(f"Case file: {c['name']}", 16, True, 8)
    text(f"Generated {d['generated']} by {d['tool']} · {d['facts_note']}. Nothing was fetched to write this file.", 8)
    h2("Addresses")
    if not c["addresses"]:
        text("No addresses in this case.")
    for a in c["addresses"]:
        text(f"{a.get('role')} · {a.get('chain')}", 9, True)
        mono(a.get("address", ""), 8)
        text(facts_line(a.get("facts")) + (f" — note: {a['note']}" if a.get("note") else ""), 8.5)
    if c["notes"]:
        h2("Notes")
        for n in c["notes"]:
            if isinstance(n, dict):
                text(f"{_when(n.get('at'))} — {n.get('text')}", 9)
    drows = _domains_lines(d.get("domains") or {})
    if drows:
        h2("Domains in notes")
        text(_domains_note(d["domains"]), 8)
        for dom, t, w in drows:
            mono(dom, 8)
            text(f"{t} — found in {w}", 8.5)
        if d["domains"].get("more"):
            text(f"{d['domains']['more']} more domains in the notes are not listed here.", 8)
    inc = d.get("incidents") or {}
    if inc.get("incidents"):
        from chainrecon import hacks
        h2("Incidents touched")
        text(inc.get("note") or "", 8)
        for r in inc["incidents"]:
            text(r["head"], 9, True)
            for t in r["ties"]:
                mono(t["address"], 7.5)
                text("   " + hacks.tie_text(t), 8, h=3.8)
        if inc.get("more"):
            text(f"{inc['more']} more incidents are touched and not listed.", 8)
    cb = d.get("chainabuse") or {}
    if cb.get("addresses"):
        h2("Chainabuse reports")
        text(cb.get("note") or "", 8)
        for r in cb["addresses"]:
            mono(r["address"], 7.5)
            dates = r["first"] + (f" … {r['last']}" if r["last"] and r["last"] != r["first"] else "")
            text(f"   {r['line']} (asked {r['asked']}; {r['where']})" + (f"; reported {dates}" if dates else "")
                 + (f"; losses {_losses_text(r['losses'])}" if r["losses"] else ""), 8, h=3.8)
            for u in r["links"]:
                mono("   " + u, 7)
    for g in d["graphs"]:
        h2(f"Graph {g['n']}" + (f" — {g['title']}" if g["title"] else ""))
        text(f"chain {g['chain']} · asset {g['asset']} · saved {g['saved'] or '—'} · {g['addresses']} addresses · "
             f"{g['transfers']} transfers · {g['steps']} steps" + (f" · grouped by {g['group']}" if g["group"] != "none" else ""), 8.5)
        mono("seed " + g["seed"], 7.5)
        n_drawn = len(g["drawn"]["nodes"])
        if n_drawn <= PDF_MAX_NODES:
            _pdf_graph(p, g["drawn"])
            p.add_page(orientation="P")
        else:
            text(f"graph too large to draw in the PDF ({n_drawn} nodes); see the HTML", 9, True)
        text("Addresses on the graph", 10, True, 6)
        for n in g["drawn"]["nodes"]:
            if n.get("sum"):
                continue
            ids = n["group"]["members"] if n.get("group") else [n["id"]]
            if n.get("group"):
                text(n["short"], 8.5, True)
            for a in ids:
                mono(a, 7)
                text("   " + facts_line(g["facts"].get(a)), 7.5, h=3.8)
        if g["notes"]:
            text("Notes on addresses", 10, True, 6)
            for a, t in g["notes"].items():
                mono(a, 7)
                text("   " + t, 8)
        pj = g.get("patterns") or {}
        if pj.get("items") or pj.get("notes"):
            text("Flow patterns", 10, True, 6)
            text(PATTERNS_INTRO, 8)
            for m in dict.fromkeys(x["method"] for x in pj.get("items") or []):
                text(pj["rules"][m], 7.5, h=3.8)
            for x in pj.get("items") or []:
                text("   " + x["line"], 8, h=3.8)
            for n in pj.get("notes") or []:
                text(n, 7.5, h=3.8)
        for s in g["summaries"]:
            text(f"+{s['count']} addresses ({s['direction']} of {s['address'][:12]}..., {_amount(s['value'])} {s['symbol']})",
                 8.5, True)
            mono(", ".join(m["address"] for m in s["members"]), 6.2)
        text("Transfers", 10, True, 6)
        for r in g["rows"][:MAX_ROWS]:
            when = _when(r["timestamp"]) if r.get("timestamp") else "auto trace"
            mono(f"{when} · {_amount(r.get('value'))} {r.get('symbol') or ''} · {r.get('hash') or str(r.get('tx')) + ' tx'}", 6.4)
            mono(f"   {r['from']} -> {r['to']}", 6.0)
        if len(g["rows"]) > MAX_ROWS:
            text(f"{len(g['rows']) - MAX_ROWS} more transfers in the JSON file", 8.5, True)
    return bytes(p.output())


# ------------------------------------------------------------------ link-analysis formats

LINK_FORMATS = ("graphml", "gexf", "csv")


def write_graph(name: str, n: int, fmt: str, out_dir: Path, group: str = "none") -> Path:
    """One step graph as GraphML, GEXF or CSV through export.py (with its facts)."""
    from chainrecon import export
    if fmt not in LINK_FORMATS:
        raise case_mod.CaseError(f"--format must be one of: {', '.join(LINK_FORMATS)}")
    if group not in steptrace.GROUP_MODES:
        raise case_mod.CaseError(f"--group must be one of: {', '.join(steptrace.GROUP_MODES)}")
    case = case_mod.load(name)
    g = graph_data(_choose(case, [n])[0], group)
    from chainrecon import patterns
    on = patterns.by_address({"patterns": g["patterns"]["items"]})
    drawn = dict(g["drawn"], nodes=[dict(n, patterns=on[n["id"]]) if n["id"] in on else n
                                    for n in g["drawn"]["nodes"]])
    text = export.render(export.prepare(drawn, g["chain"], facts=g["facts"]), g["chain"], fmt)
    stem = re.sub(r"[^A-Za-z0-9._-]", "_", str(case.get("name") or "case")).lstrip(".") or "case"
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{stem}-graph{n}.{fmt}"
    p.write_text(text, encoding="utf-8", newline="")
    return p
