"""Assessment — turning observations into a stated conclusion.

Collecting public data and drawing a graph is collection. Intelligence is the
step after: saying what the data supports, how strongly, and on what evidence.

So every signal here carries four things — what was *observed*, what it
*implies*, how *confident* we are, and the numbers a reader can check. The
overall confidence is deliberately reduced when the underlying figures could
not be reconciled with the chain, or when the labels involved carry no source.
An assessment that cannot be checked should not sound certain.
"""
import math
from collections import Counter
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional

from chainrecon import analysis, chains, freeze, heuristics, poisoning
from chainrecon.labels import labels


@dataclass
class Signal:
    name: str
    observed: str
    implication: str
    confidence: str          # high / medium / low
    weight: int              # contribution to the risk figure
    evidence: dict = field(default_factory=dict)


CONF_ORDER = {"high": 3, "medium": 2, "low": 1}


# ---------------------------------------------------------------- detectors

def constant_fee_signature(values: List[float], min_hits: int = 5) -> Optional[dict]:
    """Do the amounts look like round sums minus one fixed fee?

    A person sends round-ish numbers. An automated sweeper takes whatever is in
    a wallet and subtracts a hardcoded fee, so the *gap to the next round
    number* repeats exactly across unrelated victims. That repetition is the
    fingerprint — it found the 3,300-sat fee in the Coldcard case by hand.
    """
    deltas = Counter()
    for v in values:
        if v <= 0:
            continue
        for step in (1.0, 0.5, 0.1, 0.05, 0.01):
            up = math.ceil(round(v / step, 9)) * step
            d = round(up - v, 8)
            if 0 < d < step * 0.5:
                deltas[d] += 1
                break
    if not deltas:
        return None
    delta, hits = deltas.most_common(1)[0]
    total = len([v for v in values if v > 0])
    if hits < min_hits or total == 0 or hits / total < 0.10:
        return None
    return {"fee": delta, "hits": hits, "of": total, "share": hits / total}


def repeated_amounts(payments: List[tuple], min_repeat: int = 3) -> List[tuple]:
    """Identical amounts arriving from unrelated addresses — batch automation.

    `payments` are (amount, sender); an amount counts once per distinct sender,
    so one wallet paying the same sum again is not a batch."""
    senders: Dict[float, set] = {}
    for v, frm in payments:
        if v > 0:
            senders.setdefault(round(v, 8), set()).add(frm)
    c = Counter({amt: len(s) for amt, s in senders.items()})
    return [(amt, n) for amt, n in c.most_common(5) if n >= min_repeat]


def burst(timestamps: List[int], fraction: float = 0.8) -> Optional[tuple]:
    """(span_seconds, count, start_ts, end_ts) of the tightest burst; None under 5 events."""
    if sum(1 for t in timestamps if t) < 5:
        return None
    return analysis.tightest_window(timestamps, fraction)


# ---------------------------------------------------------------- exposure

# what the address's own risk categories weigh in the assessment (add-risk-engine)
OWN_CATEGORY_WEIGHT = {"sanctions": 60, "dprk": 60, "terrorism": 60, "mixer": 45, "ransomware": 55,
                       "hack": 55, "darknet": 55, "scam": 55, "high-risk-exchange": 30}
# checked on every counterparty, both directions, any amount (spec risk-scoring)
NEVER_CUT = {"sanctions": "sanctioned", "dprk": "DPRK-attributed", "terrorism": "terrorism-listed"}
NEVER_CUT_IMPLIES = {"sanctions": "funds moved with entities on an official sanctions list",
                     "dprk": "funds moved with wallets attributed to North Korean state actors",
                     "terrorism": "funds moved with wallets listed for terrorism financing"}


def counterparties(me: str, rows: List[dict]) -> Dict[str, Dict[str, list]]:
    """{'out': {address: [value, txs]}, 'in': {…}} over every row read — the rules of
    `chains.flows` (no CoinJoin or other marked rows, value above zero), no dust floor."""
    agg: Dict[str, Dict[str, list]] = {"out": {}, "in": {}}
    for r in rows:
        if r.get("kind") or (r.get("value") or 0) <= 0:
            continue
        if r.get("from") == me and r.get("to") and r.get("to") != me:
            rec = agg["out"].setdefault(r["to"], [0.0, 0])
        elif r.get("to") == me and r.get("from") and r.get("from") != me:
            rec = agg["in"].setdefault(r["from"], [0.0, 0])
        else:
            continue
        rec[0] += r["value"]
        rec[1] += 1
    return agg


def _ranked(side: Dict[str, list]) -> List[tuple]:
    return sorted(side.items(), key=lambda kv: (-kv[1][0], kv[0]))


def exposure_signals(me: str, rows: List[dict], branching: int) -> List[Signal]:
    """Exposure signals (add-risk-engine decision 6): sanctions, DPRK and terrorism
    from every counterparty in either direction; other categories, exchanges and
    bridges from the top `branching` counterparties by value per direction."""
    agg = counterparties(me, rows)
    out: List[Signal] = []
    hits: Dict[tuple, list] = {}
    cats: Dict[str, List[dict]] = {}
    for direction in ("out", "in"):
        for other, (val, cnt) in _ranked(agg[direction]):
            if other not in cats:
                cats[other] = labels.risk_categories(other)
            for c in cats[other]:
                if c["category"] in NEVER_CUT:
                    hits.setdefault((c["category"], direction), []).append(
                        {"address": other, "value": round(val, 8), "txs": cnt, "basis": c["basis"],
                         "label": labels.label_of(other), "hidden": c["hidden"]})
    for cat, what in NEVER_CUT.items():
        for direction in ("out", "in"):
            found = hits.get((cat, direction))
            if not found:
                continue
            total = sum(h["value"] for h in found)
            verb = "sent to" if direction == "out" else "received from"
            first = found[0]
            out.append(Signal(
                name=f"{verb} {what}",
                observed=(f"{total:.8f} {verb} {len(found)} {what} wallet(s), e.g. {first['address']} "
                          f"({first['basis']})"),
                implication=NEVER_CUT_IMPLIES[cat],
                confidence="high", weight=50,
                evidence={"counterparties": found[:10], "count": len(found), "amount": total}))
    top = {d: _ranked(agg[d])[:max(branching, 0)] for d in ("out", "in")}

    def total_with(direction, wanted=None, typ=None):
        s, first = 0.0, None
        for other, (val, _cnt) in top[direction]:
            ok = (typ and labels.type_of(other) == typ) or (
                wanted and any(c["category"] in wanted for c in cats.get(other) or labels.risk_categories(other)))
            if ok:
                s += val
                first = first or other
        return s, first

    amt, who = total_with("out", typ="mixer")
    if who:
        out.append(Signal(name="mixer exposure", observed=f"{amt:.8f} sent into {labels.label_of(who) or who}",
                          implication="the on-chain trail is deliberately broken from that point",
                          confidence="high", weight=40,
                          evidence={"amount": amt, "service": labels.label_of(who) or who}))
    amt, who = total_with("in", wanted={"hack", "ransomware"})
    if who:
        out.append(Signal(name="received hack or ransomware proceeds",
                          observed=f"{amt:.8f} received from {labels.label_of(who) or who}",
                          implication="the address takes in stolen funds or ransom payments",
                          confidence="high", weight=40, evidence={"amount": amt, "from": who}))
    amt, who = total_with("out", wanted={"scam", "hack", "darknet"})
    if who:
        out.append(Signal(name="sent to scam, hack or darknet",
                          observed=f"{amt:.8f} sent to {labels.label_of(who) or who}",
                          implication="funds reached a wallet a source names for fraud, a hack or a darknet market",
                          confidence="medium", weight=25, evidence={"amount": amt, "to": who}))
    amt, who = total_with("out", wanted={"high-risk-exchange"})
    if who:
        out.append(Signal(name="sent to high-risk exchange",
                          observed=f"{amt:.8f} sent to {labels.label_of(who) or who}",
                          implication="an exchange named in a sanctions or money-laundering action",
                          confidence="high", weight=30, evidence={"amount": amt, "exchange": who}))
    amt, who = total_with("out", typ="exchange")
    if who:
        out.append(Signal(name="exchange contact", observed=f"{amt:.8f} sent to {labels.label_of(who) or who}",
                          implication="reaches a custodial service that holds the recipient's identity — "
                                      "the point where a legal request can work",
                          confidence="high", weight=5,
                          evidence={"amount": amt, "exchange": labels.label_of(who) or who}))
    amt, who = total_with("out", typ="bridge")
    if who:
        out.append(Signal(name="cross-chain movement", observed=f"{amt:.8f} sent into {labels.label_of(who) or who}",
                          implication="funds left this chain; the trail continues elsewhere",
                          confidence="medium", weight=15,
                          evidence={"amount": amt, "bridge": labels.label_of(who) or who}))
    return out


# ---------------------------------------------------------------- assessment

def assess(address: str, chain: str = "eth", asset: Optional[dict] = None,
           depth: int = 2, branching: int = 5) -> Dict:
    """Produce a reasoned assessment of an address, with evidence."""
    from chainrecon import verify as verify_mod

    me = chains.norm_addr(address, chain)
    signals: List[Signal] = []
    caveats: List[str] = []

    # --- what the address itself is -----------------------------------
    hit = labels.lookup(address)
    own_cats = labels.risk_categories(address, hit) if hit else labels.risk_categories(address)
    sourced = bool(hit and hit.get("source"))
    if hit:
        kind = hit.get("type", "unknown")
        conf = "high" if sourced else "medium"
        # the type's weight, raised by the address's own risk categories (add-risk-engine)
        weight = max([{"sanctioned": 60, "mixer": 45, "scam": 55,
                       "bridge": 10, "exchange": 5}.get(kind, 0)]
                     + [OWN_CATEGORY_WEIGHT.get(c["category"], 0) for c in own_cats])
        signals.append(Signal(
            name="known entity",
            observed=f"address is labelled '{hit['name']}'",
            implication={"sanctioned": "on an international sanctions list",
                         "mixer": "a privacy service that breaks the on-chain trail",
                         "scam": "tied to a recorded theft or fraud",
                         "exchange": "a custodial service that holds customer identity",
                         "bridge": "a cross-chain bridge"}.get(kind, "a known service"),
            confidence=conf, weight=weight,
            evidence={"label": hit["name"], "source": hit.get("source", ""),
                      "source_kind": hit.get("source_kind", "")}))
        if not sourced:
            caveats.append("the label on this address carries no recorded source, "
                           "so it is inherited rather than evidenced")
    elif own_cats:
        # no label shown (every row hidden), but an official list still has it: fail closed
        signals.append(Signal(
            name="known entity",
            observed="an official list has this address (its label is hidden on this machine)",
            implication="listed: " + ", ".join(f"{c['category']} ({c['basis']})" for c in own_cats),
            confidence="high", weight=max(OWN_CATEGORY_WEIGHT.get(c["category"], 0) for c in own_cats),
            evidence={"risk_categories": own_cats}))

    # --- flows --------------------------------------------------------
    try:
        rows = chains.transfers(address, chain, 1000, asset=asset)
    except chains.ChainError as e:
        return {"address": address, "chain": chain, "error": str(e),
                "signals": [], "risk": 0, "confidence": "none"}

    # a CoinJoin round is mixing and a block reward is newly mined, not payments in or
    # out (specs coinjoin-detection, mining-pools)
    inbound = [r for r in rows if r.get("to") == me and heuristics.is_payment(r)]
    outbound = [r for r in rows if r.get("from") == me and heuristics.is_payment(r)]
    received = sum(r.get("value", 0) for r in inbound)
    sent = sum(r.get("value", 0) for r in outbound)

    # --- automation ----------------------------------------------------
    fee_sig = constant_fee_signature([r.get("value", 0) for r in inbound])
    if fee_sig:
        signals.append(Signal(
            name="automated collection",
            observed=(f"{fee_sig['hits']} of {fee_sig['of']} incoming amounts are a round "
                      f"figure minus exactly {fee_sig['fee']:.8f}"),
            implication="funds were swept by a tool with a hardcoded fee, not moved by owners",
            confidence="high" if fee_sig["share"] > 0.3 else "medium",
            weight=35, evidence=fee_sig))

    b = burst([int(r.get("timestamp") or 0) for r in inbound])
    if b and b[0] > 0:
        span_min = b[0] / 60
        rate = b[1] / max(span_min, 0.01)
        if span_min <= 90 and b[1] >= 20:
            signals.append(Signal(
                name="burst of activity",
                observed=f"{b[1]} transfers arrived within {span_min:.0f} minutes (~{rate:.0f}/min)",
                implication="a rate consistent with automation rather than human activity",
                confidence="high", weight=25,
                evidence={"count": b[1], "span_minutes": round(span_min, 1),
                          "from_ts": b[2], "to_ts": b[3]}))

    # small sums are what spammers and lure campaigns send every known address, in
    # fixed amounts by design; batch processing shows in money worth moving
    floor = 100 * analysis.dust_threshold(chain, asset)
    rep = repeated_amounts([(r.get("value", 0), r.get("from")) for r in inbound
                            if r.get("value", 0) >= floor and not r.get("kind")])
    if rep:
        top = rep[0]
        signals.append(Signal(
            name="repeated amounts",
            observed=f"the exact amount {top[0]} arrived {top[1]} times from different addresses",
            implication="batch processing rather than independent human transfers",
            confidence="medium", weight=10,
            evidence={"repeats": rep[:3]}))

    # --- where the money goes and where it came from -------------------
    signals += exposure_signals(me, rows, branching)

    # --- address poisoning ----------------------------------------------
    try:
        lured = poisoning.baited_payments(address, chain)
        pairs = poisoning.lookalikes(address, chain)
        spam = poisoning.campaign(address, chain)
    except chains.ChainError:
        lured, pairs, spam = [], [], None
    if lured:
        top = lured[0]
        confirmed = [x for x in lured if x["imitates"]]
        signals.append(Signal(
            name="address poisoning",
            observed=(f"{len(lured)} payer(s) sent real money right after this address lured "
                      f"them ({top['lure']}); largest {top['paid']:.2f} {top['symbol']}"
                      + (f", imitating {confirmed[0]['imitates']}" if confirmed else "")),
            implication="payments made to a look-alike of an address the payer really meant — "
                        "the victim copied this address from their own history",
            confidence="high" if confirmed else "medium", weight=55,
            evidence={"payments": lured[:5]}))
    if spam:
        signals.append(Signal(
            name="poisoning campaign",
            observed=(f"sent {spam['bait_transfers']} zero, dust or counterfeit transfers to "
                      f"{spam['targets']} different wallets"),
            implication="plants itself in strangers' histories — the address-poisoning pattern",
            confidence="high", weight=40, evidence=spam))
    sent_to_fake = [p for p in pairs if p["sent_to_lookalike"] > 0]
    if sent_to_fake:
        p = sent_to_fake[0]
        signals.append(Signal(
            name="paid a look-alike",
            observed=(f"sent {p['sent_to_lookalike']:.2f} to {p['lookalike']}, which imitates "
                      f"{p['genuine']} (same first {p['matching']['prefix']} and last "
                      f"{p['matching']['suffix']} characters)"),
            implication="this wallet was likely the victim of address poisoning",
            confidence=p["confidence"], weight=0, evidence={"pairs": sent_to_fake[:5]}))

    # --- stablecoin issuer freeze ---------------------------------------
    frozen = [e for e in freeze.check(address, chain) if e.get("frozen")]
    if frozen:
        e = frozen[0]
        signals.append(Signal(
            name="frozen by issuer",
            observed=freeze.describe_frozen(e),
            implication="the issuer blocked it — at the request of law enforcement, under "
                        "sanctions, or to protect a victim or an exchange; a fact, not a risk",
            # a freeze is a fact, not a risk: issuers also freeze victims' and
            # exchanges' addresses (add-stablecoin-freeze-facts, decision 6)
            confidence="high", weight=0, evidence={"freezes": frozen}))

    # --- holding behaviour ---------------------------------------------
    if received > 0 and sent == 0 and len(inbound) >= 3:
        signals.append(Signal(
            name="funds held",
            observed=f"received {received:.8f} across {len(inbound)} transfers, spent nothing",
            implication="proceeds are being held rather than cashed out — "
                        "the window to act is still open",
            confidence="high", weight=0,
            evidence={"received": received, "transfers": len(inbound)}))

    # --- can we trust our own numbers? ---------------------------------
    v = verify_mod.reconcile(address, chain, asset)
    if v["status"] == "mismatch":
        caveats.append("the tool's own totals do not reconcile with the chain — "
                       "treat every figure here as unreliable until explained")
    elif v["status"] == "partial":
        caveats.append("only part of this address's history was read, so amounts are "
                       "a lower bound and absent signals may simply be unseen")
    elif v["status"] == "consistent":
        caveats.append("this chain publishes no independent gross totals, so attribution "
                       "could only be partly cross-checked")

    # --- overall --------------------------------------------------------
    risk = min(100, sum(s.weight for s in signals))
    if v["status"] == "mismatch":
        confidence = "low"
    elif not signals:
        confidence = "low"
    else:
        best = max(CONF_ORDER[s.confidence] for s in signals)
        confidence = {3: "high", 2: "medium", 1: "low"}[best]
        if v["status"] in ("partial", "consistent") and confidence == "high":
            confidence = "medium"

    return {
        "address": address, "chain": chain,
        "risk": risk, "confidence": confidence,
        "assessment": _statement(signals, risk, confidence, hit),
        "signals": [asdict(s) for s in signals],
        "risk_categories": own_cats,
        "caveats": caveats,
        "verification": {"status": v["status"], "headline": verify_mod.headline(v)},
        "totals": {"received": received, "sent": sent,
                   "inbound": len(inbound), "outbound": len(outbound)},
    }


def _statement(signals: List[Signal], risk: int, confidence: str, hit) -> str:
    """One paragraph a person can read, act on, and argue with."""
    if not signals:
        return ("Nothing in the data collected distinguishes this address. That is not a "
                "clearance — an unlabelled address with unremarkable flows is simply "
                "unknown.")
    names = {s.name for s in signals}
    parts = []
    if hit:
        parts.append(f"This address is a known entity: {hit['name']}.")
    if "automated collection" in names or "burst of activity" in names:
        parts.append("The pattern of incoming funds indicates an automated sweep rather "
                     "than owners moving their own money.")
    if names & {"sent to sanctioned", "received from sanctioned"}:
        parts.append("Funds moved to or came from wallets on an official sanctions list, "
                     "which puts this in law-enforcement territory.")
    if names & {"sent to DPRK-attributed", "received from DPRK-attributed"}:
        parts.append("Funds moved to or came from wallets attributed to North Korean state actors.")
    if names & {"sent to terrorism-listed", "received from terrorism-listed"}:
        parts.append("Funds moved to or came from wallets listed for terrorism financing.")
    if "received hack or ransomware proceeds" in names:
        parts.append("It received funds from wallets named for a hack or for ransomware.")
    if "sent to scam, hack or darknet" in names:
        parts.append("It sent funds to wallets named for fraud, a hack or a darknet market.")
    if "sent to high-risk exchange" in names:
        parts.append("Some value reached an exchange named in a sanctions or money-laundering action.")
    if "mixer exposure" in names:
        parts.append("Part of the value entered a mixer, where on-chain tracing ends.")
    if "exchange contact" in names:
        parts.append("Some value reached a custodial exchange — the one point in this "
                     "chain where identity can realistically be obtained.")
    if "cross-chain movement" in names:
        parts.append("Some value left this chain through a bridge and would need to be "
                     "picked up on the destination network.")
    if "address poisoning" in names:
        parts.append("Money reached this address through address poisoning: it was made to "
                     "look like an address the payer really meant, and planted in their "
                     "history first.")
    if "poisoning campaign" in names:
        parts.append("It sends worthless transfers to many strangers, the way poisoners "
                     "plant look-alike addresses.")
    if "paid a look-alike" in names:
        parts.append("This wallet sent money to a look-alike of an address it had used "
                     "before — the signature of an address-poisoning theft.")
    if "frozen by issuer" in names:
        parts.append("Stablecoins here are frozen by their issuer. Issuers freeze on "
                     "law-enforcement requests and sanctions listings, but also to protect "
                     "victims and exchanges, so the freeze adds no risk by itself.")
    if "funds held" in names:
        parts.append("The proceeds have not been spent, so intervention is still possible.")
    parts.append(f"Overall risk {risk}/100, confidence {confidence}.")
    return " ".join(parts)
