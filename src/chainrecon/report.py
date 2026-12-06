"""Investigation reports: an HTML case file to hand over, plus Markdown and JSON.

The HTML file is the one a victim sends to an exchange or attaches to a police
report, so it is built for the person receiving it:

  * one file, nothing external — no scripts, fonts or CDN, so it opens in a
    locked-down browser or mail client, prints, and "opening it" tells nobody;
  * the fund-flow graph as a static SVG, each address linking to a block
    explorer, so every line can be checked independently;
  * the transfers along the trace with their transaction hashes — what an
    exchange's compliance team asks for first;
  * where every label comes from, how the tool checked its own arithmetic, and
    what the method cannot tell you.

The same data is written as JSON (for analysts) and Markdown. Everything is read
through the shared chain layer, so reports work on every supported chain.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from rich.console import Console

from chainrecon import __version__, chains, deadend, heuristics, prices, untrusted
from chainrecon import freeze as freeze_mod
from chainrecon import risk as risk_mod
from chainrecon import trace as trace_mod
from chainrecon.labels import audit, labels

SOURCES = {"btc": "mempool.space", "tron": "TronGrid", "sol": "Solana JSON-RPC",
           "ton": "toncenter", "xrp": "XRP Ledger JSON-RPC",
           "avalanche": "Routescan (Etherscan-compatible API)",
           "xrplevm": "XRPL EVM explorer (Blockscout, Etherscan-compatible API)"}


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _ts(unix) -> str:
    try:
        return datetime.fromtimestamp(int(unix), tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError, OSError):
        return "?"


def _tree_text(tree) -> str:
    """Render the rich trace tree to plain text (ANSI stripped)."""
    con = Console(record=True, width=100, file=None)
    with con.capture() as cap:
        con.print(tree)
    return cap.get()


def _headline(findings: list) -> str:
    types = {f["type"] for f in findings}
    if "sanctioned" in types:
        return ("Funds from this address reach a **sanctioned / known-criminal wallet** — "
                "escalate to law enforcement.")
    if "mixer" in types:
        return ("Funds from this address flow into a **mixer** (privacy pool), where on-chain "
                "tracing terminates. Recovery from here requires timing/amount heuristics or "
                "off-chain data.")
    if "exchange" in types:
        return ("Funds from this address reach a **centralised exchange** — a KYC handoff point. "
                "Identifying the owner requires a legal request to that exchange.")
    if "offramp" in types:
        return ("Funds from this address probably reach a **centralised exchange** through a deposit "
                "address (heuristic: offramp-forwarding, not a label) — check the forwarding "
                "transactions before a legal request to that exchange.")
    if "coinjoin" in types:
        return ("Funds from this address enter a **CoinJoin round** (heuristic: coinjoin), where the "
                "path cannot be followed on-chain; no label or risk follows from it. Other flows are "
                "traced as usual.")
    dead = sorted(types & set(deadend.TITLES))
    if dead:
        what = " and ".join(f"**{deadend.TITLES[m]}**" for m in dead)
        tags = ", ".join(heuristics.tag(m) for m in dead)
        return (f"Funds from this address reach a {what} ({tags}), where the trail leaves the chain; "
                "no label or risk follows from it. Other flows are traced as usual.")
    return ("No labelled entities were reached within the traced depth. Increase --depth or "
            "extend the label database, then re-run.")


def _counterparties(me: str, rows: List[dict], top: int = 15) -> List[dict]:
    agg: Dict[str, list] = {}
    for r in rows:
        frm, to = r.get("from") or "", r.get("to") or ""
        other = to if frm == me else frm if to == me else ""
        if not other or other == me or r.get("kind"):    # plumbing, notes, CoinJoin rounds
            continue
        rec = agg.setdefault(other, [0.0, 0.0, 0])
        rec[1 if frm == me else 0] += r.get("value", 0) or 0
        rec[2] += 1
    ranked = sorted(agg.items(), key=lambda kv: kv[1][0] + kv[1][1], reverse=True)[:top]
    return [{"address": a, "in": round(i, 6), "out": round(o, 6), "txs": n,
             "label": labels.label_of(a), "type": labels.type_of(a), "entity": labels.entity_of(a)}
            for a, (i, o, n) in ranked]


def _edge_evidence(graph: dict, chain: str, asset) -> None:
    """Attach the transactions behind each graph edge (hashes, first/last time).

    The history is already in the local store from the trace, so this costs no
    requests."""
    cj = {n["id"]: n for n in graph["nodes"] if n.get("type") == "coinjoin"}
    for e in graph["edges"]:
        round_ = cj.get(e["to"]) or cj.get(e["from"])
        if round_:
            # a CoinJoin step is no address: its transactions are the rounds themselves
            addr = e["from"] if e["to"] in cj else e["to"]
            try:
                rows = chains.transfers(addr, chain, 1000, asset=asset)
            except chains.ChainError:
                rows = []
            ts = sorted(r.get("timestamp", 0) for r in rows if r.get("hash") in round_["txids"])
            e["hashes"] = list(round_["txids"])[:10]
            e["first_ts"], e["last_ts"] = (ts[0], ts[-1]) if ts else (None, None)
            continue
        try:
            rows = chains.transfers(e["from"], chain, 1000, asset=asset)
        except chains.ChainError:
            rows = []
        hits = sorted((r for r in rows if r.get("from") == e["from"] and r.get("to") == e["to"]),
                      key=lambda r: r.get("timestamp", 0))
        e["hashes"] = [r["hash"] for r in hits if r.get("hash")][:10]
        e["first_ts"] = hits[0].get("timestamp") if hits else None
        e["last_ts"] = hits[-1].get("timestamp") if hits else None


def collect(address: str, chain: str, depth: int, branching: int, asset=None) -> dict:
    """Everything a report shows, as plain data (also the JSON file)."""
    from chainrecon import assess as assess_mod, freeze as freeze_mod
    from chainrecon.labels import audit

    me = chains.norm_addr(address, chain)
    symbol = asset["symbol"] if asset else chains.symbol(chain)
    errors: List[str] = []

    balance, rows = None, []
    try:
        balance = chains.balance(address, chain)
    except chains.ChainError as e:
        errors.append(f"balance: {e}")
    try:
        rows = chains.transfers(address, chain, 1000, asset=asset)
    except chains.ChainError as e:
        errors.append(f"history: {e}")

    tree_text, findings, graph = "", [], {"nodes": [], "edges": [], "symbol": symbol}
    links: List[dict] = []
    try:
        tree, found = trace_mod.build(address, chain, depth, branching, asset)
        tree_text = _tree_text(tree)
        best: Dict[tuple, dict] = {}
        # THORChain swaps are links, not findings about an owner (spec thorchain-swaps)
        links = list({(f["chain"], f["tx"]): f for f in found if f.get("kind") == "link"}.values())
        found = [f for f in found if f.get("kind") != "link"]
        for f in found:
            # a CoinJoin step is its own finding beside whatever else the address is
            k = (f["address"], f.get("protocol") if f.get("method") == "coinjoin" else
             (f["pattern"], f["first"]) if f.get("type") == "pattern" else None)
            if k not in best or f["value_reached"] > best[k]["value_reached"]:
                best[k] = f
        findings = sorted(best.values(), key=lambda f: f["risk"], reverse=True)
        graph = trace_mod.build_graph(address, chain, depth, branching, asset)
        _edge_evidence(graph, chain, asset)
    except chains.ChainError as e:
        errors.append(f"trace: {e}")
    # USD figures missing because prices were not fetched (offline) or the lookup failed
    price_note = prices.price_note(chain, asset)
    if price_note:
        errors.append(f"prices: {price_note}")

    try:
        assessment = assess_mod.assess(address, chain, asset)
    except Exception as e:          # a report must still be written without it
        assessment = {"error": str(e)}
        errors.append(f"assessment: {e}")

    # EVM and Tron histories read only back to a date, native or the traced token's
    # (add-evm-history-paging decision 5, add-erc20-history-paging decision 6,
    # add-trc20-history-paging decision 6, add-trx-history-paging decision 6)
    cuts = list(graph.get("history_cut") or [])
    if me not in {c["address"] for c in cuts}:
        rec = chains.history_cut(address, chain, chains.asset_key(asset))
        if rec:
            cuts.insert(0, {"address": me, **chains.cut_summary(rec, token=asset is not None)})

    hit = labels.lookup(address)
    counterparties = _counterparties(me, rows)
    # provenance of every label the case file shows (task 3.3): graph nodes, the
    # subject, attribution findings, counterparties — and sanctions claims of other
    # datasets for addresses the current official list does not carry
    shown = ([n["id"] for n in graph["nodes"] if n.get("type") != "coinjoin"] + [address]
             + [f["address"] for f in findings if not heuristics.is_heuristic(f)]
             + [c["address"] for c in counterparties if c.get("label")])
    evidence: Dict[str, dict] = {}
    for a in dict.fromkeys(shown):
        key = me if a == address else a
        if key in evidence:
            continue
        e = audit.provenance(a)
        # stablecoin blacklists: facts beside the label; a hidden dataset's are not shown
        e["freezes"] = [f for f in e.get("freezes") or [] if not f.get("hidden")]
        if e["known"] or e.get("sanctions") or e["freezes"]:
            evidence[key] = e
    subject_ev = evidence.get(me) or {}

    # the subject: the issuers' contracts read live, and what the stored
    # blacklists say beside it (an exchange's own wallet is the exchange's to
    # freeze, so the issuer is not asked)
    exchange = labels.type_of(address) == "exchange"
    live = [] if exchange else freeze_mod.check(address, chain)
    freeze_facts = freeze_mod.combine(
        live, freeze_mod.stored(address, chain),
        reason="exchange wallet, ask the exchange rather than the issuer" if exchange else None)

    return {
        "tool": f"ChainRecon v{__version__}",
        "generated": _now(),
        "subject": address, "chain": chain, "traced_asset": symbol,
        "trace_depth": depth, "trace_branching": branching,
        "data_source": SOURCES.get(chain) or (
            f"{chains.etherscan.source_name(chain)} (Etherscan-compatible API)"
            if chains.etherscan.uses_blockscout(chain) else "Etherscan v2"),
        "summary": {
            "balance_native": None if balance is None else round(balance, 8),
            "native_symbol": chains.symbol(chain),
            "transfers_analysed": len(rows),
            "first_seen": _ts(rows[-1]["timestamp"]) if rows else None,
            "last_seen": _ts(rows[0]["timestamp"]) if rows else None,
            "label": hit["name"] if hit else None,
            "entity": hit.get("entity") if hit else None,
            "sanctioned_by": (hit or {}).get("sanctioned_by") or [],
            "sanctioned_as": (hit or {}).get("sanctioned_as") or "",
            "label_source": subject_ev.get("note") or None,
            "label_weak": bool(subject_ev.get("weak")),
            "type": labels.type_of(address),
            "risk_score": labels.risk_score(address),
            "risk_categories": labels.risk_categories(address),
            "screening": risk_mod.screening(),
        },
        "assessment": assessment,
        "freeze": live,
        "freeze_facts": freeze_facts,
        "key_findings": findings,
        "cross_chain_links": links,
        "graph": graph,
        "history_cut": cuts,
        "label_evidence": evidence,
        "top_counterparties": counterparties,
        "tree_text": tree_text,
        "errors": errors,
        "price_note": price_note,
    }


def generate(address: str, chain: str, depth: int, branching: int,
             out_dir: Path, asset=None, guidance: Optional[dict] = None) -> Dict[str, Path]:
    """Write <case>.html, <case>.md and <case>.json; returns their paths."""
    data, raw, digest = build(address, chain, depth, branching, asset, guidance)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = case_name(address, chain)
    paths = {k: out_dir / f"{base}.{k}" for k in ("html", "md", "json")}
    # bytes, not text mode: on Windows text mode turns LF into CRLF, and the hash
    # printed in the HTML would no longer match the file next to it
    paths["json"].write_bytes(raw.encode("utf-8"))
    paths["md"].write_text(_render_md(data, paths["json"].name), encoding="utf-8")
    paths["html"].write_text(render_html(data, raw, digest, paths["json"].name), encoding="utf-8")
    return paths


def case_name(address: str, chain: str) -> str:
    return f"{chain}_{address[:10]}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"


def build(address: str, chain: str, depth: int, branching: int, asset=None,
          guidance: Optional[dict] = None):
    """(data, raw JSON, its SHA-256) — the web UI renders the page from this in memory."""
    data = collect(address, chain, depth, branching, asset)
    if guidance:
        data["guidance"] = guidance
    raw = json.dumps(data, indent=2, ensure_ascii=False, default=str)
    return data, raw, hashlib.sha256(raw.encode("utf-8")).hexdigest()


# ------------------------------------------------------------- provenance

def _ev(d: dict, address: str) -> dict:
    """The provenance entry collect() stored for an address shown in the case file."""
    ev = d.get("label_evidence") or {}
    return ev.get(address) or ev.get(address.lower()) or {}


def _weak(d: dict, address: str) -> bool:
    return bool(_ev(d, address).get("weak"))


def _weak_set(d: dict) -> set:
    return {a for a, v in (d.get("label_evidence") or {}).items() if v.get("weak")}


# Markdown text and cells: imported text cannot break a row, open a link or raw HTML
_md, _code = untrusted.md, untrusted.md_code


# ------------------------------------------------------------------ markdown

def _risk_rows(d: dict) -> List[tuple]:
    """(address, entry) for the subject's and each finding's risk categories
    (spec risk-scoring); a case file saved before add-risk-engine has none."""
    out, seen = [], set()
    for a, cats in [(d["subject"], (d.get("summary") or {}).get("risk_categories") or [])] + \
            [(f.get("address"), f.get("risk_categories") or []) for f in d.get("key_findings") or []]:
        if not a or a in seen:
            continue
        seen.add(a)
        out += [(a, c) for c in cats]
    return out


def _screening_text(d: dict) -> str:
    s = (d.get("summary") or {}).get("screening")
    return risk_mod.screening_line(s) if s else ""


def _render_md(d: dict, json_name: str) -> str:
    s = d["summary"]
    a = d.get("assessment") or {}
    L = [f"# ChainRecon investigation report\n\n",
         f"**Generated:** {d['generated']}  •  **Tool:** {d['tool']}  \n",
         f"**Subject:** {_code(d['subject'])}  •  **Chain:** {_md(d['chain'])}  •  "
         f"**Traced asset:** {_md(d['traced_asset'])}\n",
         "\n## Assessment\n", (_md(a["assessment"]) if a.get("assessment") else _headline(d["key_findings"])) + "\n"]
    if a.get("risk") is not None:
        L.append(f"\nRisk {a['risk']}/100, confidence {a.get('confidence')}.\n")
    for f in d.get("freeze") or []:
        if f.get("frozen"):
            L.append(f"\n**{_md(freeze_mod.describe_frozen(f))}.**\n")
        elif f.get("actionable"):
            L.append(f"\n**{f['movable']:,.2f} {_md(f['token'])} is still at this address and not "
                     f"frozen.** {_md(f['how'])}\n")
    for n in d.get("freeze_facts") or []:
        if n["state"] != "confirmed":     # the live line above already says it
            L.append(f"\n{_md(n['text'][0].upper() + n['text'][1:])}.\n")
    L += ["\n## Summary\n", "| Field | Value |\n|---|---|\n",
          f"| Balance | {s['balance_native']} {s['native_symbol']} |\n",
          f"| Transfers analysed | {s['transfers_analysed']} |\n",
          f"| First seen | {s['first_seen']} |\n", f"| Last seen | {s['last_seen']} |\n",
          f"| Label | {_md(s['label']) or '—'}{' (' + audit.WEAK + ')' if s.get('label_weak') else ''} |\n",
          f"| Risk score | {s['risk_score']}/100 |\n"]
    if _screening_text(d):
        L.append(f"| Sanctions screening | {_md(_screening_text(d))} |\n")
    rrows = _risk_rows(d)
    if rrows:
        L.append("\n## Risk categories\n\nWhat a named source says about the address, not proof of "
                 "wrongdoing.\n\n| Address | Category | Weight | Basis | Dataset |\n|---|---|---|---|---|\n")
        for a, c in rrows:
            hid = " (hidden on this machine)" if c.get("hidden") else ""
            L.append(f"| {_code(a)} | {_md(c['category'])}{hid} | {c['weight']} | {_md(c['basis'])} | "
                     f"{_md(c['dataset'])} |\n")
    L += ["\n## Key findings\n"]
    if d["key_findings"]:
        L.append("| Entity | Type | Risk | Value reached | ≈ USD |\n|---|---|---|---|---|\n")
        for f in d["key_findings"]:
            memo = (f" (destination {_md(f['memo'])})" if f.get("dest_tags") else
                    f" (deposit memo {_md(f['memo'])})") if f.get("memo") else ""
            heur = heuristics.is_heuristic(f)
            kind = f" ({heuristics.tag(f['method'])})" if heur else ""
            weak = f" ({audit.WEAK})" if not heur and _weak(d, f["address"]) else ""
            L.append(f"| {_md(f['label'])}{memo}{weak} | {_md(f['type'])}{kind} | {f['risk']}/100 | {f['value_reached']} "
                     f"{_md(f.get('symbol', ''))} | {prices.fmt_usd(f.get('usd_reached'))} |\n")
        if d.get("price_note"):
            L.append(f"\n_{_md(d['price_note'])}_\n")
        L += _md_coinjoin(d)
        L += _md_deadends(d)
        L += _md_patterns(d)
    else:
        L.append("_None within the traced depth._\n")
    L += _md_links(d)
    L += _md_cuts(d)
    L += ["\n## Top counterparties\n", "| Address | Label | In | Out | Txs |\n|---|---|---|---|---|\n"]
    for c in d["top_counterparties"]:
        weak = f" ({audit.WEAK})" if c.get("label") and _weak(d, c["address"]) else ""
        L.append(f"| {_code(c['address'])} | {_md(c['label']) or '—'}{weak} | {c['in']} | {c['out']} | {c['txs']} |\n")
    L += _md_provenance(d)
    L += [f"\n## Fund-flow trace (depth {d['trace_depth']})\n",
          untrusted.fence(d["tree_text"] or ""),
          "\n## Methodology & limitations\n", _METHOD + "\n",
          f"\n---\n_Raw structured data: `{json_name}` (same folder)._\n"]
    return "".join(L)


_CUT_INTRO = ("These addresses have more history than was read: each list was read newest first "
              "up to the page cap, and older transfers are not in this report. Raise --history-pages "
              "(up to 20) to read further back.")


def _cut_text(c: dict) -> str:
    """'5 pages, 5000 transactions, 4982 of them dust, back to 2025-02-22' (a token
    history: 'token transfers', 'dust or fake tokens'): numbers only."""
    back = f", back to {c['oldest_date']}" if c.get("oldest_date") else ""
    rows, dust = chains.cut_words(c)
    return f"{c['pages']} pages, {c['rows']} {rows}, {c['dust']} of them {dust}{back}"


def _md_cuts(d: dict) -> List[str]:
    cuts = d.get("history_cut") or []
    if not cuts:
        return []
    return (["\n## History cut\n\n", _CUT_INTRO + "\n\n"]
            + [f"- {_code(c['address'])}: {_cut_text(c)}\n" for c in cuts])


_LINKS_INTRO = ("THORChain's, MAYAChain's or Chainflip's own record of each swap, read from its Midgard or "
                "Chainflip's status API, or the receiver an Axelar transfer names in its own transaction (an IBC "
                "transfer in its event): "
                "where the funds went on the "
                "other chain. A link, not a heuristic and not a label; no address gets risk points from it. "
                "Check the payout transaction on the destination chain before relying on it.")


def _link_lines(f: dict) -> List[str]:
    """Plain text of a link finding: its swap lines (or why it was not looked up) and commands."""
    from chainrecon import thorchain
    if f.get("protocol") in ("axelar", "ibc"):     # named by the transfer itself, not a protocol record
        return list(f.get("lines") or [f.get("label", "")]) + [f"continue there: {c}" for c in f.get("follow") or []]
    direction = "in" if f.get("direction") == thorchain.PAYOUT else "out"
    if f.get("looked_up") == "found":
        lines = [thorchain.swap_text(sw, direction) for sw in f.get("swaps") or []]
    elif f.get("looked_up") == "none":
        lines = [str(f.get("reason") or "")]
    else:
        lines = [thorchain.not_looked_up_text({"protocol": f.get("protocol"), "reason": f.get("reason")})]
    return lines + [f"continue there: {c}" for c in f.get("follow") or []]


def _md_links(d: dict) -> List[str]:
    links = d.get("cross_chain_links") or []
    if not links:
        return []
    L = ["\n## Cross-chain links\n\n", _LINKS_INTRO + "\n\n"]
    for f in links:
        tx = f"[{f['tx'][:16]}…]({chains.tx_url(f['tx'], d['chain'])})"
        L.append(f"- {_code(f['address'])} ({tx}): " + "; ".join(_md(x) for x in _link_lines(f))
                 + f" — {_md(f.get('source', ''))}\n")
    return L


def _coinjoins(d: dict) -> List[dict]:
    return [f for f in d.get("key_findings") or [] if f.get("method") == "coinjoin"]


def _coinjoin_text(f: dict) -> str:
    """'CoinJoin (Wasabi 2.x, confidence high) — heuristic: coinjoin': words from the rules only."""
    from chainrecon import coinjoin
    return (f"CoinJoin ({coinjoin.name(f['protocol'])}, confidence {f['confidence']}) — "
            f"{heuristics.tag('coinjoin')}")


def _md_coinjoin(d: dict) -> List[str]:
    cjs = _coinjoins(d)
    if not cjs:
        return []
    L = [f"\n**{heuristics.describe('coinjoin')}** The trail is not followed through these rounds; "
         "no address gets a label or risk points from them.\n\n"]
    for f in cjs:
        txs = ", ".join(f"[{h[:16]}…]({chains.tx_url(h, d['chain'])})" for h in f["txids"][:10])
        L.append(f"- {_code(f['address'])}: {_coinjoin_text(f)}; {f['value_reached']} {_md(f.get('symbol', ''))} "
                 f"in {f['tx_count']} tx — {txs}\n")
    return L


def _deadends(d: dict) -> List[dict]:
    return [f for f in d.get("key_findings") or [] if f.get("method") in deadend.TITLES]


def _deadend_text(f: dict) -> str:
    """'Lightning channel (confidence high) — heuristic: lightning-channel': words from the rules only."""
    return f"{deadend.TITLES[f['method']]} (confidence {f['confidence']}) — {heuristics.tag(f['method'])}"


def _deadend_txs(f: dict) -> List[tuple]:
    """(role, txids) pairs of a dead-end finding, for the case file."""
    return [(r, f.get(k) or []) for r, k in (("funding", "funding_txids"), ("closing", "closing_txids"))
            if f.get(k)]


def _md_deadends(d: dict) -> List[str]:
    des = _deadends(d)
    if not des:
        return []
    L = ["\n**Where the trail leaves the chain.** "
         + " ".join(heuristics.describe(m) for m in dict.fromkeys(f["method"] for f in des))
         + " The trail is not followed past these addresses; no address gets a label or risk points from them.\n\n"]
    for f in des:
        txs = "; ".join(f"{role} " + ", ".join(f"[{h[:16]}…]({chains.tx_url(h, d['chain'])})" for h in ids[:10])
                        for role, ids in _deadend_txs(f))
        L.append(f"- {_code(f['address'])}: {_deadend_text(f)}; {f['value_reached']} {_md(f.get('symbol', ''))}"
                 + (f" — {txs}" if txs else "") + "\n")
    return L


def _patterns(d: dict) -> List[dict]:
    return [f for f in d.get("key_findings") or [] if f.get("type") == "pattern"]


_PATTERNS_INTRO = ("Shapes of the flows around the traced addresses (spec flow-patterns). Each is a lead, "
                   "not an attribution: no address gets a label or risk points from it, and the trace "
                   "is not changed by it.")


def _md_patterns(d: dict) -> List[str]:
    pts = _patterns(d)
    if not pts:
        return []
    from chainrecon import patterns
    L = [f"\n**Flow patterns.** {_PATTERNS_INTRO}\n\n"]
    for m in dict.fromkeys(f["method"] for f in pts):
        L.append(f"- {heuristics.describe(m)} Rule: {patterns.RULES[m]}.\n")
    L.append("\n")
    for f in pts:
        txs = ", ".join(f"[{h[:16]}…]({chains.tx_url(h, d['chain'])})" for h in f["txids"][:10])
        L.append(f"- {_md(f['label'])}" + (f" — {txs}" if txs else "") + "\n")
    return L


def _blacklists(d: dict) -> List[tuple]:
    """(address, text) for the "Stablecoin blacklists" section: the subject's
    stored facts as combined with its live check, then every other shown
    address's stored facts (one line per address and issuer)."""
    out = [(d["subject"], n["text"]) for n in d.get("freeze_facts") or []]
    said = {(n["issuer"], n["chain"]) for n in d.get("freeze_facts") or []}
    me = chains.norm_addr(d["subject"], d["chain"])
    for key, v in (d.get("label_evidence") or {}).items():
        for f in v.get("freezes") or []:
            if f.get("hidden") or (key == me and (f["issuer"], f["chain"]) in said):
                continue
            out.append((v["address"], f["text"]))
    return out


_BLACKLIST_INTRO = ("Tether and Circle freeze stablecoins at an address on law-enforcement "
                    "requests and sanctions listings, but also to protect victims and exchanges. "
                    "A blacklisting is a fact about the address, not evidence of wrongdoing, and "
                    "adds no risk. Stored entries are a snapshot of the issuers' lists, not a live "
                    "reading.")


def _md_provenance(d: dict) -> List[str]:
    ev = d.get("label_evidence") or {}
    known = [v for v in ev.values() if v.get("known")]
    notes = [(v["address"], n) for v in ev.values() for n in v.get("sanctions") or []]
    L: List[str] = []
    if known:
        L += ["\n## Where each label comes from\n",
              f"Labels marked _{audit.WEAK}_ rest on a single weak source (strength 1/3): verify them "
              "independently before acting on them.\n\n",
              "| Address | Label | Where it comes from |\n|---|---|---|\n"]
        for v in known:
            weak = f" **({audit.WEAK})**" if v.get("weak") else ""
            L.append(f"| {_code(v['address'])} | {_md(v['name'])} ({_md(v['type'])}){weak} | {_md(v.get('note'))} |\n")
    if notes:
        L.append("\n## Sanctions claims not on the current list\n")
        L += [f"- {_code(a)}: {_md(n)}\n" for a, n in notes]
    black = _blacklists(d)
    if black:
        L.append(f"\n## Stablecoin blacklists\n\n{_BLACKLIST_INTRO}\n\n")
        L += [f"- {_code(a)}: {_md(n)}\n" for a, n in black]
    return L


_METHOD = (
    "Data comes from the public blockchain. The trace follows the largest outgoing transfers "
    "from each address and stops at identifiable entities (exchanges, mixers, sanctioned "
    "wallets). Exchange deposit addresses are recognised either from lists exchanges publish "
    "themselves or by behaviour (forwarding most funds to one exchange), which is a strong "
    "lead, not proof. The blockchain is pseudonymous: reaching an address does not identify "
    "its owner — an exchange can, on a legal request. Mixers sever the trail. Every label "
    "names the dataset it comes from; a label from a single weak source (strength 1/3) is "
    "marked as such. This report is an investigative aid, not proof of wrongdoing.")


# ---------------------------------------------------------------------- html

_TYPE_COLOUR = {"exchange": "#1f9d55", "offramp": "#1f9d55", "mixer": "#7c3aed",
                "sanctioned": "#dc2626", "scam": "#dc2626", "bridge": "#0891b2",
                "coinjoin": "#db2777", deadend.LIGHTNING: "#d97706", deadend.XMR_SWAP: "#ea580c",
                "unknown": "#64748b"}


def _node_url(n: dict, chain: str) -> str:
    """Explorer link for a graph node; a CoinJoin step links its first round transaction."""
    if n.get("type") == "coinjoin":
        return chains.tx_url(n["txids"][0], chain) if n.get("txids") else "#"
    return chains.explorer_url(n["id"], chain)


_e = untrusted.html             # every value placed in the HTML report


def _link(url: str, text: str, mono: bool = True) -> str:
    cls = ' class="mono"' if mono else ""
    return f'<a href="{_e(url)}" target="_blank" rel="noopener"{cls}>{_e(text)}</a>'


def _amount(v, symbol="") -> str:
    if v is None:
        return "—"
    return f"{v:,.4f}".rstrip("0").rstrip(".") + (f" {symbol}" if symbol else "")


def _svg(graph: dict, chain: str, weak: frozenset = frozenset()) -> str:
    """Left-to-right layered drawing: one column per hop from the subject."""
    nodes = {n["id"]: n for n in graph["nodes"]}
    if not nodes:
        return '<p class="muted">No transfers to draw at this depth.</p>'
    W, H, COL, ROW, PAD = 210, 46, 290, 74, 20
    levels: Dict[int, List[str]] = {}
    for n in graph["nodes"]:
        levels.setdefault(n.get("level", 0), []).append(n["id"])
    # order each column by where its parents sit, which keeps lines from crossing
    ypos: Dict[str, float] = {}
    for lvl in sorted(levels):
        def parent_y(nid):
            ys = [ypos[e["from"]] for e in graph["edges"] if e["to"] == nid and e["from"] in ypos]
            return sum(ys) / len(ys) if ys else 0
        levels[lvl].sort(key=parent_y)
        for i, nid in enumerate(levels[lvl]):
            ypos[nid] = i
    tallest = max(len(v) for v in levels.values())
    width = PAD * 2 + (max(levels) + 1) * COL - (COL - W)
    height = PAD * 2 + tallest * ROW
    xy = {}
    for lvl, ids in levels.items():
        top = PAD + (tallest - len(ids)) * ROW / 2
        for i, nid in enumerate(ids):
            xy[nid] = (PAD + lvl * COL, top + i * ROW)

    sym = graph.get("symbol", "")
    out = [f'<svg viewBox="0 0 {width} {height}" width="{width}" role="img" '
           f'aria-label="Fund-flow graph" xmlns="http://www.w3.org/2000/svg">',
           '<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" '
           'markerHeight="7" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" '
           'fill="#94a3b8"/></marker></defs>']
    for e in graph["edges"]:
        if e["from"] not in xy or e["to"] not in xy:
            continue
        (x1, y1), (x2, y2) = xy[e["from"]], xy[e["to"]]
        sx, sy, tx, ty = x1 + W, y1 + H / 2, x2, y2 + H / 2
        mid = (sx + tx) / 2
        out.append(f'<path d="M{sx},{sy} C{mid},{sy} {mid},{ty} {tx - 2},{ty}" fill="none" '
                   f'stroke="#94a3b8" stroke-width="1.6" marker-end="url(#arr)"/>')
        label = f"{_amount(e['value'])} {sym} · {e['tx']} tx"
        out.append(f'<text x="{mid}" y="{(sy + ty) / 2 - 5}" text-anchor="middle" '
                   f'class="edge">{_e(label)}</text>')
    for nid, (x, y) in xy.items():
        n = nodes[nid]
        colour = _TYPE_COLOUR.get(n.get("deadend") or n.get("type"), _TYPE_COLOUR["unknown"])
        w = " (weak source)" if n.get("label") and nid in weak else ""
        title = (n.get("label") + w + "\n" if n.get("label") else "") + nid
        # a dead end keeps its address and gets ChainRecon's own words, never a label
        name = n.get("label") or ("subject" if n.get("root") else
                                  deadend.TITLES.get(n.get("deadend"), "unlabelled"))
        name = name[:30 - len(w)] + w if w else name
        out.append(f'<a href="{_e(_node_url(n, chain))}" target="_blank" rel="noopener">'
                   f'<title>{_e(title)}</title>'
                   f'<rect x="{x}" y="{y}" width="{W}" height="{H}" rx="8" fill="{colour}" '
                   f'fill-opacity="0.12" stroke="{colour}" stroke-width="{3 if n.get("root") else 1.4}"/>'
                   f'<text x="{x + 10}" y="{y + 19}" class="nname">{_e(name[:30 + len(w)])}</text>'
                   f'<text x="{x + 10}" y="{y + 36}" class="naddr">{_e(n["short"])}</text></a>')
    out.append("</svg>")
    return "".join(out)


_CSS = """
:root{--fg:#0f172a;--muted:#64748b;--line:#e2e8f0;--bg:#fff;--card:#f8fafc;--red:#b91c1c;--green:#15803d}
@media (prefers-color-scheme:dark){:root{--fg:#e2e8f0;--muted:#94a3b8;--line:#334155;--bg:#0b1120;--card:#111827}}
body{font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;color:var(--fg);background:var(--bg);
 max-width:1100px;margin:0 auto;padding:24px 16px}
h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:28px 0 10px;border-bottom:1px solid var(--line);padding-bottom:4px}
.muted{color:var(--muted)}.mono{font-family:ui-monospace,Consolas,monospace;font-size:13px;word-break:break-all}
.box{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:10px 0}
.alert{border-color:var(--red)}.ok{border-color:var(--green)}
table{border-collapse:collapse;width:100%;font-size:13px}th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}td.num{text-align:right;white-space:nowrap}
.graph{overflow-x:auto;border:1px solid var(--line);border-radius:10px;padding:8px;background:var(--card)}
svg text{fill:var(--fg);font-family:system-ui,sans-serif}svg .edge{font-size:11px;fill:var(--muted)}
svg .nname{font-size:12px;font-weight:600}svg .naddr{font-size:11px;font-family:ui-monospace,Consolas,monospace}
a{color:#2563eb}ol li{margin-bottom:8px}.pill{display:inline-block;padding:1px 8px;border-radius:99px;font-size:12px;border:1px solid var(--line)}
@media print{:root{--fg:#000;--muted:#444;--line:#bbb;--bg:#fff;--card:#fff}
 body{max-width:none;padding:0}.graph{overflow:visible}a{color:inherit;text-decoration:none}}
"""


def _weak_pill(d: dict, address: str) -> str:
    return f" <span class='pill'>{audit.WEAK}</span>" if _weak(d, address) else ""


def render_html(d: dict, raw_json: str, digest: str, json_name: str) -> str:
    s, a, chain = d["summary"], d.get("assessment") or {}, d["chain"]
    sym = d["traced_asset"]
    P: List[str] = [
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width,initial-scale=1'>",
        f"<title>Case file — {_e(d['subject'][:12])}…</title><style>{_CSS}</style></head><body>",
        "<h1>Crypto investigation case file</h1>",
        f"<p class='muted'>Generated {_e(d['generated'])} by {_e(d['tool'])} · chain {_e(chain)} · "
        f"traced asset {_e(sym)} · data from {_e(d['data_source'])}</p>",
        f"<div class='box'><b>Subject address</b><br>{_link(chains.explorer_url(d['subject'], chain), d['subject'])}"
        + (f"<br>Known as: <b>{_e(s['label'])}</b>" + (f" <span class='pill'>{audit.WEAK}</span>"
                                                       if s.get("label_weak") else "")
           + (f"<br><span class='muted'>{_e(s['label_source'])}</span>" if s.get("label_source") else "")
           if s["label"] else "") + "</div>",
    ]

    # in short
    P.append("<h2>In short</h2>")
    P.append(f"<p>{_e(a.get('assessment') or _headline(d['key_findings']).replace('**', ''))}</p>")
    if a.get("risk") is not None:
        ver = (a.get("verification") or {}).get("status", "—")
        P.append(f"<p><span class='pill'>risk {a['risk']}/100</span> <span class='pill'>confidence "
                 f"{_e(a.get('confidence'))}</span> <span class='pill'>own arithmetic: {_e(ver)}</span></p>")

    # act now
    acts = []
    for f in d.get("freeze") or []:
        if f.get("frozen"):
            acts.append(f"<div class='box ok'><b>{_e(freeze_mod.describe_frozen(f))}.</b> Frozen "
                        "funds cannot be moved and can be returned to victims through a legal "
                        "process.</div>")
        elif f.get("actionable"):
            acts.append(f"<div class='box alert'><b>{f['movable']:,.2f} {_e(f['token'])} is still at this "
                        f"address and not frozen.</b> {_e(f['how'])} "
                        f"{_link(f['url'], f['issuer'] + ' policy', mono=False)}</div>")
    for n in d.get("freeze_facts") or []:
        if n["state"] != "confirmed":
            acts.append(f"<div class='box'>{_e(n['text'][0].upper() + n['text'][1:])}.</div>")
    for sig in a.get("signals") or []:
        if sig["name"] in ("address poisoning", "paid a look-alike"):
            acts.append(f"<div class='box alert'><b>Address poisoning.</b> {_e(sig['observed'])} — "
                        f"{_e(sig['implication'])}.</div>")
    for f in d["key_findings"]:
        if f.get("dest_tags"):
            acts.append(f"<div class='box alert'><b>Deposit to {_e(labels.company(f['label'], f.get('address')))} with "
                        f"destination {_e(f['memo'])}.</b> On the XRP Ledger the destination tag identifies one "
                        "customer at the service, which holds that customer's KYC and can freeze the funds. Quote the "
                        "tag and the transaction hashes below in the report to the service and the police.</div>")
        elif f.get("memo"):
            acts.append(f"<div class='box alert'><b>Deposit to {_e(labels.company(f['label'], f.get('address')))} with memo "
                        f"{_e(f['memo'])}.</b> The memo names one account at the exchange, which holds "
                        "its owner's KYC and can freeze it. Quote the memo and the transaction hashes "
                        "below in the report to the exchange and the police.</div>")
    exch = sorted({labels.company(f["label"], f.get("address"))
                   for f in d["key_findings"] if f["type"] == "exchange"})
    if exch:
        acts.append(f"<div class='box'><b>The funds reach {_e(', '.join(exch))}.</b> An exchange knows "
                    "who owns the receiving account and can freeze it on request. Give its compliance "
                    "team the transaction hashes below.</div>")
    # an off-ramp is a heuristic about an unlabelled address: say so, and name the method
    likely = sorted({f.get("company") or "" for f in d["key_findings"] if f["type"] == "offramp"} - {"", *exch})
    if likely:
        acts.append(f"<div class='box'><b>The funds probably reach {_e(', '.join(likely))}</b> "
                    f"<span class='pill'>{_e(heuristics.tag('offramp-forwarding'))}</span> — "
                    f"{_e(heuristics.METHODS['offramp-forwarding'])}. The address is not labelled; check "
                    "the forwarding transactions before asking the exchange's compliance team.</div>")
    if acts:
        P.append("<h2>Act now</h2>" + "".join(acts))
    links = d.get("cross_chain_links") or []
    if links:
        P.append(f"<h2>Cross-chain links</h2><p>{_e(_LINKS_INTRO)}</p><ul>")
        for f in links:
            P.append(f"<li>{_link(chains.explorer_url(f['address'], chain), f['address'])} "
                     f"({_link(chains.tx_url(f['tx'], chain), f['tx'][:12] + '…')}): "
                     + "<br>".join(_e(x) for x in _link_lines(f))
                     + f" <span class='pill'>{_e(f.get('source', ''))}</span></li>")
        P.append("</ul>")
    cjs = _coinjoins(d)
    if cjs:
        P.append("<h2>Where the trail is obscured</h2>"
                 f"<p><span class='pill'>{_e(heuristics.tag('coinjoin'))}</span> "
                 f"{_e(heuristics.METHODS['coinjoin'])}. A lead, not an attribution: the trail is not "
                 "followed through these rounds, and no address gets a label or risk points from them.</p><ul>")
        for f in cjs:
            txs = " ".join(_link(chains.tx_url(h, chain), h[:10] + "…") for h in f["txids"][:10])
            P.append(f"<li>{_link(chains.explorer_url(f['address'], chain), f['address'])}: "
                     f"{_e(_coinjoin_text(f))}; {_e(_amount(f['value_reached'], sym))} in {f['tx_count']} tx — "
                     f"{txs}</li>")
        P.append("</ul>")
    des = _deadends(d)
    if des:
        P.append("<h2>Where the trail leaves the chain</h2>")
        for m in dict.fromkeys(f["method"] for f in des):
            P.append(f"<p><span class='pill'>{_e(heuristics.tag(m))}</span> {_e(heuristics.METHODS[m])}.</p>")
        P.append("<p>A lead, not an attribution: the trail is not followed past these addresses, "
                 "and no address gets a label or risk points from them.</p><ul>")
        for f in des:
            txs = "; ".join(f"{role} " + " ".join(_link(chains.tx_url(h, chain), h[:10] + "…") for h in ids[:10])
                            for role, ids in _deadend_txs(f))
            P.append(f"<li>{_link(chains.explorer_url(f['address'], chain), f['address'])}: "
                     f"{_e(_deadend_text(f))}; {_e(_amount(f['value_reached'], sym))}"
                     + (f" — {txs}" if txs else "") + "</li>")
        P.append("</ul>")

    pts = _patterns(d)
    if pts:
        from chainrecon import patterns
        P.append(f"<h2>Flow patterns</h2><p>{_e(_PATTERNS_INTRO)}</p>")
        for m in dict.fromkeys(f["method"] for f in pts):
            P.append(f"<p><span class='pill'>{_e(heuristics.tag(m))}</span> {_e(heuristics.METHODS[m])}. "
                     f"Rule: {_e(patterns.RULES[m])}.</p>")
        P.append("<ul>")
        for f in pts:
            txs = " ".join(_link(chains.tx_url(h, chain), h[:10] + "…") for h in f["txids"][:10])
            P.append(f"<li>{_e(f['label'])}" + (f" — {txs}" if txs else "") + "</li>")
        P.append("</ul>")

    guidance = d.get("guidance")
    if guidance and guidance.get("steps"):
        P.append("<h2>What to do next</h2><ol>")
        for st in guidance["steps"]:
            P.append(f"<li><b>{_e(st['title'])}</b>{' <span class=pill>do this first</span>' if st.get('urgent') else ''}"
                     f"<br>{_e(st['body'])}</li>")
        P.append("</ol>")

    cuts = d.get("history_cut") or []
    if cuts:
        P.append(f"<h2>History cut</h2><p>{_e(_CUT_INTRO)}</p><ul>"
                 + "".join(f"<li>{_link(chains.explorer_url(c['address'], chain), c['address'])}: "
                           f"{_e(_cut_text(c))}</li>" for c in cuts) + "</ul>")

    # graph
    P.append(f"<h2>Where the money went (depth {d['trace_depth']})</h2>")
    P.append("<p class='muted'>Each box links to the address on a block explorer; hover for the full "
             "address. Green: exchange · purple: mixer · red: sanctioned or scam · teal: bridge · "
             "amber: Lightning channel or Monero swap (heuristic) · grey: unlabelled.</p>")
    P.append(f"<div class='graph'>{_svg(d['graph'], chain, frozenset(_weak_set(d)))}</div>")

    # transfers with hashes
    edges = d["graph"]["edges"]
    if edges:
        P.append("<h2>Transfers along the trace</h2><table><tr><th>From</th><th>To</th>"
                 "<th>Amount</th><th>Txs</th><th>First / last (UTC)</th><th>Transactions</th></tr>")
        gnodes = {n["id"]: n for n in d["graph"]["nodes"]}

        def end(a):
            n = gnodes.get(a) or {}
            if n.get("type") == "coinjoin":       # a CoinJoin step, not an address
                return f"<b>{_e(n['label'])}</b> <span class='pill'>{_e(heuristics.tag('coinjoin'))}</span>"
            if n.get("deadend"):                  # an address, with ChainRecon's words, not a label
                return (_link(chains.explorer_url(a, chain), a) + f"<br><b>{_e(deadend.TITLES[n['deadend']])}</b> "
                        f"<span class='pill'>{_e(heuristics.tag(n['deadend']))}</span>")
            lbl = labels.label_of(a)
            return (_link(chains.explorer_url(a, chain), a)
                    + (f"<br><b>{_e(lbl)}</b>" + _weak_pill(d, a) if lbl else ""))

        for e in edges:
            hashes = " ".join(_link(chains.tx_url(h, chain), h[:10] + "…") for h in e.get("hashes", []))
            P.append(f"<tr><td>{end(e['from'])}</td><td>{end(e['to'])}</td>"
                     f"<td class='num'>{_e(_amount(e['value'], sym))}</td><td class='num'>{e['tx']}</td>"
                     f"<td>{_e(_ts(e.get('first_ts')))}<br>{_e(_ts(e.get('last_ts')))}</td>"
                     f"<td>{hashes or '—'}</td></tr>")
        P.append("</table>")

    # signals
    if a.get("signals"):
        P.append("<h2>What the assessment rests on</h2><table><tr><th>Signal</th><th>Observed</th>"
                 "<th>Means</th><th>Confidence</th></tr>")
        for sig in a["signals"]:
            P.append(f"<tr><td>{_e(sig['name'])}</td><td>{_e(sig['observed'])}</td>"
                     f"<td>{_e(sig['implication'])}</td><td>{_e(sig['confidence'])}</td></tr>")
        P.append("</table>")
    for c in a.get("caveats") or []:
        P.append(f"<p class='muted'>Caveat: {_e(c)}</p>")

    # label evidence
    allev = list((d.get("label_evidence") or {}).values())
    ev = [v for v in allev if v.get("known")]
    if ev:
        P.append("<h2>Where each label comes from</h2>"
                 f"<p class='muted'>Labels marked <span class='pill'>{audit.WEAK}</span> rest on a single "
                 "weak source (strength 1/3): verify them independently before acting on them.</p>"
                 "<table><tr><th>Address</th><th>Label</th><th>Where it comes from</th><th>Strength</th></tr>")
        for v in ev:
            P.append(f"<tr><td>{_link(chains.explorer_url(v['address'], chain), v['address'])}</td>"
                     f"<td>{_e(v['name'])} ({_e(v['type'])})"
                     + (f" <span class='pill'>{audit.WEAK}</span>" if v.get("weak") else "") + "</td>"
                     f"<td>{_e(v.get('note')) or '<i>none recorded</i>'}</td>"
                     f"<td>{_e(v.get('strength', 0))}/3 {_e(v.get('source_kind') or '')}</td></tr>")
        P.append("</table>")
    notes = [(v["address"], n) for v in allev for n in v.get("sanctions") or []]
    if notes:
        P.append("<h2>Sanctions claims not on the current list</h2><ul>"
                 + "".join(f"<li>{_link(chains.explorer_url(a, chain), a)}: {_e(n)}</li>" for a, n in notes)
                 + "</ul>")
    black = _blacklists(d)
    if black:
        P.append(f"<h2>Stablecoin blacklists</h2><p>{_e(_BLACKLIST_INTRO)}</p><ul>"
                 + "".join(f"<li>{_link(chains.explorer_url(a, chain), a)}: {_e(n)}</li>" for a, n in black)
                 + "</ul>")

    # summary + counterparties
    P.append("<h2>Subject address</h2><table>")
    subject_rows = [("Balance", f"{s['balance_native']} {s['native_symbol']}"),
                    ("Transfers analysed", s["transfers_analysed"]), ("First seen", s["first_seen"]),
                    ("Last seen", s["last_seen"]), ("Label", s["label"] or "—"),
                    ("Risk score", f"{s['risk_score']}/100")]
    if _screening_text(d):
        subject_rows.append(("Sanctions screening", _screening_text(d)))
    for k, v in subject_rows:
        P.append(f"<tr><th>{_e(k)}</th><td>{_e(v)}</td></tr>")
    P.append("</table>")
    rrows = _risk_rows(d)
    if rrows:
        P.append("<h2>Risk categories</h2><p class='muted'>What a named source says about the address, "
                 "not proof of wrongdoing.</p><table><tr><th>Address</th><th>Category</th><th>Weight</th>"
                 "<th>Basis</th><th>Dataset</th></tr>")
        for a, c in rrows:
            hid = " (hidden on this machine)" if c.get("hidden") else ""
            P.append(f"<tr><td>{_link(chains.explorer_url(a, chain), a)}</td><td>{_e(c['category'] + hid)}</td>"
                     f"<td>{int(c['weight'])}</td><td>{_e(c['basis'])}</td><td>{_e(c['dataset'])}</td></tr>")
        P.append("</table>")
    if d["top_counterparties"]:
        P.append(f"<h2>Largest counterparties</h2><table><tr><th>Address</th><th>Label</th>"
                 f"<th>In ({_e(sym)})</th><th>Out ({_e(sym)})</th><th>Txs</th></tr>")
        for c in d["top_counterparties"]:
            P.append(f"<tr><td>{_link(chains.explorer_url(c['address'], chain), c['address'])}</td>"
                     f"<td>{_e(c['label']) or '—'}{_weak_pill(d, c['address']) if c.get('label') else ''}</td>"
                     f"<td class='num'>{_e(_amount(c['in']))}</td>"
                     f"<td class='num'>{_e(_amount(c['out']))}</td><td class='num'>{c['txs']}</td></tr>")
        P.append("</table>")

    P.append(f"<h2>Method and limits</h2><p>{_e(_METHOD)}</p>")
    if d.get("errors"):
        P.append("<p class='muted'>Parts that could not be read: " + _e("; ".join(d["errors"])) + "</p>")
    where = (f"saved next to this file as <span class='mono'>{_e(json_name)}</span>"
             if json_name else "embedded in this file")
    P.append(f"<p class='muted'>The raw data is {where} (SHA-256 of the JSON: "
             f"<span class='mono'>{digest}</span>) and embedded below for analysts.</p>")
    # JSON inside <script type=application/json> is data, never executed. Every "<" is
    # written as < (still valid JSON), so a crafted token or label name can neither
    # close the element nor push the parser into its "<!--<script" escaping states.
    P.append("<script type='application/json' id='case-data'>" + raw_json.replace("<", "\\u003c")
             + "</script></body></html>")
    return "".join(P)
