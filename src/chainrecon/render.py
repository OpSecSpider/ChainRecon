"""Terminal rendering helpers (rich)."""
from datetime import datetime, timezone
from rich.table import Table
from rich.tree import Tree
from rich.text import Text

from chainrecon.labels import labels
from chainrecon import config, prices, untrusted


def _ts(unix: str) -> str:
    try:
        return datetime.fromtimestamp(int(unix), tz=timezone.utc).strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return "?"


def addr_label(address: str) -> Text:
    """Coloured address with icon + known label."""
    t = labels.type_of(address)
    color = {
        "sanctioned": "bold red", "mixer": "magenta", "scam": "bold red",
        "bridge": "cyan", "exchange": "green", "unknown": "white",
    }.get(t, "white")
    name = labels.label_of(address)
    short = shorten(address)
    txt = Text()
    txt.append(labels.icon(address) + " ")
    txt.append(short, style=color)
    if name:
        txt.append(f"  [{untrusted.plain(name)}]", style=color + " dim")
    return txt


def profile_table(address: str, chain: str, balance: float, txs: list,
                  native_price=None) -> Table:
    t = Table(title=f"Profile — {address}  ({chain})", show_header=True, header_style="bold")
    t.add_column("Field")
    t.add_column("Value")
    bal_usd = prices.usd(balance, native_price)
    bal_str = f"{balance:.6f} (native)"
    if bal_usd is not None:
        bal_str += f"  ≈ {prices.fmt_usd(bal_usd)}"
    t.add_row("Balance", bal_str)
    t.add_row("Total txs (fetched)", str(len(txs)))
    if txs:
        t.add_row("First seen", _ts(txs[-1]["timeStamp"]))
        t.add_row("Last seen", _ts(txs[0]["timeStamp"]))
    hit = labels.lookup(address)
    if hit:
        t.add_row("Label", untrusted.rich(f"{hit['name']} ({hit['type']})"))
    t.add_row("Risk score", _risk_cell(address))
    return t


def _risk_cell(address: str) -> str:
    """'100/100 — sanctions (OFAC SDN · DPRK3), dprk' with the screening state (escaped)."""
    from chainrecon import risk as risk_mod
    cats = labels.risk_categories(address)
    text = risk_mod.risk_text(labels.risk_score(address), cats)[len("risk "):]
    return untrusted.rich(text + "; " + risk_mod.screening_line(risk_mod.screening()))


def counterparties_table(address: str, txs: list, top: int = 10) -> Table:
    """Aggregate value moved per counterparty."""
    me = address.lower()
    agg = {}  # counterparty -> [in_value, out_value, count]
    for tx in txs:
        frm, to = tx.get("from", "").lower(), tx.get("to", "").lower()
        val = int(tx.get("value", 0)) / config.WEI
        other = to if frm == me else frm
        if not other:
            continue
        rec = agg.setdefault(other, [0.0, 0.0, 0])
        if frm == me:
            rec[1] += val  # outgoing
        else:
            rec[0] += val  # incoming
        rec[2] += 1
    rows = sorted(agg.items(), key=lambda kv: kv[1][0] + kv[1][1], reverse=True)[:top]

    t = Table(title="Top counterparties", header_style="bold")
    t.add_column("Address")
    t.add_column("In", justify="right")
    t.add_column("Out", justify="right")
    t.add_column("Txs", justify="right")
    for other, (vin, vout, cnt) in rows:
        t.add_row(addr_label(other), f"{vin:.4f}", f"{vout:.4f}", str(cnt))
    return t


def profile_rows_table(address: str, chain: str, balance: float, rows: list,
                       native_price=None, symbol: str = "") -> Table:
    """Profile built from normalized transfer rows (works on every chain)."""
    t = Table(title=f"Profile — {address}  ({chain})", show_header=True, header_style="bold")
    t.add_column("Field")
    t.add_column("Value")
    bal_usd = prices.usd(balance, native_price)
    bal_str = f"{balance:.8f} {symbol}".rstrip()
    if bal_usd is not None:
        bal_str += f"  ≈ {prices.fmt_usd(bal_usd)}"
    t.add_row("Balance", bal_str)
    t.add_row("Transfers (fetched)", str(sum(1 for r in rows if r.get("kind") != "coinjoin")))
    rounds = {r.get("hash") for r in rows if r.get("kind") == "coinjoin"}
    if rounds:
        t.add_row("CoinJoin rounds", f"{len(rounds)} (heuristic: coinjoin — mixing, not payments; "
                                     "not counted as transfers or counterparties)")
    rewards: dict = {}
    for r in rows:
        if r.get("kind") == "coinbase":
            g = rewards.setdefault(r.get("pool") or "", [0, 0.0])
            g[0] += 1
            g[1] += r.get("value") or 0.0
    if rewards:
        # newly mined coins: received, never from a counterparty (spec mining-pools)
        t.add_row("Block rewards", Text("\n".join(
            f"{block_reward_text(p)}: {n}, total {v:.8f} {symbol}".rstrip()
            for p, (n, v) in sorted(rewards.items(), key=lambda kv: -kv[1][1]))))
    scripts: dict = {}
    for r in rows:
        if r.get("kind") == "script":
            g = scripts.setdefault(script_text(r.get("script_type") or "", r.get("to") == address), [0, 0.0])
            g[0] += 1
            g[1] += r.get("value") or 0.0
    if scripts:
        # money from or to a script with no address: counted, never a counterparty (spec script-outputs)
        t.add_row("Without an address", Text("\n".join(
            f"{k}: {n}, total {v:.8f} {symbol}".rstrip()
            for k, (n, v) in sorted(scripts.items(), key=lambda kv: -kv[1][1]))))
    if rows:
        t.add_row("First seen", _ts(str(rows[-1].get("timestamp", 0))))
        t.add_row("Last seen", _ts(str(rows[0].get("timestamp", 0))))
    hit = labels.lookup(address)
    if hit:
        t.add_row("Label", untrusted.rich(f"{hit['name']} ({hit['type']})"))
    t.add_row("Risk score", _risk_cell(address))
    return t


def counterparties_rows_table(address: str, chain: str, rows: list, top: int = 10) -> Table:
    """Counterparties from normalized rows (works on every chain)."""
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    agg = {}
    for r in rows:
        frm, to = r.get("from", ""), r.get("to", "")
        other = to if frm == me else frm
        if not other or r.get("kind"):       # plumbing, notes, CoinJoin rounds: not payments
            continue
        rec = agg.setdefault(other, [0.0, 0.0, 0])
        if frm == me:
            rec[1] += r.get("value", 0.0)
        else:
            rec[0] += r.get("value", 0.0)
        rec[2] += 1
    ranked = sorted(agg.items(), key=lambda kv: kv[1][0] + kv[1][1], reverse=True)[:top]

    t = Table(title="Top counterparties", header_style="bold")
    t.add_column("Address")
    t.add_column("In", justify="right")
    t.add_column("Out", justify="right")
    t.add_column("Txs", justify="right")
    for other, (vin, vout, cnt) in ranked:
        t.add_row(addr_label(other), f"{vin:.4f}", f"{vout:.4f}", str(cnt))
    return t


def sources_table(rows: list, symbol: str, top: int = 25) -> Table:
    """Addresses that fed a wallet — in a mass theft, the victim list."""
    t = Table(title=f"Addresses that sent funds here (top {min(top, len(rows))} of {len(rows)})",
              header_style="bold")
    t.add_column("Address")
    t.add_column("Hop", justify="right")
    t.add_column(f"Sent ({symbol})", justify="right")
    t.add_column("Txs", justify="right")
    t.add_column("When (UTC)")
    nfts = any(r.get("nfts") for r in rows)
    if nfts:
        t.add_column("NFTs", justify="right")
    for r in rows[:top]:
        t.add_row(addr_label(r["address"]), str(r.get("hop", 1)),
                  f"{r['value']:.8f}".rstrip("0").rstrip(".") or "0", str(r["txs"]),
                  _ts(str(r.get("first_ts") or 0)), *([str(r.get("nfts") or "")] if nfts else []))
    return t


def timeline_chart(tl: dict, symbol: str, width: int = 42) -> Table:
    """Text histogram of activity over time."""
    t = Table(title="Activity over time", header_style="bold", box=None, pad_edge=False)
    t.add_column("From (UTC)")
    t.add_column("Transfers", justify="right")
    t.add_column("")
    t.add_column(f"In ({symbol})", justify="right")
    t.add_column(f"Out ({symbol})", justify="right")
    peak = max((b["count"] for b in tl["buckets"]), default=0) or 1
    for b in tl["buckets"]:
        if b["count"] == 0:
            continue
        bar = "█" * max(1, int(b["count"] / peak * width))
        t.add_row(_ts(str(b["start"])), str(b["count"]),
                  f"[cyan]{bar}[/cyan]",
                  f"{b['in']:.4f}" if b["in"] else "",
                  f"{b['out']:.4f}" if b["out"] else "")
    return t


def cluster_table(address: str, peers: list) -> Table:
    """Bitcoin common-input-ownership clustering results."""
    t = Table(title=f"Likely same-owner addresses — {address} (heuristic: common-input)", header_style="bold")
    t.add_column("Address")
    t.add_column("Co-signed inputs", justify="right")
    for a, n in peers:
        t.add_row(addr_label(a), str(n))
    return t


def coinjoin_cluster_note(chain: str, skipped: int) -> str:
    """What common-input clustering did with CoinJoin rounds (spec coinjoin-detection)."""
    from chainrecon.fetchers import bitcoin
    if chain not in ("btc", "bch"):
        return f"CoinJoin transactions are not detected on {bitcoin.NETWORKS[chain]['name']}."
    if not skipped:
        return "No CoinJoin transaction among the co-spends (heuristic: coinjoin)."
    return (f"skipped {skipped} CoinJoin transaction{'s' if skipped != 1 else ''} (heuristic: coinjoin) "
            "— a round's inputs belong to many owners, so they link nothing.")


def _day(unix) -> str:
    try:
        return datetime.fromtimestamp(int(unix), tz=timezone.utc).strftime("%Y-%m-%d")
    except (ValueError, TypeError):
        return "?"


def cluster_report(res: dict, show: int = 50):
    """A transitive common-input cluster (spec address-clusters): summary with method,
    confidence, size and completeness, labelled members and members with risk
    categories as leads, the closest members, and the caveat. `res["members"]` carry
    labels (cluster.with_labels). Every chain- or label-derived string is plain Text."""
    from rich.console import Group
    parts = []
    head = Text()
    mixer = res.get("seeded_from")
    if mixer:
        # a custodial mixer's cluster grown from its published addresses (add-custodial-mixers)
        head.append(f"{untrusted.plain(mixer['name'])} mixer cluster", style="bold")
    else:
        head.append("Cluster of ", style="bold")
        head.append(untrusted.plain(res["seed"]), style="bold")
    head.append(f" — heuristic: {res['method']} — confidence {res['confidence']}", style="bold")
    parts.append(head)
    if mixer:
        seeds = res.get("seeds") or []
        gone = sum(1 for x in seeds if x.get("gone"))
        parts.append(Text(f"  grown from {len(seeds) - gone} published address{'es' if len(seeds) - gone != 1 else ''}"
                          f" ({untrusted.plain(mixer.get('source') or 'sources')})"
                          + (f"; {gone} no longer listed (gone), kept as members" if gone else ""), style="dim"))
    parts.append(Text(f"  {untrusted.plain(res['confidence_reason'])}", style="dim"))
    as_of = f" · as of {_day(res['as_of'])}" if res.get("as_of") else ""
    parts.append(Text(f"  {res['size']:,} address{'es' if res['size'] != 1 else ''} · "
                      f"{res['read']:,} of {res['size']:,} histor{'ies' if res['size'] != 1 else 'y'} read"
                      f" ({res.get('reads', 0)} this run){as_of}"))
    for m in res.get("merged_from") or []:
        parts.append(Text(f"  merged with a stored cluster of {m['size']:,} addresses (seed "
                          f"{untrusted.plain(m['seed'])})", style="cyan"))
    if res["complete"]:
        parts.append(Text("  complete: every member's history was read", style="green"))
    else:
        reason = untrusted.plain(res.get("stop_reason") or "not every member was read")
        parts.append(Text(f"  incomplete: {reason}", style="yellow"))
    parts.append(Text("  " + coinjoin_cluster_note(res["chain"], res.get("coinjoins_skipped") or 0), style="dim"))

    ms = res["members"]
    lab = [m for m in ms if m.get("label")]
    if lab:
        parts.append(Text("\nLabelled members (their own labels; a member's label does not label the cluster)",
                          style="bold"))
        for m in lab[:show]:
            line = Text(f"  {untrusted.plain(m['address'])}  ")
            line.append(f"{untrusted.plain(m['label'])} ({untrusted.plain(m.get('type') or 'unknown')})")
            if m.get("not_expanded"):
                line.append(" — not expanded", style="yellow")
            parts.append(line)
    risky = [m for m in ms if m.get("risk_categories")]
    if risky:
        parts.append(Text("\nMembers with risk categories (leads)", style="bold red"))
        for m in risky[:show]:
            cats = ", ".join(untrusted.plain(c["category"]) for c in m["risk_categories"])
            line = Text(f"  {untrusted.plain(m['address'])}  ")
            line.append(f"{untrusted.plain(m.get('label') or '')} — {cats}", style="red")
            parts.append(line)

    t = Table(title=f"Members (closest {min(show, len(ms)):,} of {len(ms):,}; --show N for more)",
              header_style="bold")
    for col, j in (("Address", "left"), ("Distance", "right"), ("Via transaction", "left"),
                   ("Links", "right"), ("History", "left")):
        t.add_column(col, justify=j)
    for m in ms[:show]:
        if m.get("not_expanded"):
            hist = "not expanded (service)"
        elif mixer and (m.get("distance") or 0) == 0 and not m.get("read_at"):
            hist = "seed · not read yet"
        elif m.get("read_at"):
            hist = f"read {_day(m['read_at'])}" + (" · cut" if m.get("cut") else "")
        else:
            hist = "not read yet"
        via = untrusted.plain(m.get("via_tx") or "")
        via = (via[:12] + "…") if len(via) > 13 else via
        t.add_row(Text(untrusted.plain(m["address"])), str(m.get("distance") or 0), Text(via),
                  str(m.get("links") or 0), Text(hist + (" · wide" if m.get("wide") else "")))
    parts.append(Text(""))
    parts.append(t)
    parts.append(Text("\nHeuristic (common-input): addresses that co-sign inputs of one transaction are almost "
                      "always one party's, and the link is transitive. One wrong link (a PayJoin, an unrecognised "
                      "CoinJoin, a shared custodial wallet) joins two owners, so check the via transaction of a "
                      "surprising member. A strong lead, not proof; no address gets a label or risk from it.",
                      style="dim"))
    if mixer:
        parts.append(Text(f"Members other than the published addresses are leads (heuristic: mixer-cluster): "
                          f"probably {untrusted.plain(mixer['name'])}'s wallets, which says who held the coins, "
                          "not what their senders did.", style="dim"))
    return Group(*parts)


def gas_cluster_report(res: dict, symbol: str = "ETH"):
    """EVM clustering by gas funding: the funder, siblings and children, with the caveat."""
    from rich.console import Group
    parts = []
    f = res.get("funder")
    if f:
        who = untrusted.rich(f["address"]) + (untrusted.rich(f"  [{f['label']}]") if f.get("label") else "")
        parts.append(Text.from_markup(f"First funded by {who} — {f['value']:,.4f} {symbol} on {_ts(str(f['timestamp']))}"))
    if res.get("note"):
        parts.append(Text(untrusted.plain(res["note"]), style="yellow"))
    for title, rows, extra in (("Siblings — wallets this funder also set up (heuristic: gas-funding)", res["siblings"], True),
                               ("Children — wallets this one set up (heuristic: gas-funding)", res["children"], False)):
        if not rows:
            continue
        t = Table(title=title, header_style="bold")
        t.add_column("Address")
        t.add_column(f"First funding ({symbol})", justify="right")
        t.add_column("When (UTC)")
        if extra:
            t.add_column("Same day")
            t.add_column("Similar amount")
        for r in rows:
            cells = [addr_label(r["address"]), f"{r['value']:,.4f}", _ts(str(r["timestamp"]))]
            if extra:
                cells += ["yes" if r["same_day"] else "", "yes" if r["similar_amount"] else ""]
            t.add_row(*cells)
        parts.append(t)
    verdict = {"strong": "[bold green]Strong link[/bold green]: one funder set up several wallets the same day, "
                         "or many with similar amounts — what a script spinning up wallets looks like.",
               "moderate": "[bold yellow]Possible link[/bold yellow]: shared first funder, but not the tell-tale "
                           "pattern — check the wallets' activity before acting on it.",
               "none": "[dim]No linked wallets found.[/dim]"}[res.get("strength", "none")]
    parts.append(Text.from_markup(verdict))
    return Group(*parts)


def crosschain_tree(address: str, chain: str, results: list) -> Tree:
    """Render bridge-outs and their likely cross-chain continuations."""
    root = Tree(Text.assemble(addr_label(address), Text(f"  (source chain: {chain})")))
    for r in results:
        out = r["bridge_out"]
        when = _ts(str(out["timestamp"]))
        bnode = root.add(Text(f"🌉 bridged {out['amount']:.4f} via {out['bridge']}  ({when})",
                              style="cyan"))
        if not r["arrivals"]:
            bnode.add(Text("↳ no matching arrival found on other chains "
                           "(try a wider --window / --tol, or funds bridged as a token)",
                           style="dim"))
            continue
        for a in r["arrivals"]:
            bnode.add(Text.assemble(
                Text(f"↳ likely continued on {a['chain'].upper()}: received "
                     f"{a['amount']:.4f} ", style="green"),
                Text(f"(+{a['delay_min']:.0f} min, from "),
                addr_label(a["from"]),
                Text(")"),
            ))
    return root


def block_reward_text(pool: str) -> str:
    """How a coinbase row is named instead of a sender (spec mining-pools)."""
    return f"Block reward ({untrusted.plain(pool) if pool else 'unknown miner'})"


SCRIPT_NAMES = {"p2pk": "P2PK", "multisig": "bare multisig", "op_return": "OP_RETURN",
                "nonstandard": "nonstandard"}


def script_text(script_type: str, incoming: bool) -> str:
    """How a row to or from `script:<type>` is named instead of a counterparty (spec script-outputs)."""
    name = SCRIPT_NAMES.get(script_type, "nonstandard")
    return f"From {name} outputs" if incoming else f"Paid to {name} outputs"


def script_funded_text(script_type: str) -> str:
    """What funder search says when the first incoming coins came from a script without an address."""
    return f"an output without an address ({SCRIPT_NAMES.get(script_type, 'nonstandard')})"


def mined_text(pool: str) -> str:
    """What funder search says when the first incoming coins were a block reward."""
    return f"newly mined coins (block reward, {untrusted.plain(pool) if pool else 'unknown miner'})"


def funding_tree(address: str, hops: list, symbol: str = "ETH") -> Tree:
    """Render a backward funding chain: target ← funder ← funder …"""
    root = Tree(addr_label(address))
    if not hops:
        root.add(Text("no inbound funding tx found (first-funded internally, or too old)",
                      style="dim"))
        return root
    node = root
    for h in hops:
        when = _ts(h["timestamp"])
        if h.get("coinbase"):
            node = node.add(Text(f"◀── {mined_text(h.get('pool'))}: {h['value']:.4f} {symbol}  ({when})"))
            node.add(Text("↳ the trail starts here: no address funded newly mined coins", style="dim"))
            break
        if h.get("script"):
            node = node.add(Text(f"◀── funded from {script_funded_text(h['script'])}: "
                                 f"{h['value']:.4f} {symbol}  ({when})"))
            node.add(Text("↳ the trail stops here: ChainRecon follows addresses, and this script has none",
                          style="dim"))
            break
        how = "activated by" if h.get("activated") else "funded by"
        edge = Text(f"◀── {how} {h['value']:.4f} {symbol}  ({when})  "
                    + (f"tx {h['hash'][:12]}…  " if h.get("activated") and h.get("hash") else ""))
        node = node.add(Text.assemble(edge, addr_label(h["funder"])))
        if h["terminal"]:
            kind = h["funder_type"]
            note = {"exchange": "KYC identification point",
                    "mixer": "mixer — trail obscured",
                    "sanctioned": "sanctioned entity",
                    "bridge": "cross-chain bridge"}.get(kind, kind)
            node.add(Text(f"↳ chain ends at {kind} ({note})", style="dim"))
    return root


def drain_report(res: dict):
    """What `chainrecon check` prints: verdict, what was taken, where it went, what to do."""
    from rich.console import Group
    from rich.panel import Panel
    verdict = {
        "drained": ("[bold red]DRAINED[/bold red] — someone who has this wallet's key or seed "
                    "phrase emptied it.", "red"),
        "suspicious": ("[bold yellow]POSSIBLY DRAINED[/bold yellow] — the wallet was emptied to a new "
                       "address. If you did not send it, treat the key as leaked.", "yellow"),
        "no_drain": ("[bold green]No drain found[/bold green] in the history read.", "green"),
    }[res["verdict"]]
    parts = [Text.from_markup(verdict[0])]
    for r in res.get("reasons", []):
        parts.append(Text(f"  • {r}"))
    for f in res.get("flagged", []):
        sent = ", ".join(f"{v:,.4f} {k}" for k, v in f["amounts"].items())
        parts.append(Text.from_markup(
            f"\n[bold yellow]Sent to an address on a {'sanctions' if f['type'] == 'sanctioned' else 'phishing'} "
            f"list:[/bold yellow] {untrusted.rich(sent)} to {untrusted.rich(f['address'])} {untrusted.rich('[' + f['label'] + ']')}, "
            f"first on {_ts(str(f['first']))} UTC ({f['txs']} transaction(s))"))
    if any(f["type"] == "scam" for f in res.get("flagged", [])):
        parts.append(Text("  If you did not mean to pay it, a fake site or a token approval you signed took "
                          "it: revoke this wallet's token approvals and move what is left."))
    if res["verdict"] != "no_drain":
        taken = ", ".join(f"{v:,.4f} {k}" for k, v in res.get("assets", {}).items())
        if res.get("nfts"):
            taken += f"{', ' if taken else ''}{res['nfts']} NFT"
        t = Table(show_header=False, box=None, pad_edge=False)
        t.add_column(style="dim")
        t.add_column()
        t.add_row("when (UTC)", _ts(str(res.get("start") or 0)))
        t.add_row("taken", untrusted.rich(taken or "—"))
        t.add_row("to", untrusted.rich(res["to"] + (f"  [{res['to_label']}]" if res.get("to_label") else "")))
        if res.get("other_wallets_same_hour") is not None:
            t.add_row("same hour", f"this address emptied {res['other_wallets_same_hour']} other wallet(s)")
        parts += [Text(""), t]
        if res.get("next"):
            nx = Table(title="Where the money went next — the memo names one account at the exchange",
                       header_style="bold")
            nx.add_column("Exchange")
            nx.add_column("Memo", style="bold green")
            nx.add_column("Amount", justify="right")
            nx.add_column("Deposited from")
            for d in res["next"]:
                amt = f"{d['value']:,.4f} {d['symbol']}" if d.get("value") is not None else "—"
                nx.add_row(untrusted.rich(d["exchange"]), untrusted.rich(d.get("memo") or "—"), amt,
                           untrusted.rich(shorten(d["from"])))
            parts += [Text(""), nx]
        steps = ["This seed phrase is burned. Make a new wallet with a new seed phrase; never type it "
                 "into a site, bot or \"support\" chat again.",
                 "Send nothing to this wallet — " + ("the attacker took money that arrived after the "
                                                     "drain, too." if res.get("resweeps") else
                                                     "anything that arrives can be taken."),
                 "Other wallets made from the same seed phrase (other versions, other networks) are "
                 "exposed too: move them first."]
        left = [f"{x['amount']:,.4f} {x['symbol']}" for x in res.get("remaining_tokens", [])]
        if res.get("remaining_nfts"):
            left.append(f"{res['remaining_nfts']} NFT")
        if left:
            steps.insert(1, "Move what is still here to the new wallet right away: " + ", ".join(left) + ".")
        if any(d.get("memo") for d in res.get("next", [])):
            steps.append("Report it to the police and to the exchange above, quoting the memo and the "
                         "transaction: the exchange can freeze the account and identify its owner.")
        else:
            steps.append("Report it to the police with this wallet, the receiving address and the time.")
        parts += [Text(""), Text("What to do now", style="bold")]
        parts += [Text(f"  {i}. {s}") for i, s in enumerate(steps, 1)]
    return Panel(Group(*parts), title=f"Drain check — {res['address']} ({res['chain']})",
                 border_style=verdict[1])


def deposits_table(deposits: list) -> Table:
    """Exchange deposits made with a memo — each memo names one account at the exchange.
    On the XRP Ledger the destination tag does, at a labelled exchange or at a shared
    deposit account (one that requires tags)."""
    xrp = any(d.get("dest_tag") is not None for d in deposits)
    t = Table(title=("Deposits with a destination tag — the tag identifies one customer at the service (KYC)"
                     if xrp else "Exchange deposits — the memo names one account at the exchange (KYC)"),
              header_style="bold")
    t.add_column("Deposit account" if xrp else "Exchange wallet")
    t.add_column("Tag" if xrp else "Memo", style="bold green")
    t.add_column("Amount", justify="right")
    t.add_column("Txs", justify="right")
    for d in deposits:
        who = d["exchange"] or f"{d['exchange_address']} (shared deposit account)"
        t.add_row(untrusted.rich(who), untrusted.rich(d["memo"]), f"{d['value']:,.4f} {untrusted.rich(d['symbol'])}",
                  str(d["txs"]))
    return t


def holdings_table(address: str, chain: str, holdings: list, show_all: bool = False) -> Table:
    """Token holdings with per-token and total USD value.

    Spam and counterfeit tokens (see spam.py) are left out unless `show_all`;
    they never count towards the total either way. Prices are looked up once, in
    batches (prices.token_prices); a token without a price shows '—', the caption
    says why, and the total is then the total of priced tokens only.
    """
    hidden = [h for h in holdings if h.get("spam")]
    shown = holdings if show_all else [h for h in holdings if not h.get("spam")]
    real = [h for h in holdings if not h.get("spam")]
    price_of = prices.token_prices(real, chain)
    unpriced: dict = {}
    for h in real:
        if price_of.get((h["contract"] or "").lower()) is None:
            why = prices.token_reason(chain, h["contract"])
            words = why[1] if why else "DefiLlama has no price"
            unpriced[words] = unpriced.get(words, 0) + 1
    caption = []
    if hidden and not show_all:
        caption.append(f"{len(hidden)} spam or counterfeit token(s) hidden — --all shows them")
    for words, n in unpriced.items():
        if words.startswith("over the "):
            caption.append(f"{n} token(s) not priced: {words}")
        else:
            caption.append(f"{n} token(s) without a price: {words}")
    oldest = prices.oldest_cached()
    if oldest is not None:
        caption.append("prices from local cache, oldest "
                       + datetime.fromtimestamp(oldest, timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    t = Table(title=f"Token holdings — {address}  ({chain})", header_style="bold",
              caption="\n".join(caption) or None)
    t.add_column("Token")
    t.add_column("Amount", justify="right")
    t.add_column("USD", justify="right")
    t.add_column("Txs", justify="right")
    if show_all:
        t.add_column("Note")
    total = 0.0
    for h in shown:
        if h.get("spam"):
            usd = None
        else:
            usd = prices.usd(h["net"], price_of.get((h["contract"] or "").lower()))
        if usd is not None:
            total += usd
        cells = [untrusted.rich(h["symbol"]), f"{h['net']:.4f}", prices.fmt_usd(usd), str(h["txs"])]
        if show_all:
            cells.append(f"[red]{untrusted.rich(h['spam'])}[/red]" if h.get("spam") else "")
        t.add_row(*cells)
    t.add_section()
    label = "Total (priced tokens)" if unpriced else "Total"
    t.add_row(f"[bold]{label}[/bold]", "", f"[bold]{prices.fmt_usd(total)}[/bold]", "",
              *([""] if show_all else []))
    return t


# ---------------------------------------------------------------- Tornado Cash
# add-tornado-linking decision 9: a candidate is a possible pairing, never
# "withdrew", "owner" or "same person".

def _ago(seconds: int) -> str:
    s = int(seconds or 0)
    if s < 3600:
        return f"{s // 60} min"
    if s < 86400:
        return f"{s / 3600:.1f} h"
    return f"{s / 86400:.1f} days"


def shorten(a) -> str:
    """First 10 and last 6 characters; a Bitcoin Cash address without its constant
    "bitcoincash:" prefix, which would otherwise fill the first part."""
    a = a or ""
    if a.startswith("bitcoincash:"):
        a = a[len("bitcoincash:"):]
    return a[:10] + "…" + a[-6:] if len(a) > 20 else a


def _short(a) -> str:
    return shorten(untrusted.plain(a or ""))


def tornado_event_line(e: dict) -> str:
    """'deposit of 10 ETH into Tornado Cash: 10 ETH, 2021-03-01, tx 0x…' (text, no markup)."""
    who = f" from {e['sender']}" if e["kind"] == "deposit" and e.get("sender") else ""
    if e["kind"] == "withdrawal":
        who = f" to {e.get('recipient', '?')}" + (f" via relayer {e['relayer']}" if e.get("relayer") else "")
    verb = "deposit of" if e["kind"] == "deposit" else "withdrawal of"
    prep = "into" if e["kind"] == "deposit" else "from"
    return (f"{verb} {e.get('amount', '?'):g} {e.get('asset', '')} {prep} Tornado Cash: {e.get('pool_name', '')}"
            f"{untrusted.plain(who)}, {_day(e.get('time'))}, tx {untrusted.plain(e.get('tx', ''))}")


def tornado_candidates_table(item: dict, title: str = "") -> Table:
    is_dep = item["event"]["kind"] == "deposit"
    t = Table(title=title or None, header_style="bold", show_lines=False)
    for col in ("#", "Possible " + ("withdrawal" if is_dep else "deposit"), "After" if is_dep else "Before",
                "Confidence", "Methods (heuristic)"):
        t.add_column(col)
    for i, c in enumerate(item["candidates"], 1):
        o = c["other"]
        who = o.get("recipient") if is_dep else o.get("sender")
        main = f"{_short(who) or '(sender unknown)'}  tx {_short(o.get('tx'))}"
        if o.get("relayer"):
            main += "  (relayer)"
        meths = "; ".join(f"{m['method']} ({m['confidence']}): {m['evidence']}" for m in c["methods"]) or "time order only"
        t.add_row(str(i), Text(main), _ago(c["delay_seconds"]), c["confidence"], Text(untrusted.plain(meths)))
    return t


def tornado_link_report(res: dict):
    """Renderables for `tornado link` (and reused by profile)."""
    from rich.console import Group
    out = []
    if not res.get("synced"):
        return Group(Text(res.get("note") or "", style="yellow"))
    for kind in ("deposits", "withdrawals"):
        for item in res[kind]:
            out.append(Text(tornado_event_line(item["event"]), style="bold"))
            if item.get("note"):
                out.append(Text(f"  {item['note']}", style="yellow"))
            extra = f"; {item['not_scored']:,} more not scored" if item.get("not_scored") else ""
            out.append(Text(f"  {item['scored']:,} {'withdrawals' if kind == 'deposits' else 'deposits'} of the pool "
                            f"within {item['window_days']} days scored{extra}", style="dim"))
            if item["candidates"]:
                out.append(tornado_candidates_table(item))
    if res.get("note"):
        out.append(Text(res["note"], style="yellow"))
    h = res.get("histories")
    if h:
        if h.get("note"):
            out.append(Text(f"histories: {h['note']}", style="dim"))
        else:
            out.append(Text(f"histories read: {len(h.get('read') or [])}"
                            + (f", failed: {len(h['failed'])}" if h.get("failed") else ""), style="dim"))
    out.append(Text("A candidate is a possible pairing found by a heuristic, not proof that one person made both "
                    "transactions. It concerns someone's privacy; check it before acting on it.", style="dim"))
    return Group(*out)


def tornado_status_table(st: dict, pools: list) -> Table:
    t = Table(title="Tornado Cash pool events stored", header_style="bold")
    for col in ("Pool", "Deposits", "Withdrawals", "Deposits without sender", "Stored to block", "Last sync"):
        t.add_column(col)
    for p in pools:
        v = st["pools"].get(p["address"], {})
        cur = st["cursors"].get((p["address"], "events"), {})
        t.add_row(p["name"], f"{v.get('deposits', 0):,}", f"{v.get('withdrawals', 0):,}",
                  f"{v.get('no_sender', 0):,}", f"{cur['last_block']:,}" if cur else "not synced",
                  _day(cur.get("updated")) if cur else "")
    return t


# ------------------------------------------------------------ exposure (add-indirect-exposure 1.3)
def _amt(v, usd, sym) -> str:
    s = f"{v:,.8f}".rstrip("0").rstrip(".") + f" {sym}"
    return s + (f" ≈ ${usd:,.2f}" if usd is not None else "")


def _share(part, whole) -> str:
    if not whole:
        return "—"
    p = 100 * part / whole
    return "<1%" if 0 < p < 1 else f"{p:.0f}%"


def exposure_lines(res: dict) -> list:
    """Rich renderables for `chainrecon exposure`: a direct table per direction and,
    when asked, the indirect tables with unresolved reasons. Chain text as plain Text."""
    sym = res.get("symbol") or ""
    out = [Text(f"Counterparties of {untrusted.plain(res['address'])} on {res['chain']} (direct)", style="bold")]
    if res.get("cut"):
        out.append(Text(f"  latest {res.get('rows', 0)} transfers read — shares cover those only", style="yellow"))
    left = [f"{res[k]} {t}" for k, t in (("self", "self-transfers"), ("coinjoin", "CoinJoin rows"),
                                         ("fake", "fake / lookalike")) if res.get(k)]
    for d, title in (("in", "Received from"), ("out", "Sent to")):
        groups = res.get(d) or []
        total = sum(g["value"] for g in groups)
        t = Table(title=title, title_justify="left", show_lines=False)
        for c in ("category", "amount", "share", "transfers", "counterparties", "largest"):
            t.add_column(c, justify="right" if c in ("share", "transfers", "counterparties") else "left")
        for g in groups:
            top = g["top"][0] if g["top"] else {}
            who = top.get("label") or top.get("address") or ""
            if top.get("via") == "cluster":
                who += " (via cluster, heuristic)"
            t.add_row(g["text"], _amt(g["value"], g["usd"], sym), _share(g["value"], total), str(g["txs"]),
                      str(g["counterparties"]), Text(untrusted.plain(shorten(who) if who == top.get("address") else who)))
        out.append(t if groups else Text(f"{title}: nothing", style="dim"))
    if left:
        out.append(Text("  left out: " + ", ".join(left), style="dim"))
    if not res.get("priced"):
        out.append(Text("  no price: shares by native value", style="dim"))
    ind = res.get("indirect")
    if not ind:
        return out
    out.append(Text(f"Indirect exposure — heuristic, {ind['method']}: unlabelled counterparties followed up to "
                    f"{ind['hops']} hop(s); {ind['reads']} of at most {ind['reads_max']} histories read", style="bold magenta"))
    out.append(Text(f"  sent: followed forward after each receipt; received: backward before each payment; "
                    f"paths under {ind['small']:.0%} of the unlabelled value stop; addresses with "
                    f"{ind['busy']:,}+ transfers are not crossed", style="dim"))
    for d, title in (("in", "Received — where the unlabelled senders' money came from"),
                     ("out", "Sent — where the money sent to unlabelled counterparties went")):
        side = ind[d]
        if not side["base"]:
            out.append(Text(f"{title}: no unlabelled counterparties", style="dim"))
            continue
        t = Table(title=f"{title} ({_amt(side['base'], side['usd'], sym)})", title_justify="left")
        for c in ("category", "amount", "share", "hops", "largest", "path"):
            t.add_column(c, justify="right" if c in ("share", "hops") else "left")
        for g in side["groups"]:
            top = g["top"][0] if g["top"] else {}
            who = top.get("label") or shorten(top.get("address") or "")
            path = " → ".join(shorten(p) for p in top.get("path") or [])
            t.add_row(g["text"], _amt(g["value"], g["usd"], sym), _share(g["value"], side["base"]),
                      str(g["min_hops"]), Text(untrusted.plain(who)), Text(untrusted.plain(path)))
        for u in side["unresolved"]:
            t.add_row(Text(f"unresolved: {u['text']}", style="dim"), _amt(u["value"], u["usd"], sym),
                      _share(u["value"], side["base"]), "", "", "")
        out.append(t)
    for e in ind.get("errors") or []:
        out.append(Text(f"  read failed: {untrusted.plain(e)}", style="yellow"))
    return out
