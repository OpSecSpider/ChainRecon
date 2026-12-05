"""One-command investigation for people who aren't investigators.

`chainrecon investigate <address>` runs the whole analysis — profile, trace,
first-funder, off-ramp — then answers the question a victim actually has:
*what do I do now?*

The guidance is deliberately conservative. Recovering stolen crypto is rare and
depends on exchanges and law enforcement, not on this tool. Overpromising to
someone who just lost money would be its own kind of harm, so the wording says
what is realistically possible and what isn't.
"""
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from chainrecon import coinjoin, chains, deadend, prices, report as report_mod, trace as trace_mod
from chainrecon import freeze as freeze_mod, funder as funder_mod, heuristics, offramp as offramp_mod, poisoning
from chainrecon.labels import labels
from chainrecon import untrusted
from chainrecon import thorchain as thorchain_mod


def _dedupe(findings: List[dict]) -> List[dict]:
    best: Dict[tuple, dict] = {}
    for f in findings:
        # a CoinJoin step is its own finding beside whatever else the address is
        k = (f["address"], f.get("protocol") if f.get("method") == "coinjoin" else
             (f["pattern"], f["first"]) if f.get("type") == "pattern" else None)
        cur = best.get(k)
        if cur is None or f["value_reached"] > cur["value_reached"]:
            best[k] = f
    return sorted(best.values(), key=lambda f: f["risk"], reverse=True)


def analyse(address: str, chain: str = "eth", asset: Optional[dict] = None,
            depth: int = 3, branching: int = 3) -> dict:
    """Run every check and return a structured result (no printing)."""
    result = {
        "address": address, "chain": chain,
        "asset": asset["symbol"] if asset else chains.symbol(chain), "depth": depth,
        "generated": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "errors": [],
    }

    hit = labels.lookup(address)
    result["label"] = hit["name"] if hit else None
    result["type"] = labels.type_of(address)
    result["risk"] = labels.risk_score(address)

    try:
        result["balance"] = chains.balance(address, chain)
        rows = chains.transfers(address, chain, limit=1000, asset=asset)
        result["transfers"] = len(rows)
        result["first_seen"] = rows[-1]["timestamp"] if rows else None
        result["last_seen"] = rows[0]["timestamp"] if rows else None
        # the address's own fans, from the history just read (spec flow-patterns)
        from chainrecon import patterns as patterns_mod
        result["patterns"] = patterns_mod.of_address(address, chain, rows, asset)
    except chains.ChainError as e:
        result["errors"].append(str(e))
        result["balance"], result["transfers"] = 0.0, 0
        result["patterns"] = None

    try:
        tree, findings = trace_mod.build(address, chain, depth, branching, asset)
        result["tree"] = tree
        # THORChain swaps are links, kept apart from findings about owners (spec thorchain-swaps)
        result["links"] = list({(f["chain"], f["tx"]): f for f in findings if f.get("kind") == "link"}.values())
        result["findings"] = _dedupe([f for f in findings if f.get("kind") != "link"])
    except chains.ChainError as e:
        result["errors"].append(str(e))
        result["tree"], result["findings"], result["links"] = None, [], []
    note = prices.price_note(chain, asset)
    if note:
        result["errors"].append(note)

    # where did the money end up?
    types = {f["type"] for f in result["findings"]}
    result["exchanges"] = [f for f in result["findings"] if f["type"] in ("exchange", "offramp")]
    result["mixers"] = [f for f in result["findings"] if f["type"] == "mixer"]
    result["sanctioned"] = [f for f in result["findings"] if f["type"] == "sanctioned"]
    result["bridges"] = [f for f in result["findings"] if f["type"] == "bridge"]
    result["coinjoins"] = [f for f in result["findings"] if f.get("method") == "coinjoin"]
    result["deadends"] = [f for f in result["findings"] if f.get("method") in deadend.TITLES]

    try:
        result["funding"] = funder_mod.funding_chain(address, chain, 6)
    except chains.ChainError as e:
        result["errors"].append(str(e))
        result["funding"] = []

    try:
        result["offramp"] = offramp_mod.detect(address, chain)
    except Exception:
        result["offramp"] = None

    try:
        result["poisoning"] = poisoning.baited_payments(address, chain)
    except chains.ChainError:
        result["poisoning"] = []

    # an exchange's own wallet is the exchange's to freeze, not the issuer's
    result["freeze"] = [] if result["type"] == "exchange" else freeze_mod.check(address, chain)
    # what the stored blacklists say beside it: a snapshot, used when the live
    # check could not run (add-stablecoin-freeze-facts)
    result["freeze_facts"] = freeze_mod.combine(
        result["freeze"], freeze_mod.stored(address, chain),
        reason=("exchange wallet, ask the exchange rather than the issuer"
                if result["type"] == "exchange" else None))

    result["guidance"] = build_guidance(result)
    return result


def build_guidance(r: dict) -> dict:
    """Turn findings into plain-language next steps."""
    steps: List[dict] = []
    exchanges = r["exchanges"]
    # an off-ramp finding names its company; its label text is the heuristic's, not a name
    ex_names = sorted({f.get("company") or labels.company(f["label"], f.get("address")) for f in exchanges}) if exchanges else []

    if exchanges:
        headline = ("Good news, relatively speaking: the trail reaches a "
                    "cryptocurrency exchange. That is the single best outcome for a "
                    "victim, because exchanges verify their customers' identity.")
        if all(heuristics.is_heuristic(f) for f in exchanges):
            headline = ("The trail probably reaches a cryptocurrency exchange: the last wallet "
                        "forwards most of what it receives to one exchange, so it is likely a "
                        "deposit address there. That is a heuristic (offramp-forwarding), not a "
                        "label — but it is the best lead for a victim, because exchanges verify "
                        "their customers' identity.")
        steps.append({
            "title": f"Contact {', '.join(ex_names)} immediately",
            "body": ("Exchanges can freeze funds and know who owns the receiving account, "
                     "but only they can act on it — and only quickly. Find their support "
                     "page and ask to be put through to the compliance / law-enforcement "
                     "team; say the words \"stolen funds\" and \"deposit address\". "
                     "Attach the report this tool just saved."),
            "urgent": True,
        })
    elif r["mixers"]:
        headline = ("The funds were sent into a mixer (a privacy service). On-chain the "
                    "trail effectively ends there — this is the hardest outcome, and "
                    "tracing further is not reliably possible with public data.")
    elif r.get("coinjoins"):
        names = ", ".join(sorted({coinjoin.name(f["protocol"]) for f in r["coinjoins"]}))
        headline = (f"Some of the funds went into a CoinJoin round ({names}), where many people's "
                    "coins are mixed in one transaction, so the trail cannot be followed through it "
                    "with public data. That is a heuristic (coinjoin), not a label: it says nothing "
                    "about who the round's other participants are.")
    elif r.get("deadends"):
        names = " and ".join(deadend.TITLES[m] for m in dict.fromkeys(f["method"] for f in r["deadends"]))
        methods = ", ".join(dict.fromkeys(f["method"] for f in r["deadends"]))
        headline = (f"Some of the funds went into a {names}, where the trail leaves the Bitcoin chain "
                    "(payments inside a Lightning channel are off-chain; the other side of a swap is on "
                    f"Monero), so it cannot be followed further with public data. That is a heuristic "
                    f"({methods}), not a label: it says nothing about who is on the other side.")
    elif any(f.get("looked_up") == "found" for f in r.get("links") or []):
        follows = list(dict.fromkeys(c for f in r["links"] for c in f.get("follow") or []))
        names = " and ".join(dict.fromkeys(thorchain_mod.pname(f.get("protocol")) for f in r["links"]
                                           if f.get("looked_up") == "found"))
        found = [f for f in r["links"] if f.get("looked_up") == "found"]
        if all(f.get("protocol") == "ibc" for f in found):
            headline = ("Some of the funds left XRPL EVM by IBC for a Cosmos chain (named in the report). The "
                        "transfer itself names the account there, but ChainRecon does not read that chain: look "
                        "the account up in that chain's explorer — a link named by the transfer, not a guess.")
        elif all(f.get("protocol") in ("axelar", "ibc") for f in found):
            headline = ("Some of the funds crossed to another blockchain through Axelar. The transfer itself names "
                        "the address on the other chain (in the XRP Ledger memo or the contract call), so the "
                        "trail continues there — a link named by the sender, not a guess; check that it arrived.")
        else:
            headline = (f"Some of the funds were swapped through {names} to another blockchain. The protocol's "
                        "own record of the swap (read from its Midgard or status API) names the address and transaction on the "
                        "other chain, so the trail continues there — a link, not a guess.")
        steps.append({
            "title": "Continue the trace on the other chain",
            "body": ("Run: " + "; ".join(follows[:5])) if follows else
                    "The payout is on a chain ChainRecon does not read, or still pending; see the report.",
            "urgent": False,
        })
    elif r["sanctioned"]:
        headline = ("The funds moved to wallets on international sanctions lists, which "
                    "usually means an organised group. Law enforcement is the only "
                    "realistic route here — but such cases are actively investigated.")
    elif r["bridges"]:
        headline = ("The funds were moved to another blockchain through a bridge. The "
                    "trail continues on the destination chain rather than ending.")
        steps.append({
            "title": "Continue the trace on the other chain",
            "body": "Run: chainrecon crosschain <address> --window 48",
            "urgent": False,
        })
    else:
        headline = ("The funds have not yet reached an exchange or mixer within the "
                    "traced depth — they are sitting in wallets, or moved further than "
                    "this trace looked.")
        steps.append({
            "title": "Look deeper",
            "body": "Run the trace again with a larger --depth (4 or 5).",
            "urgent": False,
        })

    lured = r.get("poisoning") or []
    if lured:
        x = lured[0]
        like = (f", made to look like {x['imitates']}, an address the sender had really "
                f"used before" if x["imitates"] else "")
        steps.insert(0, {
            "title": "How it happened: address poisoning",
            "body": (f"{x['payer']} sent {x['paid']:.2f} {x['symbol']} to this address{like}. "
                     "Before that, this address had planted itself in that wallet's "
                     "history, so it was copied from there by mistake. Tell the exchange "
                     "and the police it is an address-poisoning case. Never copy an "
                     "address from your transaction history; check your own wallet for "
                     "other look-alikes with: chainrecon poisoning YOUR_ADDRESS"),
            "urgent": False,
        })

    for n in r.get("freeze_facts") or []:
        if n["state"] == "snapshot":
            steps.insert(0, {
                "title": f"Listed as blacklisted by {n['issuer']} ({n['token']}) in a stored snapshot",
                "body": (f"{n['text'][0].upper() + n['text'][1:]}. This is the issuer's list as of "
                         "that snapshot, not a live reading: check the address again online before "
                         f"telling the police or {n['issuer']} that it is frozen. A blacklisting is "
                         "not evidence that the owner did anything wrong."),
                "urgent": False,
            })
        elif n["state"] == "history":
            steps.insert(0, {
                "title": f"No longer frozen by {n['issuer']}",
                "body": (f"{n['text'][0].upper() + n['text'][1:]}. Any {n['token']} here can move "
                         "again."),
                "urgent": False,
            })
    for e in r.get("freeze") or []:
        if e.get("frozen"):
            steps.insert(0, {
                "title": freeze_mod.describe_frozen(e),
                "body": ("It cannot be moved. Frozen funds can be returned to victims, but only "
                         f"through a legal process: tell the police and {e['issuer']} that you "
                         "are a victim of this address, and include this report."),
                "urgent": True,
            })
        elif e.get("actionable"):
            steps.insert(0, {
                "title": f"Ask for a freeze: {e['movable']:,.2f} {e['token']} is still here",
                "body": (f"{e['how']} It can be moved at any moment, so this is the most "
                         f"time-critical step. {e['issuer']}'s policy: {e['url']}"),
                "urgent": True,
            })

    # always-applicable steps
    steps.append({
        "title": "Report it to the police",
        "body": ("File a report even if it feels pointless — exchanges usually need a "
                 "police reference number before they can release account details, so "
                 "this is often what unlocks everything else. In the US file at "
                 "ic3.gov; in the UK at Action Fraud; elsewhere, your national police "
                 "cybercrime unit."),
        "urgent": True,
    })
    steps.append({
        "title": "Report the addresses publicly",
        "body": ("Submit the thief's addresses to chainabuse.com. It is free, and it "
                 "warns others plus feeds the databases exchanges consult."),
        "urgent": False,
    })
    steps.append({
        "title": "Keep watching the money",
        "body": (f"Run: chainrecon watch add {r['address']} --chain {r['chain']}\n"
                 "then: chainrecon watch run\n"
                 "If the funds later move to an exchange, that is your moment to act — "
                 "the tool will alert you loudly."),
        "urgent": False,
    })
    steps.append({
        "title": "Preserve your evidence",
        "body": ("Keep the saved report, plus screenshots of the original transaction, "
                 "any messages from the scammer, and the wallet you used. Do not delete "
                 "the wallet."),
        "urgent": False,
    })

    warning = ("Nobody can 'hack back' your coins. Anyone who contacts you offering to "
               "recover your funds for an upfront fee is running a second scam aimed at "
               "victims of the first — this is extremely common. Real help comes from "
               "exchanges, police and licensed lawyers, and never arrives via a DM.")

    expectation = ("Being honest: most stolen crypto is not recovered. What decides it is "
                   "speed and whether the money touches a regulated exchange. This tool "
                   "gives you the evidence and the timing — it cannot move funds or "
                   "identify a person by itself.")

    return {"headline": headline, "steps": steps,
            "warning": warning, "expectation": expectation}


def guidance_markdown(r: dict) -> str:
    g = r["guidance"]
    m = untrusted.md                     # step titles name exchanges from the label data
    L = ["\n## What to do next\n\n", m(g["headline"]) + "\n\n"]
    for i, s in enumerate(g["steps"], 1):
        mark = " **(urgent)**" if s.get("urgent") else ""
        body = "  \n   ".join(m(line) for line in s["body"].split("\n"))
        L.append(f"{i}. **{m(s['title'])}**{mark}  \n   {body}\n\n")
    L.append(f"\n> **Warning about 'recovery services'.** {m(g['warning'])}\n")
    L.append(f"\n> **Realistic expectations.** {m(g['expectation'])}\n")
    return "".join(L)


def save_case(r: dict, out_dir: Path, asset: Optional[dict] = None) -> Path:
    """Write the case file (HTML, plus Markdown and JSON) with the victim's next steps;
    returns the HTML one — the file to send."""
    paths = report_mod.generate(r["address"], r["chain"], r.get("depth", 3), 3, out_dir, asset,
                                guidance=r.get("guidance"))
    try:
        with open(paths["md"], "a", encoding="utf-8") as fh:
            fh.write(guidance_markdown(r))
    except OSError:
        pass
    return paths["html"]
