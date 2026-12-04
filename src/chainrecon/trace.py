"""Fund-flow tracing: follow outgoing value (native coin or a token) N hops deep."""
from typing import Optional
from rich.tree import Tree
from rich.text import Text

from chainrecon.fetchers import etherscan
from chainrecon.labels import labels
from chainrecon import config, render, assets, prices, offramp, heuristics, coinjoin, deadend, thorchain, chainflip, patterns
from chainrecon import axelar
from chainrecon import ibc


def _outflows(address, chain, top, asset, direction="out", rest=False):
    """Flows for one asset on any supported chain (native coin or a token)."""
    from chainrecon import chains
    return chains.flows(address, chain, top, direction, asset=asset, rest=rest)


def coinjoin_steps(address, chain, asset=None, direction="out"):
    """Where this address's funds entered (out) or came out of (in) CoinJoin rounds.

    One entry per protocol: {protocol, name, confidence, denominations (sats),
    value, tx_count, txids}. The chain's own coin on Bitcoin and Bitcoin Cash
    only; read from the same transfers `flows` reads, so no extra request
    (design.md decision 4; add-cashfusion-detection).
    """
    if chain not in ("btc", "bch") or asset is not None:
        return []
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    near = "from" if direction == "out" else "to"
    groups = {}
    for r in chains.transfers(address, chain):
        if r.get("kind") != "coinjoin" or r.get(near) != me or (r.get("value") or 0) <= 0:
            continue
        g = groups.setdefault(r.get("coinjoin") or "equal-output", {
            "protocol": r.get("coinjoin") or "equal-output", "confidence": r.get("confidence") or "medium",
            "denominations": set(), "value": 0.0, "txids": []})
        g["value"] += r["value"]
        if r.get("denomination"):
            g["denominations"].add(int(r["denomination"]))
        if r.get("hash") and r["hash"] not in g["txids"]:
            g["txids"].append(r["hash"])
    out = []
    for g in sorted(groups.values(), key=lambda g: g["value"], reverse=True):
        g["name"] = coinjoin.name(g["protocol"])
        g["denominations"] = sorted(g["denominations"])
        g["tx_count"] = len(g["txids"])
        out.append(g)
    return out


def coinjoin_title(step, symbol="BTC"):
    """'CoinJoin (Whirlpool, 0.01 BTC, 2 tx)' — the words come from the rules, not the chain."""
    parts = [step["name"]]
    if step["denominations"]:
        parts.append("/".join(f"{d / 1e8:g}" for d in step["denominations"]) + f" {symbol}")
    parts.append(f"{step['tx_count']} tx")
    return f"CoinJoin ({', '.join(parts)})"


def coinjoin_finding(address, step, symbol, price):
    """The heuristic finding for one address and protocol: no label, no risk."""
    return heuristics.mark({
        "address": address, "type": "coinjoin",
        "label": f"CoinJoin ({step['name']}, confidence {step['confidence']}) — "
                 f"{heuristics.tag('coinjoin')}",
        "protocol": step["protocol"], "confidence": step["confidence"],
        "denominations": step["denominations"], "txids": list(step["txids"]),
        "risk": 0, "value_reached": round(step["value"], 8), "symbol": symbol,
        "usd_reached": prices.usd(step["value"], price), "tx_count": step["tx_count"]}, "coinjoin")


def deadend_finding(address, dead, symbol, price):
    """The heuristic finding for a dead end (design.md decision 4): no label, no risk."""
    m = dead["method"]
    return heuristics.mark({
        "address": address, "type": m,
        "label": f"{deadend.TITLES[m]} (confidence {dead['confidence']}) — {heuristics.tag(m)}",
        "confidence": dead["confidence"], "funding_txids": list(dead["funding_txids"]),
        "closing_txids": list(dead["closing_txids"]),
        "txids": list(dict.fromkeys(dead["funding_txids"] + dead["closing_txids"])),
        "risk": 0, "value_reached": dead["value"], "symbol": symbol,
        "usd_reached": prices.usd(dead["value"], price),
        "tx_count": len(dead["funding_txids"]) + len(dead["closing_txids"])}, m)


def mixer_finding(ld, val, cnt, ctx):
    """The heuristic finding for a member of a mixer's cluster: no label, no risk."""
    from chainrecon import mixers
    return heuristics.mark({
        "value_reached": round(val, 6), "symbol": ctx.symbol, "usd_reached": prices.usd(val, ctx.price),
        "address": ld["address"], "type": "mixer-cluster",
        "label": f"funds reach a probable {ld['name']} wallet (heuristic)",
        "text": mixers.lead_line(ld), "entity_id": ld["entity"], "mixer": ld["name"],
        "distance": ld["distance"], "via_tx": ld["via_tx"], "confidence": ld["confidence"],
        "seed_source": ld["seed_source"], "risk": 0, "tx_count": cnt}, mixers.METHOD)


def history_cut(address, chain, asset=None):
    """The cut summary of an EVM or Tron history (native, or the traced token's)
    read past its page cap, or None (add-evm-history-paging decision 5,
    add-erc20-history-paging 6, add-trc20-history-paging 6, add-trx-history-paging 6)."""
    from chainrecon import chains
    rec = chains.history_cut(address, chain, chains.asset_key(asset))
    return chains.cut_summary(rec, token=asset is not None) if rec else None


class _Ctx:
    """Holds constant tracing context so it isn't threaded through every arg."""
    def __init__(self, chain, branching, asset, symbol, price, direction="out"):
        self.flows = {}         # address -> its flows, read once (a channel check looks ahead)
        self.chain = chain
        self.branching = branching
        self.asset = asset
        self.symbol = symbol
        self.price = price
        self.direction = direction
        self.expanded = []      # addresses the walk expanded, and those it drew (flow patterns)
        self.drawn = set()


def _edge_text(ctx, to, val, cnt):
    usd = prices.fmt_usd(prices.usd(val, ctx.price))
    money = f"{val:.4f} {ctx.symbol}"
    tail = f" ≈{usd}" if ctx.price is not None else ""
    arrow = "──▶ " if ctx.direction == "out" else "◀── "
    return Text.assemble(Text(f"──{money} ({cnt} tx){tail}{arrow}"), render.addr_label(to))


def _record_finding(findings, ctx, to, val, cnt, memos=()):
    if findings is None:
        return
    from chainrecon import mixers
    ld = mixers.lead(to, ctx.chain)
    if ld:
        findings.append(mixer_finding(ld, val, cnt, ctx))
    hit = labels.lookup(to)
    if not hit or hit["type"] in ("dex", "service"):
        return
    f = {"address": to, "type": hit["type"], "label": hit["name"],
         "risk": labels.risk_score(to), "value_reached": round(val, 6),
         "symbol": ctx.symbol, "usd_reached": prices.usd(val, ctx.price),
         "tx_count": cnt, "kind": "attribution",
         "entity": hit.get("entity"), "sanctioned_by": hit.get("sanctioned_by") or [],
         "sanctioned_as": hit.get("sanctioned_as") or "",
         "risk_categories": hit.get("risk_categories") or []}
    if memos:
        f["memo"] = ", ".join(memos)
        tags = [int(m[4:]) for m in memos if ctx.chain == "xrp" and m.startswith("tag ")]
        if tags:
            f["dest_tags"] = tags        # what a request to the service names
    findings.append(f)


def _deposit_memos(sender, to, ctx):
    """Memos of `sender`'s deposits into exchange wallet `to` (TON) — each names an
    account; on the XRP Ledger the destination tags ("tag N") into a labelled exchange
    or a shared deposit account (add-xrp-chain decision 5)."""
    from chainrecon import chains
    if ctx.direction != "out":
        return []
    if labels.type_of(to) != "exchange" and not (ctx.chain == "xrp" and chains.shared_deposit(to, "xrp")):
        return []
    return [d["memo"] for d in chains.exchange_deposits(sender, ctx.chain, asset=ctx.asset, only_to=to)]


def _tornado_lines(child, sender, to, ctx, findings):
    """Under an edge into a Tornado Cash pool or router: the sender's deposits and their
    best candidate withdrawals, as heuristic leads (add-tornado-linking decision 7).
    The trace does not follow them."""
    if ctx.direction != "out" or ctx.asset is not None:
        return
    from chainrecon import tornado
    summ = tornado.trace_summary(sender, to, ctx.chain)
    if summ is None:
        return
    if summ["status"] != "found":
        child.add(Text(f"↳ Tornado Cash: {summ['text']}", style="dim"))
        return
    for item in summ["deposits"]:
        line = child.add(Text(f"↳ {tornado.summary_line(item)}", style="magenta"))
        for c in item["candidates"]:
            line.add(Text(tornado.candidate_line(c), style="magenta"))
        if findings is not None:
            findings.append(tornado.finding(sender, item, ctx.symbol))


def thorchain_edge(address, to, chain, asset=None, direction="out"):
    """THORChain transactions on the edge address→to (out) or to→address (in), from the
    chain's own data (spec thorchain-swaps): ([tx hashes], every tx on the edge is one)."""
    if chain not in thorchain.EVM_ROUTER_CHAINS + thorchain.MEMO_CHAINS:
        return [], False
    if chain in thorchain.EVM_ROUTER_CHAINS and not thorchain.is_router(to, chain):
        return [], False            # on EVM chains only a router edge can be THORChain's
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    want = thorchain.DEPOSIT if direction == "out" else thorchain.PAYOUT
    near, far = ("from", "to") if direction == "out" else ("to", "from")
    rows = [r for r in chains.transfers(address, chain, asset=asset)
            if r.get(near) == me and r.get(far) == to and (r.get("value") or 0) > 0 and not r.get("kind")]
    every = {r.get("hash") for r in rows}
    hits = list(dict.fromkeys(r["hash"] for r in rows
                              if r.get("hash") and thorchain.row_kind(r, chain, me) == want))
    return hits, bool(hits) and set(hits) == every


def _thorchain_lines(child, address, to, ctx, findings):
    """Under an edge that is a THORChain or MAYAChain deposit (out) or payout (in): the other
    side of each swap as the protocol records it. When the whole edge is the protocol's,
    returns the protocol's name ("THORChain or MAYAChain" while no record named it), else ""."""
    hashes, whole = thorchain_edge(address, to, ctx.chain, ctx.asset, ctx.direction)
    kind = thorchain.DEPOSIT if ctx.direction == "out" else thorchain.PAYOUT
    proto = thorchain.router_protocol(to, ctx.chain)     # None for a Bitcoin-like memo
    named = {proto} if proto else set()
    for h in hashes:
        res = thorchain.lookup(h, proto)
        if res["status"] == "found":
            named.add(res["protocol"])
        if res["status"] == "found":
            for sw in res["swaps"]:
                child.add(Text(f"↳ {thorchain.swap_text(sw, ctx.direction)}", style="magenta"))
                for leg in sw["out"] if ctx.direction == "out" else []:
                    cmd = thorchain.follow_command(leg)
                    if cmd:
                        child.add(Text(f"  continue there: {cmd}", style="dim"))
        elif res["status"] == "none":
            child.add(Text(f"↳ {res['reason']} (tx {h[:16]}…)", style="dim"))
        else:
            child.add(Text(f"↳ {thorchain.not_looked_up_text(res)} (tx {h[:16]}…)", style="yellow"))
        if findings is not None:
            f = thorchain.finding(address, ctx.chain, h, kind, res)
            amt = sum(x["amount"] or 0 for sw in res["swaps"] for x in sw["in"]) if ctx.direction == "out" else 0
            f.update(risk=0, value_reached=round(amt, 8), symbol=ctx.symbol, usd_reached=None, tx_count=1)
            findings.append(f)
    if not whole:
        return ""
    return " or ".join(thorchain.pname(p) for p in thorchain.MEMO_ORDER if p in named) or "THORChain or MAYAChain"


def _axelar_lines(child, address, to, ctx, findings) -> bool:
    """Under an edge into (out) or from (in) an Axelar address: what each transaction names
    on the other side (spec axelar-bridge). True when the edge is Axelar's."""
    hashes = axelar.edge_hashes(address, to, ctx.chain, ctx.asset, ctx.direction)
    legs, missed = [], {}
    for h in hashes:
        leg, status = axelar.leg_for(ctx.chain, h, address)
        if leg:
            legs.append(dict(leg, tx_hash=leg.get("tx_hash") or h))
        elif status != "none":
            missed.setdefault(status, []).append(h)
    for g in axelar.group(legs):
        child.add(Text(f"↳ {axelar.leg_text(g)}", style="magenta"))
        scan_lines, scan_follow, scan_summary = axelar.scan_group(g, ctx.chain)   # add-axelarscan-legs
        for line in scan_lines:
            child.add(Text(f"  {line}", style="cyan"))
        cmds = [c for c in [axelar.follow_command(g)] + scan_follow if c]
        for cmd in cmds:
            child.add(Text(f"  continue there: {cmd}", style="dim"))
        if findings is not None:
            f = axelar.finding(address, ctx.chain, g["hashes"][0], ctx.direction, g, "found", ctx.symbol)
            f["lines"] = f["lines"] + scan_lines
            f["follow"] = list(dict.fromkeys(f["follow"] + scan_follow))
            f["axelarscan"] = scan_summary
            if scan_follow and not f["follow"][:1] == [axelar.follow_command(g)]:
                f["axelarscan_source"] = axelar.SCAN_SOURCE
            findings.append(f)
    for status, hs in missed.items():
        child.add(Text(f"↳ {axelar.not_looked_up_text(status, hs[0], len(hs))}", style="yellow"))
        if findings is not None:
            findings.append(axelar.finding(address, ctx.chain, hs[0], ctx.direction, None, status, ctx.symbol))
    return bool(hashes)


def _ibc_lines(child, address, to, ctx, findings) -> bool:
    """Under an edge to (out) or from (in) an account on another chain reached by IBC from
    XRPL EVM's Cosmos side: the transfer's chain, channel, amount and fee (spec
    xrplevm-cosmos-side). True when the edge is IBC's; the other chain is not read."""
    legs = ibc.edge_legs(address, to, ctx.chain, ctx.asset, ctx.direction)
    for g in legs:
        child.add(Text(f"↳ {ibc.leg_text(g)}", style="magenta"))
        if findings is not None:
            findings.append(ibc.finding(address, ctx.chain, g, ctx.symbol))
    return bool(legs)


# label types whose node the trace never expands: a channel check would read their history for nothing
_STOP_TYPES = ("exchange", "mixer", "sanctioned", "dex", "bridge")


def _ctx_outflows(ctx, address):
    """An address's flows in this trace, read once."""
    k = address.lower()
    if k not in ctx.flows:
        ctx.flows[k] = _outflows(address, ctx.chain, ctx.branching, ctx.asset, ctx.direction)
    return ctx.flows[k]


def chainflip_edge(address, to, chain, asset=None, direction="out", depth_left=0, branching=0, neighbours=(),
                   flows_of=None):
    """Chainflip rows on the edge address→to (out) or to→address (in), from the chains' own
    data (spec chainflip-swaps): (deposit rows, payout rows, kind) where kind is `vault`
    (to is a Vault), `channel` (to passed the funds on to a Vault, or took a Bitcoin vault
    swap), `payout` (the edge is part of a Chainflip payout) or "".

    Histories are read only where a Vault is in sight: `to` itself, a Vault among `to`'s own
    top flows (the flows the trace reads anyway when it expands `to`, so only while
    `depth_left` > 0), or one among `neighbours` (the other ends of this node's edges)."""
    if chain not in chainflip.CHAINS:
        return [], [], ""
    from chainrecon import chains
    vault_to = chainflip.is_vault(to, chain)

    def rows_here():
        me = chains.norm_addr(address, chain)
        near, far = ("from", "to") if direction == "out" else ("to", "from")
        mine = [r for r in chains.transfers(address, chain, asset=asset)
                if r.get(near) == me and (r.get("value") or 0) > 0 and not r.get("kind")]
        return me, mine, [r for r in mine if r.get(far) == to]

    if direction == "out":
        if vault_to:
            return rows_here()[2], [], "vault"
        if chain == "btc":
            me, _, rows = rows_here()
            marked = [r for r in rows if chainflip.row_kind(r, chain, me) == chainflip.DEPOSIT]
            if marked:
                return marked, [], "channel"
        if depth_left > 0 and labels.type_of(to) not in _STOP_TYPES:
            nxt = flows_of(to) if flows_of else _outflows(to, chain, branching or 10, asset, "out")
            if any(chainflip.is_vault(t, chain) for t, _, _ in nxt):
                ch = chainflip.channel_rows(rows_here()[2], to, chain, asset)
                if ch:
                    return ch, [], "channel"
        return [], [], ""
    if vault_to:
        return [], rows_here()[2], "vault"
    if any(chainflip.is_vault(n, chain) for n in neighbours):
        _, mine, rows = rows_here()
        paid = {r.get("hash") for r in mine if chainflip.is_vault(r.get("from"), chain)}
        if rows and paid and {r.get("hash") for r in rows} <= paid:
            return [], rows, "payout"          # an input swept together with the vault's
    return [], [], ""


def _chainflip_lines(child, address, to, ctx, findings, depth_left, neighbours=()):
    """Under a Chainflip edge: each deposit's swap as Chainflip records it, or the payout note.
    Returns the edge's kind (see chainflip_edge)."""
    deps, pays, kind = chainflip_edge(address, to, ctx.chain, ctx.asset, ctx.direction, depth_left,
                                      ctx.branching, neighbours, lambda a: _ctx_outflows(ctx, a))
    for h in list(dict.fromkeys(r["hash"] for r in deps if r.get("hash"))):
        res = chainflip.lookup(h, ctx.chain)
        if res["status"] == "found":
            for sw in res["swaps"]:
                child.add(Text(f"↳ {thorchain.swap_text(sw, 'out')}", style="magenta"))
                for leg in sw["out"]:
                    cmd = thorchain.follow_command(leg)
                    if cmd:
                        child.add(Text(f"  continue there: {cmd}", style="dim"))
        elif res["status"] == "none":
            child.add(Text(f"↳ {res['reason']} (tx {h[:16]}…)", style="dim"))
        else:
            child.add(Text(f"↳ {chainflip.not_looked_up_text(res)} (tx {h[:16]}…)", style="yellow"))
        if findings is not None:
            f = chainflip.finding(address, ctx.chain, h, chainflip.DEPOSIT, res)
            amt = sum(x["amount"] or 0 for sw in res["swaps"] for x in sw["in"])
            f.update(risk=0, value_reached=round(amt, 8), symbol=ctx.symbol, usd_reached=None, tx_count=1)
            findings.append(f)
    hashes = list(dict.fromkeys(r["hash"] for r in pays if r.get("hash")))
    if hashes:
        child.add(Text(f"↳ {chainflip.PAYOUT_TEXT} ({len(hashes)} tx)", style="cyan"))
        if findings is not None:
            for h in hashes[:20]:
                f = chainflip.finding(address, ctx.chain, h, chainflip.PAYOUT, None)
                f.update(risk=0, value_reached=0, symbol=ctx.symbol, usd_reached=None, tx_count=1)
                findings.append(f)
    return kind


def _expand(node, address, ctx, depth, seen, findings=None, is_root=False):
    if depth <= 0:
        return
    if address.lower() in seen:
        node.add(Text("↳ already visited (cycle)", style="dim")); return
    seen.add(address.lower())
    if not is_root and labels.type_of(address) in ("exchange", "mixer", "sanctioned"):
        node.add(Text("↳ trail ends here (identifiable entity — subpoena / off-chain)", style="dim"))
        return
    if not is_root and labels.type_of(address) == "dex":
        node.add(Text("↳ DEX swap — the funds come back to the sender in another token; "
                      "trace the sender with --asset to follow them", style="cyan"))
        return
    if not is_root and thorchain.is_router(address, ctx.chain):
        name = thorchain.pname(thorchain.router_protocol(address, ctx.chain))
        node.add(Text(f"↳ {name} router — the swaps are shown on the edge above; "
                      f"{name}'s vault pays out on the other chain", style="cyan"))
        return
    if not is_root and chainflip.is_vault(address, ctx.chain):
        if ctx.direction == "out":
            node.add(Text("↳ Chainflip Vault — every user's swaps pass through it; the swaps are shown on the "
                          "edge above, and Chainflip pays out on the other chain", style="cyan"))
        else:
            node.add(Text("↳ Chainflip Vault — it pays out every user's swaps; not followed", style="cyan"))
        return
    if not is_root and labels.type_of(address) == "bridge":
        node.add(Text("↳ bridge — funds leave this chain; run `chainrecon crosschain` "
                      "on the sender to find the destination chain", style="cyan"))
        return
    # A member of a custodial mixer's stored cluster: said as a lead, the trace goes
    # on as for any address of its type (add-custodial-mixers decision 7)
    if not is_root:
        from chainrecon import mixers
        ld = mixers.lead(address, ctx.chain)
        if ld:
            node.add(Text(f"↳ funds reach a probable {ld['name']} wallet "
                          f"[{heuristics.tag(mixers.METHOD)}, {ld['confidence']}]", style="magenta"))
    # Off-ramp heuristic: an unknown wallet that forwards most funds to an
    # exchange is a deposit address — the cash-out / KYC point. Checked in the
    # asset being traced, so the amount below is in the same units.
    if not is_root and labels.type_of(address) == "unknown":
        off = offramp.detect(address, ctx.chain, asset=ctx.asset, stablecoins=False)
        if off:
            pct = int(off["fraction"] * 100)
            node.add(Text(f"↳ off-ramp: ~{pct}% forwarded to {off['exchange']} "
                          f"— likely a deposit address (KYC point) "
                          f"[{heuristics.tag(off['method'])}]", style="green"))
            if findings is not None:
                # the address stays unlabelled: the finding names the method, not an owner
                findings.append(heuristics.mark(
                    {"address": address, "type": "offramp",
                     "label": f"likely {off['company']} deposit ({heuristics.tag(off['method'])})",
                     "company": off["company"], "exchange_address": off["exchange_address"],
                     "risk": 30, "value_reached": round(off["forwarded"], 6),
                     "symbol": ctx.symbol,
                     "usd_reached": prices.usd(off["forwarded"], ctx.price),
                     "tx_count": 0}, off["method"]))
            return
    # A Lightning channel or a Monero swap lock: the trail leaves the chain here
    # (heuristic, spec trace-dead-ends). Native Bitcoin only; the root is traced.
    dead = None if is_root or ctx.asset is not None else deadend.of(address, ctx.chain, ctx.direction)
    if dead:
        node.add(Text(f"↳ {deadend.line(dead['method'], dead['confidence'])}", style="yellow"))
        if findings is not None:
            findings.append(deadend_finding(address, dead, ctx.symbol, ctx.price))
        return
    for step in coinjoin_steps(address, ctx.chain, ctx.asset, ctx.direction):
        usd = prices.fmt_usd(prices.usd(step["value"], ctx.price))
        node.add(Text(f"↳ {coinjoin_title(step, ctx.symbol)} — trail obscured, not followed "
                      f"[{heuristics.tag('coinjoin')}]  {step['value']:.4f} {ctx.symbol}"
                      + (f" ≈{usd}" if ctx.price is not None else ""), style="magenta"))
        if findings is not None:
            findings.append(coinjoin_finding(address, step, ctx.symbol, ctx.price))
    outs = _ctx_outflows(ctx, address)
    ctx.expanded.append(address)
    ctx.drawn.update([address] + [to for to, _, _ in outs])
    _thorchain_unmarked_note(node, address, ctx)
    cut = history_cut(address, ctx.chain, ctx.asset)
    if cut:
        node.add(Text(f"↳ {cut['note']}", style="yellow"))
    cosmos_note = ibc.status_note(address, ctx.chain) if ctx.asset is None else None
    if cosmos_note:
        node.add(Text(f"↳ {cosmos_note}", style="yellow"))
    labels.enrich([to for to, _, _ in outs], ctx.chain)
    for to, val, cnt in outs:
        memos = _deposit_memos(address, to, ctx)
        _record_finding(findings, ctx, to, val, cnt, memos)
        child = node.add(_edge_text(ctx, to, val, cnt))
        _tornado_lines(child, address, to, ctx, findings)
        vault = _thorchain_lines(child, address, to, ctx, findings)
        cf = _chainflip_lines(child, address, to, ctx, findings, depth - 1, [t for t, _, _ in outs])
        if cf in ("channel", "payout"):
            what = ("Chainflip deposit address — not followed (it serves many users); the swap above says "
                    "where the funds went") if cf == "channel" else \
                   "swept together with the Chainflip vault's payout — not followed"
            child.add(Text(f"↳ {what}", style="cyan"))
            continue
        if _ibc_lines(child, address, to, ctx, findings):
            what = ("funds left XRPL EVM's Cosmos side for another chain" if ctx.direction == "out"
                    else "funds came to XRPL EVM's Cosmos side from another chain")
            child.add(Text(f"↳ IBC — {what}; not followed (ChainRecon does not read that chain)", style="cyan"))
            continue
        if _axelar_lines(child, address, to, ctx, findings):
            child.add(Text("↳ Axelar — funds cross chains here; the line above names the other side; "
                           "not followed on this chain", style="cyan"))
            continue
        if vault and not thorchain.is_router(to, ctx.chain):
            # a vault of THORChain's or MAYAChain's: its own history is everyone's swaps
            child.add(Text(f"↳ {vault} vault — not followed; the swap above says where the funds went",
                           style="cyan"))
            continue
        if ctx.chain == "xrp":
            for memo in memos:
                child.add(Text(f"↳ destination {memo} — identifies the depositor at "
                               f"{labels.company(labels.label_of(to), to) if labels.label_of(to) else 'the service'}"
                               ", which holds its KYC", style="bold green"))
            if _shared_deposit_stop(child, to, ctx):
                continue
        else:
            for memo in memos:
                child.add(Text(f"↳ deposit memo {memo} — names one account at "
                               f"{labels.company(labels.label_of(to), to)}, which holds its KYC", style="bold green"))
        _expand(child, to, ctx, depth - 1, seen, findings)


SHARED_DEPOSIT_NOTE = ("shared deposit account (requires destination tags) — likely a service; "
                       "not followed: its other deposits are other customers'")


def _shared_deposit_stop(child, to, ctx) -> bool:
    """An XRP account that requires destination tags is a service's shared deposit
    account: the trace says so and stops there (add-xrp-chain decision 5)."""
    from chainrecon import chains
    if ctx.direction != "out" or not chains.shared_deposit(to, ctx.chain):
        return False
    child.add(Text(f"↳ {SHARED_DEPOSIT_NOTE}", style="cyan"))
    return True


def _thorchain_unmarked_note(node, address, ctx):
    """Offline, a Bitcoin-like history stored before THORChain marks existed has none."""
    from chainrecon import chains, store
    if ctx.chain in thorchain.UTXO_MEMO_CHAINS and ctx.asset is None and chains.OFFLINE \
            and store.thorchain_unmarked(ctx.chain, chains.norm_addr(address, ctx.chain)):
        node.add(Text("↳ THORChain/MAYAChain marks not available: this history was stored before they were "
                      "kept; re-run without --offline", style="dim"))


def build(address, chain, depth, branching, asset=None, direction="out"):
    """Return (tree, findings). direction 'out' follows funds forward, 'in' traces their source."""
    if asset is None:
        from chainrecon import chains as _chains
        symbol = _chains.symbol(chain)
        price = prices.native_price(chain)
    else:
        symbol = asset["symbol"]
        price = prices.token_price(asset["contract"], chain, symbol)
    ctx = _Ctx(chain, branching, asset, symbol, price, direction)

    root = Tree(render.addr_label(address))
    findings = []
    from chainrecon import chains
    with chains.recording() as read:
        _expand(root, address, ctx, depth, set(), findings, is_root=True)
    res = trace_patterns(read, ctx.chain, ctx.asset, ctx.expanded, ctx.drawn | {address})
    pattern_lines(root, res)
    findings.extend(patterns.finding(p, price) for p in res["patterns"])
    return root, findings


def trace_patterns(rows_read, chain, asset, expanded, drawn):
    """Flow patterns of a trace from the rows its walk read (spec flow-patterns)."""
    from chainrecon import chains
    histories = {}
    for a in expanded:
        k = chains.norm_addr(a, chain)
        if k in rows_read:
            address, rows = rows_read[k]
            histories[address] = rows
    return patterns.of_graph(histories, chain, asset, histories.keys(), drawn)


def pattern_lines(root, res):
    """The 'Flow patterns' block under the tree: leads, not labels."""
    notes = patterns.notes(res)
    if not res["patterns"] and not notes:
        return
    block = root.add(Text("Flow patterns (heuristic — leads, not labels)", style="bold magenta"))
    from chainrecon import untrusted
    for p in res["patterns"]:
        block.add(Text(untrusted.plain(patterns.line(p, render.shorten)), style="magenta"))
    for n in notes:
        block.add(Text(n, style="dim"))


def build_tree(address, chain, depth, branching, asset=None, direction="out"):
    tree, _ = build(address, chain, depth, branching, asset, direction)
    return tree


def build_graph(address, chain, depth, branching, asset=None, direction="out"):
    """Return {nodes, edges, symbol} for graph visualization (web UI).

    direction 'out' follows where funds went; 'in' traces where they came from.
    """
    if asset is None:
        from chainrecon import chains as _chains
        symbol = _chains.symbol(chain)
        price = prices.native_price(chain)
    else:
        symbol = asset["symbol"]
        price = prices.token_price(asset["contract"], chain, symbol)

    # Bitcoin / Tron / Solana addresses are case-sensitive (base58); only EVM
    # addresses may be normalized to lowercase.
    from chainrecon import chains as _c
    _norm = lambda a: _c.norm_addr(a, chain)

    nodes = {}
    edges = []
    cuts = []           # addresses whose history was cut at the page cap

    def _node(addr, hop, is_root=False):
        key = _norm(addr)
        if key not in nodes:
            nodes[key] = {
                "id": key,
                "short": render.shorten(addr),
                "type": labels.type_of(addr),
                "label": labels.label_of(addr),
                "entity": labels.entity_of(addr),
                "sanctioned_by": labels.sanctioned_by_of(addr),
                "risk_categories": labels.risk_categories(addr),
                "root": is_root,
                "terminal": False,
                # hop distance from the investigated address — the renderer uses
                # this as the layout level, which keeps the graph compact and
                # ordered instead of letting the library invent deep levels.
                "level": hop,
            }
        else:
            nodes[key]["level"] = min(nodes[key]["level"], hop)
        return nodes[key]

    memo = {}
    expanded = []       # addresses the walk expanded (flow patterns)

    def gflows(addr):
        """An address's flows (and what --branching leaves out), read once."""
        k = addr.lower()
        if k not in memo:
            memo[k] = _outflows(addr, chain, branching, asset, direction, rest=True)
        return memo[k]

    def _walk(addr, d, seen, is_root, hop=0):
        _node(addr, hop, is_root)
        key = _norm(addr)
        if d <= 0 or key in seen:
            return
        seen.add(key)
        if not is_root and labels.type_of(addr) in ("exchange", "mixer", "sanctioned", "bridge", "dex"):
            nodes[key]["terminal"] = True
            return
        dead = None if is_root or asset is not None else deadend.of(addr, chain, direction)
        if dead:
            # the address stays the node (a real address to show), marked as a heuristic stop
            nodes[key].update(terminal=True, deadend=dead["method"], confidence=dead["confidence"],
                              method=dead["method"], kind=heuristics.HEURISTIC,
                              note=deadend.line(dead["method"], dead["confidence"]),
                              txids=list(dict.fromkeys(dead["funding_txids"] + dead["closing_txids"])))
            return
        for step in coinjoin_steps(addr, chain, asset, direction):
            cid = f"coinjoin:{step['protocol']}:{key}"
            nodes[cid] = {"id": cid, "short": coinjoin_title(step, symbol), "type": "coinjoin",
                          "label": coinjoin_title(step, symbol), "root": False, "terminal": True,
                          "level": hop + 1, "protocol": step["protocol"], "confidence": step["confidence"],
                          "method": "coinjoin", "kind": heuristics.HEURISTIC, "txids": list(step["txids"])}
            src, dst = (key, cid) if direction == "out" else (cid, key)
            edges.append({"from": src, "to": dst, "value": round(step["value"], 8), "tx": step["tx_count"],
                          "usd": prices.usd(step["value"], price)})
        # what --branching leaves out, from the same read: the page draws it as a
        # summary node (add-graph-summaries decision 3); the tree and exports ignore it
        outs, others = gflows(addr)
        expanded.append(addr)
        if others["count"]:
            nodes[key]["others"] = {"count": others["count"], "value": round(others["value"], 8),
                                    "tx": others["tx"], "usd": prices.usd(others["value"], price)}
        cut = history_cut(addr, chain, asset)
        if cut:
            nodes[key]["history_cut"] = cut
            cuts.append({"address": key, **cut})
        labels.enrich([to for to, _, _ in outs], chain)
        for to, val, cnt in outs:
            _node(to, hop + 1)
            # arrows always point the way the money actually travelled
            src, dst = (key, _norm(to)) if direction == "out" else (_norm(to), key)
            edge = {"from": src, "to": dst, "value": round(val, 4), "tx": cnt,
                    "usd": prices.usd(val, price)}
            from chainrecon import chains as _ch
            shared = direction == "out" and chain == "xrp" and _ch.shared_deposit(to, chain)
            if direction == "out" and (labels.type_of(to) == "exchange" or shared):
                deps = _ch.exchange_deposits(addr, chain, asset=asset, only_to=to)
                memos = [m["memo"] for m in deps]
                if memos:
                    edge["memo"] = ", ".join(memos)
                tags = [m["dest_tag"] for m in deps if m.get("dest_tag") is not None]
                if tags:
                    edge["dest_tags"] = tags
            hashes, whole = thorchain_edge(addr, to, chain, asset, direction)
            if hashes:
                edge["thorchain"] = hashes[:20]
            cf_dep, cf_pay, cf_kind = chainflip_edge(addr, to, chain, asset, direction, d - 1, branching,
                                                     [t for t, _, _ in outs], lambda a: gflows(a)[0])
            if cf_dep or cf_pay:
                edge["chainflip"] = list(dict.fromkeys(r["hash"] for r in cf_dep + cf_pay if r.get("hash")))[:20]
            edges.append(edge)
            if cf_kind in ("channel", "payout"):
                nodes[_norm(to)].update(terminal=True, note="Chainflip deposit address — not followed"
                                        if cf_kind == "channel" else "swept with a Chainflip payout — not followed")
                continue
            if whole and not thorchain.is_router(to, chain):
                nodes[_norm(to)].update(terminal=True, note="THORChain or MAYAChain vault — not followed")
                continue
            if shared:
                nodes[_norm(to)].update(terminal=True, note=SHARED_DEPOSIT_NOTE)
                continue
            _walk(to, d - 1, seen, False, hop + 1)

    with _c.recording() as read:
        _walk(address, depth, set(), True, 0)
    for n in nodes.values():                 # labels found by enrichment after the node was made
        if n["type"] != "coinjoin":
            n["type"], n["label"] = labels.type_of(n["id"]), labels.label_of(n["id"])
    res = trace_patterns(read, chain, asset, expanded, [k for k, n in nodes.items() if n["type"] != "coinjoin"])
    on = patterns.by_address(res)
    for k, n in nodes.items():
        if k in on:
            n["patterns"] = on[k]
    return {"nodes": list(nodes.values()), "edges": edges,
            "symbol": symbol, "direction": direction, "history_cut": cuts,
            "patterns": patterns.as_json(res, render.shorten)}
