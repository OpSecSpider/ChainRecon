"""Chainflip swaps as explicit cross-chain links (spec chainflip-swaps).

Chainflip writes no memos. A user deposits on chain A either straight to a
Chainflip Vault (a "vault swap") or to a one-off deposit channel address, which
Chainflip then passes on to its Vault; Chainflip's vault pays out on chain B.
Chainflip records the swap, and its status API (fetchers/chainflip.py) serves
that record by the deposit transaction's hash — so a leg read there is a link
kept by the protocol, not a guess.

This module:

  * recognises Chainflip transactions from the chains' own data only
    (add-chainflip-swaps decision 3): a row to a Vault in the shipped list
    (labels/chainflip_vaults.json), a row into an address whose own history,
    already read by the trace, passes the funds on to a Vault, a Bitcoin
    transaction whose output 1 is an OP_RETURN with Chainflip's version byte,
    and a row from a Vault (a payout);
  * asks the status API about deposit hashes only, paced, capped together
    with THORChain/MAYAChain (`thorchain._state`), cached in `chainflip_swaps`;
  * turns an answer into legs shaped like thorchain.legs, so lines, reports and
    case files share one path (`thorchain.swap_text`).

Everything read from the answer is untrusted text: it is cut, and a "trace on"
command is offered only for an address valid on its chain.
"""
import json
from pathlib import Path
from typing import Dict, List, Optional, Set

from chainrecon import thorchain

PROTOCOL = "chainflip"
NAME = "Chainflip"
METHOD = "chainflip-status"
DEPOSIT, PAYOUT = thorchain.DEPOSIT, thorchain.PAYOUT
MARK = "chainflip"             # kind in thorchain_marks for a Bitcoin vault swap
_HERE = Path(__file__).resolve().parent / "labels"

# chains whose Vaults are in the file and whose rows ChainRecon reads
CHAINS = ("eth", "arbitrum", "bsc", "tron", "btc")
# Chainflip's chain names -> ChainRecon chains it reads
CHAIN_MAP = {"Ethereum": "eth", "Arbitrum": "arbitrum", "Bsc": "bsc", "Bitcoin": "btc",
             "Tron": "tron", "Solana": "solana"}
# (chain, asset) -> decimals, checked live against captured swaps (add-chainflip-swaps 2.2)
DECIMALS = {
    ("Ethereum", "ETH"): 18, ("Ethereum", "USDC"): 6, ("Ethereum", "USDT"): 6, ("Ethereum", "FLIP"): 18,
    ("Ethereum", "WBTC"): 8,
    ("Arbitrum", "ETH"): 18, ("Arbitrum", "USDC"): 6, ("Arbitrum", "USDT"): 6,
    ("Bsc", "BNB"): 18, ("Bsc", "USDT"): 18, ("Bsc", "USDC"): 18,
    ("Bitcoin", "BTC"): 8,
    ("Solana", "SOL"): 9, ("Solana", "USDC"): 6, ("Solana", "USDT"): 6,
    ("Tron", "TRX"): 6, ("Tron", "USDT"): 6,
    ("Polkadot", "DOT"): 10, ("Assethub", "DOT"): 10, ("Assethub", "USDC"): 6, ("Assethub", "USDT"): 6,
}
FINAL = ("completed", "refund", "failed")
SOURCE = "Chainflip's own record of the swap, read from its status API"
PAYOUT_TEXT = ("Chainflip payout — the source swap cannot be looked up by payout hash "
               "(Chainflip's status API knows swaps by their deposit)")
NO_RECORD = "Chainflip's status API has no record of this transaction"

_vaults: Dict[str, Set[str]] = {}
_doc: Dict = {}


# ---------------------------------------------------------------- vaults

def _norm(address: str, chain: str) -> str:
    a = (address or "").strip()
    return a.lower() if a.startswith("0x") or chain == "btc" else a


def _load() -> None:
    if _doc.get("loaded"):
        return
    _doc["loaded"] = True
    try:
        doc = json.loads((_HERE / "chainflip_vaults.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    _doc.update(doc)
    for v in doc.get("vaults") or []:
        c = v.get("chain")
        if c in CHAINS and v.get("address"):
            _vaults.setdefault(c, set()).add(_norm(v["address"], c))


def vault_entries() -> List[Dict]:
    _load()
    return list(_doc.get("vaults") or [])


def vault_how(entry: Dict) -> str:
    """What a vault-list entry is, for `labels why`: a Vault contract, one epoch's Bitcoin vault,
    or one epoch's Bitcoin vault-swap address (add-chainflip-vault-swap-addresses)."""
    kind = entry.get("kind")
    if kind == "btc-vault":
        return "Bitcoin vault of one Chainflip epoch"
    if kind == "btc-vault-swap":
        v = str(entry.get("vault") or "")
        return "Bitcoin vault-swap address of one Chainflip epoch" + (f" (beside vault {v})" if v else "")
    return "Vault contract"


def vault_source() -> str:
    _load()
    return str(_doc.get("source") or "")


def is_vault(address: str, chain: str) -> bool:
    """A Chainflip Vault (contract, Bitcoin vault or Bitcoin vault-swap address) in the shipped list, on this chain."""
    _load()
    return bool(address) and _norm(address, chain) in _vaults.get(chain, set())


# ---------------------------------------------------------------- marks

def op_return_payload(vout: dict) -> Optional[bytes]:
    """The bytes an OP_RETURN output pushes, or None."""
    if (vout or {}).get("scriptpubkey_type") not in ("op_return", "null-data"):
        return None
    toks = str(vout.get("scriptpubkey_asm") or "").split()
    data = "".join(t for t in toks[1:] if not t.startswith("OP_"))
    if not data and vout.get("data_hex"):
        data = str(vout["data_hex"])
    try:
        return bytes.fromhex(data)
    except ValueError:
        return None


def tx_mark(tx: dict) -> Optional[str]:
    """`deposit` for a Bitcoin vault swap: output 1 is an OP_RETURN whose payload starts
    with Chainflip's version byte 0x01 (2–80 bytes) and is not a THORChain-style memo."""
    outs = tx.get("vout") or []
    if len(outs) < 2 or outs[0].get("scriptpubkey_type") in ("op_return", "null-data"):
        return None
    payload = op_return_payload(outs[1])
    if not payload or not 2 <= len(payload) <= 80 or payload[0] != 0x01:
        return None
    if thorchain.memo_kind(payload.decode("utf-8", errors="replace")):
        return None
    return DEPOSIT


def _btc_marked(row: dict, chain: str) -> bool:
    if chain != "btc" or not row.get("hash"):
        return False
    if row.get("chainflip") == DEPOSIT:
        return True
    if "chainflip" in row:
        return False
    from chainrecon import store
    return store.thorchain_mark(chain, row["hash"]) == MARK


def row_kind(row: dict, chain: str, me: str) -> Optional[str]:
    """Is this row of address `me` a Chainflip deposit (to a Vault, or a Bitcoin vault
    swap) or payout (from a Vault)? Channel deposits need the next hop: `channel_rows`."""
    if chain not in CHAINS:
        return None
    if row.get("from") == me and (is_vault(row.get("to"), chain) or _btc_marked(row, chain)):
        return DEPOSIT
    if row.get("to") == me and is_vault(row.get("from"), chain):
        return PAYOUT
    return None


def channel_rows(rows: List[dict], to: str, chain: str, asset=None) -> List[dict]:
    """Of the rows into `to`, those it passed on to a Chainflip Vault afterwards: a deposit
    channel. Reads `to`'s history — call only when the trace reads it anyway."""
    if chain not in CHAINS or not rows or is_vault(to, chain):
        return []
    from chainrecon import chains
    me = chains.norm_addr(to, chain)
    passed = [r.get("timestamp") or 0 for r in chains.transfers(to, chain, asset=asset)
              if r.get("from") == me and is_vault(r.get("to"), chain) and (r.get("value") or 0) > 0]
    if not passed:
        return []
    last = max(passed)
    return [r for r in rows if (r.get("timestamp") or 0) <= last]


def lookup_hash(tx_hash: str, chain: str) -> str:
    """The status API's spelling of a deposit hash: 0x on EVM chains, bare hex elsewhere."""
    h = (tx_hash or "").strip()
    bare = h[2:] if h[:2].lower() == "0x" else h
    from chainrecon import chains
    return ("0x" + bare.lower()) if chains.is_evm(chain) else bare.lower()


# ---------------------------------------------------------------- legs

def _amount(raw, chain: str, asset: str) -> Optional[float]:
    d = DECIMALS.get((chain, asset))
    try:
        n = int(raw)
    except (TypeError, ValueError):
        return None
    return n / 10 ** d if d is not None else None


def _leg(chain: str, asset: str, address: str, raw, txid: str) -> Dict:
    chain, asset = thorchain.cut(chain, 30), thorchain.cut(asset, 20)
    return {"address": thorchain.cut(address, 120), "txid": thorchain.cut(txid, 100),
            "amount": _amount(raw, chain, asset), "raw": thorchain.cut(raw, 40) if raw is not None else "",
            "asset": f"{chain}.{asset}", "symbol": asset.upper(), "contract": "",
            "tc_chain": chain, "chain": CHAIN_MAP.get(chain), "held": ""}


def legs(ans: dict) -> Dict:
    """One status answer as {protocol, type, status, date, in, out, affiliate, memo, reason,
    streaming, swap_id, refund}."""
    dep = ans.get("deposit") or {}
    chan = ans.get("depositChannel") or {}
    src_chain, src_asset = str(ans.get("srcChain") or "?"), str(ans.get("srcAsset") or "?")
    dst_chain, dst_asset = str(ans.get("destChain") or "?"), str(ans.get("destAsset") or "?")
    ins = [_leg(src_chain, src_asset, chan.get("depositAddress") or "", dep.get("amount"), str(dep.get("txRef") or ""))]
    eg, rf, fb = ans.get("swapEgress") or {}, ans.get("refundEgress") or {}, ans.get("fallbackEgress") or {}
    outs = []
    if eg:
        outs.append(_leg(dst_chain, dst_asset, str(ans.get("destAddress") or ""), eg.get("amount"),
                         str(eg.get("txRef") or "")))
    if fb:
        outs.append(_leg(src_chain, src_asset, str((ans.get("ccmParams") or {}).get("fallbackAddress")
                                                    or ans.get("destAddress") or ""),
                         fb.get("amount"), str(fb.get("txRef") or "")))
    refund_to = str((ans.get("fillOrKillParams") or {}).get("refundAddress") or "")
    state = str(ans.get("state") or "").upper()
    failure = ans.get("depositFailure") or ans.get("broadcastFailure") or eg.get("failure") or rf.get("failure") or {}
    reason = thorchain.cut((failure or {}).get("reason") or (failure or {}).get("mode") or "", 200) \
        if isinstance(failure, dict) else thorchain.cut(failure, 200)
    if state == "FAILED":
        status = "failed"
    elif rf and not eg:
        status = "refund"
        outs = [_leg(src_chain, src_asset, refund_to, rf.get("amount"), str(rf.get("txRef") or ""))]
    elif state == "COMPLETED":
        status = "completed"
    else:
        status = "pending"
    try:
        date = int(int(dep.get("witnessedAt") or chan.get("createdAt") or 0) / 1000)
    except (TypeError, ValueError):
        date = 0
    dca = (ans.get("dcaParams") or {}).get("numberOfChunks") or 0
    return {"protocol": PROTOCOL, "type": "swap", "status": status, "date": date, "in": ins, "out": outs,
            "affiliate": [], "memo": "", "reason": reason, "streaming": bool(dca and int(dca) > 1),
            "swap_id": thorchain.cut(ans.get("swapId"), 30), "state": thorchain.cut(state.lower(), 20)}


def trimmed(ans: dict) -> Dict:
    """What is stored: the fields legs() reads (design decision 6)."""
    keep = ("state", "swapId", "srcChain", "srcAsset", "destChain", "destAsset", "destAddress", "deposit",
            "swapEgress", "refundEgress", "fallbackEgress", "fillOrKillParams", "dcaParams", "ccmParams",
            "depositFailure", "broadcastFailure")
    out = {k: ans[k] for k in keep if k in ans}
    chan = ans.get("depositChannel") or {}
    if chan:
        out["depositChannel"] = {k: chan.get(k) for k in ("id", "depositAddress", "createdAt")}
    return out


# ---------------------------------------------------------------- lookups

def lookup(tx_hash: str, chain: Optional[str] = None, ident: Optional[str] = None) -> Dict:
    """Chainflip's record for one deposit hash (or, from the `chainflip` command, a swap or
    channel id). {status: found|none|not_looked_up, reason, txid, protocol, swaps, overall,
    host}; `not_looked_up` says why (offline, cap, rate-limited, failure)."""
    from chainrecon import store
    from chainrecon.fetchers import chainflip as cf
    key = ident if ident is not None else lookup_hash(tx_hash, chain or "eth")
    base = {"txid": key, "protocol": PROTOCOL, "host": cf.host(), "swaps": [], "overall": None}
    offline, fresh = thorchain._modes()
    stored = store.chainflip_get(key) if key else None
    if stored and not fresh and (offline or stored["state"] in FINAL):
        sw = legs(stored["answer"])
        return {**base, "status": "found", "reason": "stored", "swaps": [sw], "overall": sw["status"]}
    if offline:
        return {**base, "status": "not_looked_up", "reason": "offline"}
    st = thorchain._state
    if st["blocked"].get(PROTOCOL):
        return {**base, "status": "not_looked_up", "reason": st["blocked"][PROTOCOL]}
    if st["asked"] >= st["cap"]:
        st["unasked"] += 1
        return {**base, "status": "not_looked_up", "reason": f"cap {st['cap']} reached; --max-swaps"}
    st["asked"] += 1                  # one lookup per transaction, shared with THORChain/MAYAChain
    try:
        ans = cf.swap(key)
    except cf.ChainflipError as e:
        st["blocked"][PROTOCOL] = str(e)
        return {**base, "status": "not_looked_up", "reason": str(e)}
    if not ans:
        return {**base, "status": "none", "reason": NO_RECORD}
    sw = legs(ans)
    if sw["status"] in FINAL:
        keys = [key] + [lookup_hash(x["txid"], x.get("chain") or "eth") for x in sw["in"] if x["txid"]]
        try:
            store.chainflip_put(list(dict.fromkeys(keys)), sw["swap_id"], sw["status"], trimmed(ans))
        except Exception:
            pass            # a store problem never breaks an investigation
    return {**base, "status": "found", "reason": "status-api", "swaps": [sw], "overall": sw["status"]}


def not_looked_up_text(res: Dict) -> str:
    return f"{NAME} swap not looked up ({res['reason']})"


def finding(address: str, chain: str, tx_hash: str, kind: str, res: Optional[Dict]) -> Dict:
    """A finding of kind `link`: no label, no risk. A payout is never looked up."""
    from chainrecon.fetchers import chainflip as cf
    if kind == PAYOUT or res is None:
        res = {"status": "none", "reason": PAYOUT_TEXT, "swaps": [], "overall": None, "host": cf.host()}
    lines = [thorchain.swap_text(s, "out") for s in res["swaps"]]
    if res["status"] != "found":
        lines = [not_looked_up_text(res) if res["status"] == "not_looked_up" else res["reason"]]
    follows = [c for s in res["swaps"] for x in s["out"] for c in [thorchain.follow_command(x)] if c]
    return {"kind": thorchain.KIND_LINK, "method": METHOD, "type": "chainflip-swap", "protocol": PROTOCOL,
            "address": address, "chain": chain, "tx": tx_hash, "direction": kind, "label": "; ".join(lines),
            "status": res.get("overall") or res["status"], "swaps": res["swaps"],
            "follow": list(dict.fromkeys(follows)), "source": f"{SOURCE} ({res['host']})",
            "looked_up": res["status"], "reason": res["reason"]}


def history_txs(address: str, chain: str) -> List[tuple]:
    """(tx hash, deposit|payout) of the address's own rows to or from a Chainflip Vault and its
    Bitcoin vault swaps, newest first. Channel deposits are not found here (that needs the
    recipients' histories)."""
    if chain not in CHAINS:
        return []
    from chainrecon import chains
    me = chains.norm_addr(address, chain)
    out: Dict[str, str] = {}
    for r in chains.transfers(address, chain):
        if (r.get("value") or 0) <= 0 or r.get("kind") or not r.get("hash"):
            continue
        k = row_kind(r, chain, me)
        if k and r["hash"] not in out:
            out[r["hash"]] = k
    return list(out.items())


def looks_like_id(text: str) -> Optional[str]:
    """`hash`, `swap` or `channel` for what the `chainflip` command accepts, else None."""
    t = (text or "").strip()
    if thorchain.looks_like_hash(t):
        return "hash"
    if t.isdigit() and 0 < len(t) <= 12:
        return "swap"
    parts = t.split("-")
    if len(parts) == 3 and parts[0].isdigit() and parts[2].isdigit() and parts[1].isalpha() and len(parts[1]) <= 20:
        return "channel"
    return None
