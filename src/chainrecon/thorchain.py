"""THORChain and MAYAChain swaps as explicit cross-chain links (specs thorchain-swaps,
mayachain-swaps).

MAYAChain is a THORChain fork with its own vaults, routers and Midgard but the same
memos and the same Midgard API, so one module serves both (`PROTOCOLS`). A router
names its protocol; a Bitcoin-like memo does not, so such a hash is asked of
THORChain first and of MAYAChain only when THORChain has no record of it
(add-mayachain-swaps decision 2).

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

THORCHAIN, MAYACHAIN = "thorchain", "mayachain"
# Per protocol: display name, finding method, native chain name in asset strings,
# the chains (protocol name -> ChainRecon chain) whose legs ChainRecon reads, and
# amount divisors that differ from Midgard's usual 1e8 (checked live 2026-11-28 from
# inPriceUSD/outPriceUSD: CACAO 1e10, MAYA 1e4).
PROTOCOLS = {
    THORCHAIN: {"name": "THORChain", "method": METHOD, "native": "THOR",
                "chains": {"ETH": "eth", "BSC": "bsc", "BASE": "base", "BTC": "btc", "LTC": "ltc",
                           "DOGE": "doge", "TRON": "tron", "SOL": "sol", "XRP": "xrp", "BCH": "bch"},
                "units": {}},
    MAYACHAIN: {"name": "MAYAChain", "method": "mayachain-midgard", "native": "MAYA",
                "chains": {"ETH": "eth", "ARB": "arbitrum", "BTC": "btc"},
                "units": {"MAYA.CACAO": 1e10, "MAYA.MAYA": 1e4}},
}
# A Bitcoin-like memo does not say which protocol wrote it: asked in this order.
MEMO_ORDER = (THORCHAIN, MAYACHAIN)


# Chainflip (chainflip.py) shares the line and finding shapes but not Midgard
OTHER_NAMES = {"chainflip": "Chainflip", "axelar": "Axelar", "ibc": "IBC"}


def pname(protocol: Optional[str]) -> str:
    if protocol in OTHER_NAMES:
        return OTHER_NAMES[protocol]
    return PROTOCOLS.get(protocol or THORCHAIN, PROTOCOLS[THORCHAIN])["name"]


def source_text(protocol: Optional[str]) -> str:
    if protocol == "chainflip":
        return "Chainflip's own record of the swap, read from its status API"
    return f"{pname(protocol)}'s own record of the swap, read from Midgard"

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
CHAIN_MAP = PROTOCOLS[THORCHAIN]["chains"]
EVM_ROUTER_CHAINS = ("eth", "bsc", "base", "arbitrum")
UTXO_MEMO_CHAINS = ("btc", "ltc", "doge", "bch")
# chains whose THORChain transactions are told by a memo read with the history: the
# Bitcoin-like ones (OP_RETURN), the XRP Ledger (the payment's Memos field), Tron
# (`raw_data.data`) and Solana (an spl-memo instruction) (add-thorchain-tron-solana)
MEMO_CHAINS = UTXO_MEMO_CHAINS + ("xrp", "tron", "sol")
# chains with a shipped vault list (labels/thorchain_vaults.json): Tron USDT payouts reach
# the receiver without a memo, so a TRC-20 row from a vault is asked for its memo
VAULT_CHAINS = ("tron", "sol")

_routers: Dict[str, Dict[str, str]] = {}      # chain -> {router address: protocol}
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
        proto = r.get("protocol") or THORCHAIN
        if c in EVM_ROUTER_CHAINS and len(a) == 42 and a.startswith("0x") and proto in PROTOCOLS:
            _routers.setdefault(c, {})[a] = proto


def routers(chain: Optional[str] = None, protocol: Optional[str] = None) -> Set[str]:
    """Router addresses (lower-case) for an EVM chain, or for all chains; of one protocol
    when given."""
    _load_routers()
    maps = [_routers.get(chain, {})] if chain is not None else list(_routers.values())
    return {a for m in maps for a, p in m.items() if protocol is None or p == protocol}


def router_protocol(address: str, chain: str) -> Optional[str]:
    """`thorchain` or `mayachain` for a router in the shipped list, else None."""
    _load_routers()
    return _routers.get(chain, {}).get((address or "").lower())


def router_entries() -> List[Dict]:
    _load_routers()
    return list(_router_doc.get("routers") or [])


# ---------------------------------------------------------------- vaults

_vaults: Dict[str, Set[str]] = {}             # chain -> {vault address, lower-case}
_vault_doc: Dict = {}


def _load_vaults() -> None:
    if _vault_doc.get("loaded"):
        return
    _vault_doc["loaded"] = True
    try:
        doc = json.loads((_HERE / "thorchain_vaults.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    from chainrecon import addresses
    _vault_doc.update(doc)
    for v in doc.get("vaults") or []:
        a, c = str(v.get("address") or ""), v.get("chain")
        if c in VAULT_CHAINS and addresses.validate(a, c)[0]:
            _vaults.setdefault(c, set()).add(a.lower())


def is_vault(address: str, chain: str) -> bool:
    """A THORChain vault on Tron or Solana in the shipped list."""
    _load_vaults()
    return (address or "").lower() in _vaults.get(chain, set())


def vault_entries() -> List[Dict]:
    _load_vaults()
    return [v for v in _vault_doc.get("vaults") or []
            if (str(v.get("address") or "")).lower() in _vaults.get(v.get("chain"), set())]


def vault_source() -> str:
    _load_vaults()
    return str(_vault_doc.get("source") or "")


def vault_fetched() -> str:
    _load_vaults()
    return str(_vault_doc.get("fetched") or "")


def router_source(protocol: str = THORCHAIN) -> str:
    _load_routers()
    srcs = _router_doc.get("sources") or {}
    if protocol in srcs:
        return str(srcs[protocol] or "")
    return str(_router_doc.get("source") or "") if protocol == THORCHAIN else ""


def is_router(address: str, chain: str) -> bool:
    """A THORChain or MAYAChain router on this chain."""
    return chain in EVM_ROUTER_CHAINS and router_protocol(address, chain) is not None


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
    if chain in MEMO_CHAINS:
        kind = row.get("thorchain")
        if kind is None and row.get("hash"):
            kind = _marks.get((chain, row["hash"]))
        if kind is None and row.get("hash"):
            from chainrecon import store
            kind = store.thorchain_mark(chain, row["hash"])
        if kind is None and chain == "tron" and row.get("contract"):
            kind = _vault_memo(row, me)
        if kind == DEPOSIT and row.get("from") == me:
            return DEPOSIT
        if kind == PAYOUT and row.get("to") == me:
            return PAYOUT
        if kind == OTHER:
            return OTHER
    return None


_HEX = set("0123456789abcdefABCDEF")


# marks noted while a history was read that belong to no row of that read (a Tron USDT
# call makes no TRX row) or were read on purpose (`_vault_memo`): (chain, hash) -> kind;
# NO_MEMO when the transaction carries no THORChain memo
NO_MEMO = "none"
_marks: Dict[tuple, str] = {}


def note_mark(chain: str, tx_hash: str, kind: str) -> None:
    """Keep a mark for this command and in the store, so stored rows find it offline."""
    if not tx_hash or not kind:
        return
    _marks[(chain, tx_hash)] = kind
    from chainrecon import chains
    if not chains.USE_STORE:
        return
    try:
        from chainrecon import store
        store.thorchain_mark_put(chain, tx_hash, kind)
    except Exception:
        pass        # a store problem never breaks an investigation


def _vault_memo(row: dict, me: str) -> Optional[str]:
    """A Tron TRC-20 row to or from a shipped vault: its memo, read once with TronGrid
    (add-thorchain-tron-solana decision 3). USDT payouts reach the receiver only as a
    TRC-20 row, so this is how they are told; a deposit's memo is usually known from the
    native read already. Counted against the command's cap; offline nothing is read."""
    other = row.get("to") if row.get("from") == me else row.get("from") if row.get("to") == me else None
    if not other or not is_vault(other, "tron"):
        return None
    offline, _ = _modes()
    if offline:
        return None
    if _state["asked"] >= _state["cap"]:
        _state["unasked"] += 1
        return None
    _state["asked"] += 1
    from chainrecon.fetchers import tron
    try:
        memo = tron.tx_memo(row["hash"])
    except Exception:
        return None             # not read: unmarked now, asked again next time
    if memo is None:
        return None
    kind = memo_kind(memo) or NO_MEMO
    note_mark("tron", row["hash"], kind)
    return kind


def midgard_txid(tx_hash: str) -> str:
    """Midgard's spelling of a transaction hash: hex upper-case without 0x; anything
    else (a Solana signature, base58) as it is — Midgard finds a Solana hash only in
    its own case (checked live 2026-12-02)."""
    h = (tx_hash or "").strip()
    body = h[2:] if h[:2].lower() == "0x" else h
    if body and set(body) <= _HEX:
        return body.upper()
    return h


# ---------------------------------------------------------------- swap legs

FINAL = ("success", "refund", "failed")
ON_THORCHAIN = {"~": "trade asset", "-": "secured asset", "/": "synthetic asset"}


def parse_asset(asset: str, protocol: str = THORCHAIN) -> Dict:
    """'ETH.USDT-0XDAC…' -> {tc_chain: ETH, symbol: USDT, contract: 0xdac…, held: ''};
    'BTC~BTC' (trade), 'BTC-BTC' (secured), 'BTC/BTC' (synth) are held on the protocol's
    own chain, as is its native asset (THOR.RUNE on THORChain, MAYA.CACAO on MAYAChain)."""
    a = cut(asset, 120)
    seps = [(a.find(c), c) for c in (".", "~", "-", "/") if a.find(c) > 0]
    if not seps:
        return {"asset": a, "tc_chain": a.upper(), "symbol": a.upper(), "contract": "", "held": ""}
    i, sep = min(seps)
    chain, rest = a[:i].upper(), a[i + 1:]
    sym, _, contract = rest.partition("-")
    held = ON_THORCHAIN.get(sep, "")
    if chain == PROTOCOLS.get(protocol, PROTOCOLS[THORCHAIN])["native"]:
        held = held or "native"
    return {"asset": a, "tc_chain": chain, "symbol": sym.upper(), "contract": contract.lower(), "held": held}


def _amount(coin: dict, protocol: str = THORCHAIN) -> Optional[float]:
    units = PROTOCOLS.get(protocol, PROTOCOLS[THORCHAIN])["units"]
    try:
        return int(coin.get("amount")) / units.get(str(coin.get("asset") or "").upper(), 1e8)
    except (TypeError, ValueError):
        return None


def _leg(entry: dict, protocol: str = THORCHAIN) -> List[Dict]:
    out = []
    chain_map = PROTOCOLS.get(protocol, PROTOCOLS[THORCHAIN])["chains"]
    for coin in entry.get("coins") or [{}]:
        info = parse_asset(str(coin.get("asset") or ""), protocol)
        tx = str(entry.get("txID") or "").strip()
        chain = None if info["held"] else chain_map.get(info["tc_chain"])
        addr = str(entry.get("address") or "")
        if chain == "bch":                  # Midgard writes CashAddr without its prefix
            from chainrecon import addresses
            addr = addresses.bch_cashaddr(addr) or addr
        out.append({
            "address": cut(addr, 120), "txid": cut(tx, 100),
            "amount": _amount(coin, protocol), "asset": info["asset"], "symbol": info["symbol"],
            "contract": info["contract"], "tc_chain": info["tc_chain"],
            "chain": chain,
            "held": info["held"],
        })
    return out


def legs(action: dict, protocol: str = THORCHAIN) -> Dict:
    """One Midgard action as {protocol, type, status, date, in, out, affiliate, memo, reason,
    streaming}."""
    protocol = protocol if protocol in PROTOCOLS else THORCHAIN
    meta = action.get("metadata") or {}
    sw = meta.get("swap") or meta.get("refund") or {}
    affiliate = str(sw.get("affiliateAddress") or "").strip().lower()
    ins = [x for e in action.get("in") or [] for x in _leg(e, protocol)]
    outs, fees = [], []
    for e in action.get("out") or []:
        for x in _leg(e, protocol):
            # MAYAChain flags its affiliate payouts; THORChain names the address
            if e.get("affiliate") is True or (affiliate and x["address"].lower() == affiliate):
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
    return {"protocol": protocol, "type": cut(typ, 30), "status": status, "date": date, "in": ins, "out": uniq,
            "affiliate": fees, "memo": cut(sw.get("memo")), "reason": cut(sw.get("reason")),
            "streaming": bool(sw.get("isStreamingSwap"))}


def overall_status(actions: List[dict]) -> str:
    """'pending' while any action is; else the first final status."""
    sts = [legs(a)["status"] for a in actions]   # status does not depend on the protocol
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
    if isinstance(amt, float):
        n = f"{amt:.8f}".rstrip("0").rstrip(".")
    elif leg.get("raw"):
        n = f"{leg['raw']} (units unknown)"
    else:
        n = "?"
    return f"{n} {leg['symbol']}"


def _where(leg: Dict, protocol: str = THORCHAIN) -> str:
    if leg.get("held"):
        return f"stays on {pname(protocol)} at {leg['address']} ({leg['held']})"
    chain = leg.get("chain") or leg["tc_chain"]
    note = "" if leg.get("chain") else " (not read by ChainRecon)"
    return f"to {leg['address']} on {chain}{note}"


def _short(tx: str) -> str:
    return tx[:12] + "…" if len(tx) > 14 else tx


def swap_text(sw: Dict, direction: str = "out") -> str:
    """One line for one swap, in ChainRecon's own words around Midgard's values."""
    proto = sw.get("protocol") or THORCHAIN
    name = pname(proto)
    src = " + ".join(_money(x) for x in sw["in"]) or "?"
    if sw["status"] == "refund":
        to = sw["out"][0]["address"] if sw["out"] else (sw["in"][0]["address"] if sw["in"] else "?")
        why = f' (reason: "{sw["reason"]}")' if sw["reason"] else ""
        return f"{name} swap refunded: {src} back to {to}{why}"
    if direction == "in":
        frm = sw["in"][0] if sw["in"] else None
        where = f"from {frm['address']} on {frm.get('chain') or frm['tc_chain']}" if frm else "from ?"
        tx = f", tx {_short(frm['txid'])}" if frm and frm["txid"] else ""
        got = " + ".join(_money(x) for x in sw["out"]) or "?"
        return f"came from a {name} swap: {src} {where}{tx} → {got} ({sw['status']})"
    if not sw["out"]:
        why = f'; reason: "{sw["reason"]}"' if sw.get("reason") else ""
        return f"{name} swap: {src} → no payout yet ({sw['status']}{why})"
    parts = []
    for x in sw["out"]:
        tx = f", tx {_short(x['txid'])}" if x["txid"] and not x["held"] else ""
        parts.append(f"{_money(x)} {_where(x, proto)}{tx}")
    stream = ", streaming" if sw["streaming"] else ""
    return f"{name} swap: {src} → {'; '.join(parts)} ({sw['status']}{stream})"


# ---------------------------------------------------------------- lookups

DEFAULT_CAP, MAX_CAP = 25, 200
PENDING_TTL = 600
_state: Dict = {"asked": 0, "cap": DEFAULT_CAP, "blocked": {}, "unasked": 0}


def no_record_text(protocols) -> str:
    """Why nothing is shown when the Midgard(s) asked know nothing of the hash."""
    names = [pname(p) for p in protocols]
    if len(names) == 1:
        return f"{names[0]}'s Midgard has no record of this transaction"
    return "neither " + " nor ".join(f"{n}'s" for n in names) + " Midgard has a record of this transaction"


NO_RECORD = no_record_text([THORCHAIN])


def reset(cap: Optional[int] = None) -> None:
    """Start a new command: lookups counted from zero, past failures forgotten."""
    _marks.clear()
    _state.update(asked=0, blocked={}, unasked=0,
                  cap=max(0, min(MAX_CAP, cap if cap is not None else DEFAULT_CAP)))


def set_cap(cap: int) -> None:
    _state["cap"] = max(0, min(MAX_CAP, int(cap)))


def unasked() -> int:
    return _state["unasked"]


def _modes():
    from chainrecon import chains
    from chainrecon.fetchers import http
    return chains.OFFLINE, (chains.FORCE_FRESH or http.FRESH)


def lookup(tx_hash: str, protocol: Optional[str] = None) -> Dict:
    """The protocol's record for one transaction hash.

    `protocol` is known for a router row (and when the user names it); None for a
    Bitcoin-like memo, which is asked of THORChain and, only when THORChain has no
    record, of MAYAChain (a failure is not "no record" and does not fall through).
    {status: found|none|not_looked_up, reason, txid, protocol, swaps: [legs…], overall,
    host}. `not_looked_up` says why (offline, cap, Midgard failure); never an empty swap."""
    from chainrecon import store
    from chainrecon.fetchers import midgard
    order = [protocol] if protocol in PROTOCOLS else list(MEMO_ORDER)
    txid = midgard_txid(tx_hash)
    base = {"txid": txid, "protocol": order[0], "host": midgard.host(order[0]), "swaps": [],
            "overall": None}
    offline, fresh = _modes()
    stored = store.swap_get(txid) if txid else None
    if stored and stored.get("protocol", THORCHAIN) not in order:
        stored = None                  # the user named the other protocol
    if stored and not fresh and (offline or stored["status"] in FINAL
                                 or (time_now() - (stored["fetched_at"] or 0)) < PENDING_TTL):
        p = stored.get("protocol") or THORCHAIN
        return {**base, "protocol": p, "host": midgard.host(p), "status": "found", "reason": "stored",
                "swaps": [legs(a, p) for a in stored["actions"]], "overall": stored["status"]}
    if offline:
        return {**base, "status": "not_looked_up", "reason": "offline"}
    if _state["blocked"].get(order[0]):
        return {**base, "status": "not_looked_up", "reason": _state["blocked"][order[0]]}
    if _state["asked"] >= _state["cap"]:
        _state["unasked"] += 1
        return {**base, "status": "not_looked_up",
                "reason": f"cap {_state['cap']} reached; --max-swaps"}
    _state["asked"] += 1                 # one lookup per transaction, whichever Midgard answers
    asked = []
    for p in order:
        res = {**base, "protocol": p, "host": midgard.host(p)}
        if _state["blocked"].get(p):
            return {**res, "status": "not_looked_up",
                    "reason": _fell_through(asked, _state["blocked"][p])}
        try:
            acts = midgard.actions_by_txid(txid, p)
        except midgard.MidgardError as e:
            _state["blocked"][p] = str(e)
            return {**res, "status": "not_looked_up", "reason": _fell_through(asked, str(e))}
        asked.append(p)
        if acts:
            overall = overall_status(acts)
            remember(acts, p)
            return {**res, "status": "found", "reason": "midgard", "swaps": [legs(a, p) for a in acts],
                    "overall": overall}
    return {**base, "status": "none", "reason": no_record_text(asked),
            "host": ", ".join(midgard.host(p) for p in asked)}


def _fell_through(asked: List[str], err: str) -> str:
    """A failure after an earlier Midgard said "no record": say both."""
    return f"{no_record_text(asked)}; {err}" if asked else err


def remember(acts: List[dict], protocol: str = THORCHAIN) -> None:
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
            store.swap_put([t], overall_status(group), group, protocol)
        except Exception:
            pass        # a store problem never breaks an investigation


def time_now() -> int:
    import time
    return int(time.time())


def not_looked_up_text(res: Dict) -> str:
    return f"{pname(res.get('protocol'))} swap not looked up ({res['reason']})"


def finding(address: str, chain: str, tx_hash: str, kind: str, res: Dict) -> Dict:
    """A finding of kind `link` (decision 4): no label, no risk."""
    lines = [swap_text(s, "in" if kind == PAYOUT else "out") for s in res["swaps"]]
    if res["status"] != "found":
        lines = [not_looked_up_text(res) if res["status"] == "not_looked_up" else res["reason"]]
    follows = [c for s in res["swaps"] for x in s["out"] for c in [follow_command(x)] if c]
    proto = res.get("protocol") or THORCHAIN
    return {"kind": KIND_LINK, "method": PROTOCOLS[proto]["method"], "type": f"{proto}-swap",
            "protocol": proto, "address": address,
            "chain": chain, "tx": tx_hash, "direction": kind, "label": "; ".join(lines),
            "status": res.get("overall") or res["status"], "swaps": res["swaps"],
            "follow": list(dict.fromkeys(follows)), "source": f"{source_text(proto)} ({res['host']})",
            "looked_up": res["status"], "reason": res["reason"]}


def history_txs(address: str, chain: str) -> List[tuple]:
    """(tx hash, deposit|payout, protocol or None) of the address's own THORChain and
    MAYAChain transactions, newest first; the protocol is None for a Bitcoin-like memo."""
    if chain not in EVM_ROUTER_CHAINS + MEMO_CHAINS:
        return []
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    out: Dict[str, tuple] = {}
    rows = list(chains.transfers(address, chain))
    if chain == "tron":
        # THORChain's Tron pool also takes USDT: its rows are TRC-20 transfers, read after
        # the native ones so a USDT call's memo is already noted (add-thorchain-tron-solana)
        from chainrecon import assets
        try:
            rows += chains.transfers(address, chain, asset=assets.resolve_asset("usdt", "tron"))
        except Exception:
            pass        # no USDT read: the native swaps are still listed
    for r in rows:
        if (r.get("value") or 0) <= 0 or r.get("kind") or not r.get("hash"):
            continue
        k = row_kind(r, chain, me)
        if k in (DEPOSIT, PAYOUT) and r["hash"] not in out:
            out[r["hash"]] = (k, row_protocol(r, chain, k))
    return [(h, k, p) for h, (k, p) in out.items()]


def row_protocol(row: dict, chain: str, kind: Optional[str]) -> Optional[str]:
    """The protocol of a marked row: its router's on EVM chains, None for a memo."""
    if chain not in EVM_ROUTER_CHAINS:
        return None
    return router_protocol(row.get("to") if kind == DEPOSIT else row.get("from"), chain)


def looks_like_hash(text: str) -> bool:
    """A transaction hash (64 hex, optional 0x) rather than an address."""
    t = (text or "").strip()
    if t[:2].lower() == "0x":
        t = t[2:]
    return len(t) == 64 and all(c in "0123456789abcdefABCDEF" for c in t)
