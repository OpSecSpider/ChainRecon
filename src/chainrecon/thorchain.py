"""THORChain swaps as explicit cross-chain links (spec thorchain-swaps).

THORChain keeps vaults on other chains. A user deposits on chain A — on EVM
chains through the THORChain router contract, on Bitcoin-like chains straight
to a vault with the memo in an OP_RETURN output — and THORChain's vault pays
out on chain B. THORChain records both legs; its indexer Midgard serves that
record. So a leg read from Midgard is a link kept by the protocol, not a guess.

This module:

  * recognises THORChain transactions from the chain's own data only
    (`row_kind`): a transfer to or from a router in the shipped list
    (labels/thorchain_routers.json), or a THORChain memo in OP_RETURN
    (`memo_kind`, design.md decision 2) — so Midgard is asked only about
    transactions that already are THORChain's, never about traced addresses;
  * turns Midgard actions into legs (`legs`, decision 3);
  * looks swaps up through `fetchers/midgard.py` with a per-command cap and
    the `thorchain_swaps` table (`swap`, decision 6).

Everything read from Midgard is untrusted text (memos, addresses, assets,
reasons): it is cut, and a "trace on" command is offered only for an address
that is valid on its chain.
"""
import json
from pathlib import Path
from typing import Dict, List, Optional, Set

METHOD = "thorchain-midgard"
SOURCE = "THORChain's own record of the swap, read from Midgard"
KIND_LINK = "link"

DEPOSIT, PAYOUT, OTHER = "deposit", "payout", "other"

# THORNode memo prefixes (docs/concepts/memos.md), compared upper-case.
# Swaps: SWAP / s / = and the limit/trade forms =< and =>.
SWAP_PREFIXES = ("SWAP:", "S:", "=:", "=<:", "=>:")
# Payouts by a vault: OUT:<inbound hash>, REFUND:<inbound hash>.
PAYOUT_PREFIXES = ("OUT:", "REFUND:")
# Other THORChain actions (liquidity, savers, loans, trade/secured accounts):
# marked, never followed.
OTHER_PREFIXES = ("ADD:", "A:", "+:", "WITHDRAW:", "WD:", "-:", "LOAN+:", "$+:", "LOAN-:", "$-:",
                  "TRADE+:", "TRADE-:", "SECURE+:", "SECURE-:", "POOL+", "POOL-", "BOND:", "UNBOND:",
                  "LEAVE:", "DONATE:", "D:", "RESERVE", "NOOP")

TEXT_CAP = 200
_HERE = Path(__file__).resolve().parent / "labels"

# THORChain chain names -> ChainRecon chains it reads
CHAIN_MAP = {"ETH": "eth", "BSC": "bsc", "BASE": "base", "BTC": "btc", "LTC": "ltc",
             "DOGE": "doge", "TRON": "tron", "SOL": "sol"}
EVM_ROUTER_CHAINS = ("eth", "bsc", "base")
UTXO_MEMO_CHAINS = ("btc", "ltc", "doge")

_routers: Dict[str, Set[str]] = {}
_router_doc: Dict = {}


def cut(text, n: int = TEXT_CAP) -> str:
    """Untrusted text as one line of at most `n` characters."""
    s = " ".join(str(text or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


# ---------------------------------------------------------------- routers

def _load_routers() -> None:
    if _routers or _router_doc.get("loaded"):
        return
    _router_doc["loaded"] = True
    try:
        doc = json.loads((_HERE / "thorchain_routers.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    _router_doc.update(doc)
    for r in doc.get("routers") or []:
        a, c = str(r.get("address") or "").lower(), r.get("chain")
        if c in EVM_ROUTER_CHAINS and len(a) == 42 and a.startswith("0x"):
            _routers.setdefault(c, set()).add(a)


def routers(chain: Optional[str] = None) -> Set[str]:
    """Router addresses (lower-case) for an EVM chain, or for all chains."""
    _load_routers()
    if chain is not None:
        return set(_routers.get(chain, ()))
    return set().union(*_routers.values()) if _routers else set()


def router_entries() -> List[Dict]:
    _load_routers()
    return list(_router_doc.get("routers") or [])


def router_source() -> str:
    _load_routers()
    return str(_router_doc.get("source") or "")


def is_router(address: str, chain: str) -> bool:
    return chain in EVM_ROUTER_CHAINS and (address or "").lower() in routers(chain)


# ---------------------------------------------------------------- memos

def memo_kind(text: str) -> Optional[str]:
    """`deposit`, `payout`, `other` for a THORChain memo, else None."""
    t = (text or "").strip().upper()
    if not t:
        return None
    if t.startswith(SWAP_PREFIXES):
        return DEPOSIT
    if t.startswith(PAYOUT_PREFIXES):
        return PAYOUT
    if t.startswith(OTHER_PREFIXES):
        return OTHER
    return None


def op_return_text(vout: dict) -> Optional[str]:
    """The text an OP_RETURN output carries (Esplora's asm, or BlockCypher's data), or None."""
    if (vout or {}).get("scriptpubkey_type") not in ("op_return", "null-data"):
        return None
    if vout.get("data_string"):
        return str(vout["data_string"])
    toks = str(vout.get("scriptpubkey_asm") or "").split()
    data = "".join(t for t in toks[1:] if not t.startswith("OP_"))
    try:
        return bytes.fromhex(data).decode("utf-8", errors="replace")
    except ValueError:
        return None


def tx_memo(tx: dict) -> Optional[str]:
    """The THORChain memo of a Bitcoin-like transaction, or None."""
    for o in tx.get("vout") or []:
        text = op_return_text(o)
        if text and memo_kind(text):
            return text
    return None


def row_kind(row: dict, chain: str, me: str) -> Optional[str]:
    """Is this transfer row of address `me` a THORChain deposit or payout?

    EVM: a row to a router is a deposit, from a router a payout. Bitcoin-like:
    the mark written when the history was fetched (row field `thorchain`, or
    the `thorchain_marks` table for stored rows)."""
    if chain in EVM_ROUTER_CHAINS:
        if row.get("from") == me and is_router(row.get("to"), chain):
            return DEPOSIT
        if row.get("to") == me and is_router(row.get("from"), chain):
            return PAYOUT
        return None
    if chain in UTXO_MEMO_CHAINS:
        kind = row.get("thorchain")
        if kind is None and row.get("hash"):
            from chainrecon import store
            kind = store.thorchain_mark(chain, row["hash"])
        if kind == DEPOSIT and row.get("from") == me:
            return DEPOSIT
        if kind == PAYOUT and row.get("to") == me:
            return PAYOUT
        if kind == OTHER:
            return OTHER
    return None


def midgard_txid(tx_hash: str) -> str:
    """Midgard's spelling of a transaction hash: upper-case hex without 0x."""
    h = (tx_hash or "").strip()
    if h[:2].lower() == "0x":
        h = h[2:]
    return h.upper()


# ---------------------------------------------------------------- swap legs

FINAL = ("success", "refund", "failed")
ON_THORCHAIN = {"~": "trade asset", "-": "secured asset", "/": "synthetic asset"}


def parse_asset(asset: str) -> Dict:
    """'ETH.USDT-0XDAC…' -> {tc_chain: ETH, symbol: USDT, contract: 0xdac…, held: ''};
    'BTC~BTC' (trade), 'BTC-BTC' (secured), 'BTC/BTC' (synth) are held on THORChain."""
    a = cut(asset, 120)
    seps = [(a.find(c), c) for c in (".", "~", "-", "/") if a.find(c) > 0]
    if not seps:
        return {"asset": a, "tc_chain": a.upper(), "symbol": a.upper(), "contract": "", "held": ""}
    i, sep = min(seps)
    chain, rest = a[:i].upper(), a[i + 1:]
    sym, _, contract = rest.partition("-")
    held = ON_THORCHAIN.get(sep, "")
    if chain == "THOR":
        held = held or "native"
    return {"asset": a, "tc_chain": chain, "symbol": sym.upper(), "contract": contract.lower(), "held": held}


def _amount(coin: dict) -> Optional[float]:
    try:
        return int(coin.get("amount")) / 1e8
    except (TypeError, ValueError):
        return None


def _leg(entry: dict) -> List[Dict]:
    out = []
    for coin in entry.get("coins") or [{}]:
        info = parse_asset(str(coin.get("asset") or ""))
        tx = str(entry.get("txID") or "").strip()
        out.append({
            "address": cut(entry.get("address"), 120), "txid": cut(tx, 100),
            "amount": _amount(coin), "asset": info["asset"], "symbol": info["symbol"],
            "contract": info["contract"], "tc_chain": info["tc_chain"],
            "chain": None if info["held"] else CHAIN_MAP.get(info["tc_chain"]),
            "held": info["held"],
        })
    return out


def legs(action: dict) -> Dict:
    """One Midgard action as {type, status, date, in, out, affiliate, memo, reason, streaming}."""
    meta = action.get("metadata") or {}
    sw = meta.get("swap") or meta.get("refund") or {}
    affiliate = str(sw.get("affiliateAddress") or "").strip().lower()
    ins = [x for e in action.get("in") or [] for x in _leg(e)]
    outs, fees = [], []
    for e in action.get("out") or []:
        for x in _leg(e):
            if affiliate and x["address"].lower() == affiliate:
                fees.append(x)
            elif x["txid"] or x["held"]:
                outs.append(x)              # an empty txID off THORChain is bookkeeping
    # a trade-asset payout repeats itself (one entry with the inbound hash, one without)
    seen, uniq = set(), []
    for x in outs:
        k = (x["address"], x["asset"], x["amount"])
        if k not in seen:
            seen.add(k)
            uniq.append(x)
    typ = str(action.get("type") or "")
    status = "refund" if typ == "refund" else cut(action.get("status") or "unknown", 30).lower()
    try:
        date = int(int(action.get("date")) / 1e9)
    except (TypeError, ValueError):
        date = 0
    return {"type": cut(typ, 30), "status": status, "date": date, "in": ins, "out": uniq,
            "affiliate": fees, "memo": cut(sw.get("memo")), "reason": cut(sw.get("reason")),
            "streaming": bool(sw.get("isStreamingSwap"))}


def overall_status(actions: List[dict]) -> str:
    """'pending' while any action is; else the first final status."""
    sts = [legs(a)["status"] for a in actions]
    if not sts:
        return "none"
    if any(s not in FINAL for s in sts):
        return "pending"
    return "refund" if "refund" in sts else sts[0]


def follow_command(leg: Dict) -> Optional[str]:
    """`chainrecon trace ADDR --chain C` for a payout ChainRecon can read, else None."""
    chain = leg.get("chain")
    if not chain or leg.get("held"):
        return None
    from chainrecon import addresses
    try:
        ok = addresses.validate(leg["address"], chain)[0]
    except Exception:
        ok = False
    return f"chainrecon trace {leg['address']} --chain {chain}" if ok else None


def _money(leg: Dict) -> str:
    amt = leg.get("amount")
    n = f"{amt:.8f}".rstrip("0").rstrip(".") if isinstance(amt, float) else "?"
    return f"{n} {leg['symbol']}"


def _where(leg: Dict) -> str:
    if leg.get("held"):
        return f"stays on THORChain at {leg['address']} ({leg['held']})"
    chain = leg.get("chain") or leg["tc_chain"]
    note = "" if leg.get("chain") else " (not read by ChainRecon)"
    return f"to {leg['address']} on {chain}{note}"


def _short(tx: str) -> str:
    return tx[:12] + "…" if len(tx) > 14 else tx


def swap_text(sw: Dict, direction: str = "out") -> str:
    """One line for one swap, in ChainRecon's own words around Midgard's values."""
    src = " + ".join(_money(x) for x in sw["in"]) or "?"
    if sw["status"] == "refund":
        to = sw["out"][0]["address"] if sw["out"] else (sw["in"][0]["address"] if sw["in"] else "?")
        why = f' (reason: "{sw["reason"]}")' if sw["reason"] else ""
        return f"THORChain swap refunded: {src} back to {to}{why}"
    if direction == "in":
        frm = sw["in"][0] if sw["in"] else None
        where = f"from {frm['address']} on {frm.get('chain') or frm['tc_chain']}" if frm else "from ?"
        tx = f", tx {_short(frm['txid'])}" if frm and frm["txid"] else ""
        got = " + ".join(_money(x) for x in sw["out"]) or "?"
        return f"came from a THORChain swap: {src} {where}{tx} → {got} ({sw['status']})"
    if not sw["out"]:
        return f"THORChain swap: {src} → no payout yet ({sw['status']})"
    parts = []
    for x in sw["out"]:
        tx = f", tx {_short(x['txid'])}" if x["txid"] and not x["held"] else ""
        parts.append(f"{_money(x)} {_where(x)}{tx}")
    stream = ", streaming" if sw["streaming"] else ""
    return f"THORChain swap: {src} → {'; '.join(parts)} ({sw['status']}{stream})"


# ---------------------------------------------------------------- lookups

DEFAULT_CAP, MAX_CAP = 25, 200
# MAYAChain, a fork, writes the same memos (seen live: an OUT: payout Midgard did not know
# was MAYAChain's); it is not covered, so a missing record says so
NO_RECORD = ("THORChain's Midgard has no record of this transaction; MAYAChain uses the same memos "
             "and is not covered")
PENDING_TTL = 600
_state: Dict = {"asked": 0, "cap": DEFAULT_CAP, "blocked": None, "unasked": 0}


def reset(cap: Optional[int] = None) -> None:
    """Start a new command: lookups counted from zero, a past failure forgotten."""
    _state.update(asked=0, blocked=None, unasked=0,
                  cap=max(0, min(MAX_CAP, cap if cap is not None else DEFAULT_CAP)))


def set_cap(cap: int) -> None:
    _state["cap"] = max(0, min(MAX_CAP, int(cap)))


def unasked() -> int:
    return _state["unasked"]


def _modes():
    from chainrecon import chains
    from chainrecon.fetchers import http
    return chains.OFFLINE, (chains.FORCE_FRESH or http.FRESH)


def lookup(tx_hash: str) -> Dict:
    """THORChain's record for one transaction hash.

    {status: found|none|not_looked_up, reason, txid, swaps: [legs…], overall, host}.
    `not_looked_up` says why (offline, cap, Midgard failure); never an empty swap."""
    from chainrecon import store
    from chainrecon.fetchers import midgard
    txid = midgard_txid(tx_hash)
    base = {"txid": txid, "host": midgard.host(), "swaps": [], "overall": None}
    offline, fresh = _modes()
    stored = store.swap_get(txid) if txid else None
    if stored and not fresh and (offline or stored["status"] in FINAL
                                 or (time_now() - (stored["fetched_at"] or 0)) < PENDING_TTL):
        acts = stored["actions"]
        return {**base, "status": "found", "reason": "stored", "swaps": [legs(a) for a in acts],
                "overall": stored["status"]}
    if offline:
        return {**base, "status": "not_looked_up", "reason": "offline"}
    if _state["blocked"]:
        return {**base, "status": "not_looked_up", "reason": _state["blocked"]}
    if _state["asked"] >= _state["cap"]:
        _state["unasked"] += 1
        return {**base, "status": "not_looked_up",
                "reason": f"cap {_state['cap']} reached; --max-swaps"}
    _state["asked"] += 1
    try:
        acts = midgard.actions_by_txid(txid)
    except midgard.MidgardError as e:
        _state["blocked"] = str(e)
        return {**base, "status": "not_looked_up", "reason": str(e)}
    if not acts:
        return {**base, "status": "none", "reason": NO_RECORD}
    overall = overall_status(acts)
    remember(acts)
    return {**base, "status": "found", "reason": "midgard", "swaps": [legs(a) for a in acts],
            "overall": overall}


def remember(acts: List[dict]) -> None:
    """Store actions under every inbound and outbound hash they carry."""
    from chainrecon import store
    by: Dict[str, List[dict]] = {}
    for a in acts:
        for e in (a.get("in") or []) + (a.get("out") or []):
            t = midgard_txid(str(e.get("txID") or ""))
            if t:
                by.setdefault(t, [])
                if a not in by[t]:
                    by[t].append(a)
    for t, group in by.items():
        try:
            store.swap_put([t], overall_status(group), group)
        except Exception:
            pass        # a store problem never breaks an investigation


def time_now() -> int:
    import time
    return int(time.time())


def not_looked_up_text(res: Dict) -> str:
    return f"THORChain swap not looked up ({res['reason']})"


def finding(address: str, chain: str, tx_hash: str, kind: str, res: Dict) -> Dict:
    """A finding of kind `link` (decision 4): no label, no risk."""
    lines = [swap_text(s, "in" if kind == PAYOUT else "out") for s in res["swaps"]]
    if res["status"] != "found":
        lines = [not_looked_up_text(res) if res["status"] == "not_looked_up" else res["reason"]]
    follows = [c for s in res["swaps"] for x in s["out"] for c in [follow_command(x)] if c]
    return {"kind": KIND_LINK, "method": METHOD, "type": "thorchain-swap", "address": address,
            "chain": chain, "tx": tx_hash, "direction": kind, "label": "; ".join(lines),
            "status": res.get("overall") or res["status"], "swaps": res["swaps"],
            "follow": list(dict.fromkeys(follows)), "source": f"{SOURCE} ({res['host']})",
            "looked_up": res["status"], "reason": res["reason"]}


def history_txs(address: str, chain: str) -> List[tuple]:
    """(tx hash, deposit|payout) of the address's own THORChain transactions, newest first."""
    if chain not in EVM_ROUTER_CHAINS + UTXO_MEMO_CHAINS:
        return []
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    out: Dict[str, str] = {}
    for r in chains.transfers(address, chain):
        if (r.get("value") or 0) <= 0 or r.get("kind") or not r.get("hash"):
            continue
        k = row_kind(r, chain, me)
        if k in (DEPOSIT, PAYOUT) and r["hash"] not in out:
            out[r["hash"]] = k
    return list(out.items())


def looks_like_hash(text: str) -> bool:
    """A transaction hash (64 hex, optional 0x) rather than an address."""
    t = (text or "").strip()
    if t[:2].lower() == "0x":
        t = t[2:]
    return len(t) == 64 and all(c in "0123456789abcdefABCDEF" for c in t)
