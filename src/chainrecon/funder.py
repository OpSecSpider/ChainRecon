"""First-funder heuristic — the classic on-chain deanonymization primitive.

A wallet can't do anything without gas, and its first gas has to come from
somewhere. Whoever sent a wallet its first incoming ETH "bootstrapped" it.
Following that funding link backward, address by address, very often lands on a
funding hub or — the prize — a centralised-exchange withdrawal, which is a KYC
identification point. Investigators like ZachXBT lean on this constantly to tie
"unrelated" laundering wallets back to a single controller.

The history is read from its start on EVM chains, Tron and TON, so a busy
wallet's first funding is found however long ago it came. Bitcoin and Solana
explorers list newest first, so there it is the earliest of the latest 200
transfers. On EVM chains a first funding sent by a contract (an internal
transaction — a mixer or bridge withdrawal) counts, and is flagged.
"""
from typing import Optional, List, Dict

from chainrecon.fetchers import etherscan
from chainrecon.labels import labels
from chainrecon import config, heuristics


def first_funder(address: str, chain: str = "eth", mined: bool = False) -> Optional[dict]:
    """Return the first address that funded this wallet (its bootstrapping funder).

    Works on every supported chain. {funder, value, timestamp, hash} or None.
    With `mined`, a Bitcoin block reward that came before any funding is the
    answer: {funder: '', coinbase: True, pool, value, timestamp, hash} — the
    coins were newly mined, so no address funded them (spec mining-pools).
    Without it a block reward is skipped, as every other non-payment row is.
    """
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    if chain == "xrp" and not chains.OFFLINE:
        # the payment whose metadata creates the account: one request, no walk
        from chainrecon.fetchers import xrpl
        try:
            act = xrpl.activated_by(me)
        except xrpl.XrplError as e:
            raise chains.ChainError(str(e))
        if act:
            act["internal"] = False
            return act
    rows = chains.transfers(address, chain, limit=200, oldest_first=True)
    from chainrecon import analysis
    dust = analysis.dust_threshold(chain)
    for r in rows:  # ascending => first match is the earliest funding
        # dust is not funding: it is what poisoners and spammers send everyone
        if r.get("to") != me or r.get("value", 0) < max(dust, 1e-18):
            continue
        if mined and r.get("kind") == "coinbase":
            return {"funder": "", "coinbase": True, "pool": r.get("pool") or "",
                    "value": r.get("value", 0.0), "timestamp": str(r.get("timestamp", 0)),
                    "hash": r.get("hash", ""), "internal": False}
        if mined and r.get("kind") == "script":
            # first coins from a P2PK key or other script with no address (spec script-outputs)
            return {"funder": "", "script": r.get("script_type") or "nonstandard",
                    "value": r.get("value", 0.0), "timestamp": str(r.get("timestamp", 0)),
                    "hash": r.get("hash", ""), "internal": False}
        if r.get("kind"):
            continue
        return {
            "funder": r.get("from", ""),
            "value": r.get("value", 0.0),
            "timestamp": str(r.get("timestamp", 0)),
            "hash": r.get("hash", ""),
            "internal": bool(r.get("internal")),       # EVM: sent by a contract, not a wallet
        }
    return None


def _terminal(address: str) -> bool:
    """A labelled entity worth stopping at (exchange = KYC point, or flagged)."""
    return labels.type_of(address) in ("exchange", "mixer", "sanctioned", "bridge")


def funding_chain(address: str, chain: str = "eth", max_hops: int = 6) -> List[Dict]:
    """Walk the funding link backward: who funded X, who funded that funder, …

    Returns a list of hops, each {address, funder, value, timestamp, funder_type,
    funder_label, terminal, kind='heuristic', method='first-funder'}. The link is
    the heuristic; funder_type/funder_label are the funder's own label, if any.
    Stops at a labelled entity, a dead end, or a cycle.
    """
    from chainrecon import chains
    chain_hops: List[Dict] = []
    # lower-casing here broke every Bitcoin, Tron and Solana address
    current = chains.norm_addr(address, chain)
    seen = {current}

    for _ in range(max_hops):
        info = first_funder(current, chain, mined=True)
        if info is None:
            break
        if info.get("coinbase"):
            # newly mined coins: the trail starts here, no funder to follow
            chain_hops.append({"address": current, "funder": "", "coinbase": True,
                               "pool": info["pool"], "value": info["value"],
                               "timestamp": info["timestamp"], "hash": info["hash"],
                               "funder_type": "", "funder_label": "", "terminal": True})
            break
        if info.get("script"):
            # funded from a script with no address: nothing to follow (spec script-outputs)
            chain_hops.append({"address": current, "funder": "", "script": info["script"],
                               "value": info["value"], "timestamp": info["timestamp"], "hash": info["hash"],
                               "funder_type": "", "funder_label": "", "terminal": True})
            break
        funder = info["funder"]
        hop = heuristics.mark({
            "address": current,
            "funder": funder,
            "value": info["value"],
            "timestamp": info["timestamp"],
            "funder_type": labels.type_of(funder),
            "funder_label": labels.label_of(funder),
            "terminal": _terminal(funder),
        }, "first-funder")
        if info.get("activated"):            # XRP Ledger: the payment that created the account
            hop.update(activated=True, hash=info.get("hash", ""))
        chain_hops.append(hop)
        if hop["terminal"] or funder in seen:
            break
        seen.add(funder)
        current = funder

    return chain_hops
