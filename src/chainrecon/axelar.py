"""Axelar transfers as links named by the sender (spec axelar-bridge, add-xrpl-evm-axelar).

Axelar moves tokens between chains through its own network. Unlike THORChain, the
sender names the receiver in the source transaction itself:

  * on the XRP Ledger, a Payment to Axelar's multisig account carries memos
    `type=interchain_transfer`, `destination_chain`, `destination_address`,
    `gas_fee_amount`;
  * on an EVM chain, a call to the Interchain Token Service (ITS) `interchainTransfer`
    carries the destination chain and address in its input;
  * on the receiving EVM chain, ITS `execute` carries a payload naming the source chain
    and source address.

So the leg is read from chain data, without an indexer. This module recognises those
transactions, decodes them, and counts the extra reads against a per-command cap.
Everything decoded is untrusted text: cut, and an address is followed only when it is
valid on its chain.
"""
import contextlib
import json
from pathlib import Path
from typing import Dict, List, Optional

ZERO = "0x0000000000000000000000000000000000000000"
# Axelar's ITS proxy has the same address on every EVM chain it is deployed on
# (CREATE3); the per-chain list is labels/axelar.json (decision 6, the selftest keeps
# these two in step with it).
ITS = "0xb5fb4be02232b1bba4dc8f81dc24c26980de9e3c"
XRPL_ACCOUNT = "rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw"

_doc: Dict = {}


def _load() -> Dict:
    """labels/axelar.json, built by tools/refresh_axelar.py from Axelar's own list."""
    if not _doc:
        path = Path(__file__).parent / "labels" / "axelar.json"
        _doc.update(json.loads(path.read_text(encoding="utf-8")))
    return _doc


def entries() -> List[Dict]:
    return list(_load().get("entries", []))


def source() -> str:
    return _load().get("source", "")


def fetched() -> str:
    return _load().get("fetched", "")


def xrp_token_id() -> str:
    return _load().get("xrp_token_id", "")


def our_chain(axelar_chain: str) -> Optional[str]:
    """The ChainRecon chain for an Axelar chain name (`xrpl-evm` → `xrplevm`), or None."""
    return _load().get("chains", {}).get(str(axelar_chain or "").strip().lower())


def _addresses(chain: str) -> Dict[str, Dict]:
    return {(e["address"] if chain in ("xrp", "sol") else e["address"].lower()): e
            for e in entries() if chain in e.get("chains", [])}


def is_axelar(address: str, chain: str) -> bool:
    """An address in the shipped list for that chain."""
    a = address if chain in ("xrp", "sol") else (address or "").lower()
    return a in _addresses(chain)


def is_its(address: str, chain: str) -> bool:
    e = _addresses(chain).get(address if chain in ("xrp", "sol") else (address or "").lower())
    return bool(e) and "InterchainTokenService" in e.get("contracts", [])

SEL_EXECUTE = "0x49160658"              # execute(bytes32,string,string,bytes)
SEL_TRANSFER = "0xda081c73"             # interchainTransfer(bytes32,string,bytes,uint256,bytes,uint256)

TEXT_CAP = 120

# per-command reads (decision 11): `tx` on the XRP Ledger and one-transaction reads on
# EVM chains share the cap
DEFAULT_CAP = 50
_state: Dict = {"asked": 0, "cap": DEFAULT_CAP, "unasked": 0}
# Axelarscan lookups (add-axelarscan-legs decision 7): a cap of their own
SCAN_CAP = 50
SCAN_TTL = 3600                      # pending / not found asked again after an hour
_scan: Dict = {"asked": 0, "cap": SCAN_CAP, "unasked": 0, "error": ""}


def reset(cap: Optional[int] = None, scan_cap: Optional[int] = None) -> None:
    """Start a new command: reads and Axelarscan lookups counted from zero."""
    _state.update(asked=0, unasked=0, cap=DEFAULT_CAP if cap is None else max(0, int(cap)))
    _scan.update(asked=0, unasked=0, error="", cap=SCAN_CAP if scan_cap is None else max(0, int(scan_cap)))


@contextlib.contextmanager
def stored_only():
    """Inside: legs and Axelarscan records come from the store only; anything not stored
    is `unread` (add-axelar-step-trace decision 6: the page's auto trace stays fast and
    the Transfers tab looks legs up on request)."""
    old = _state.get("store_only", False)
    _state["store_only"] = True
    try:
        yield
    finally:
        _state["store_only"] = old


def unasked() -> int:
    return _state["unasked"]


def _offline() -> bool:
    from chainrecon import chains
    return chains.OFFLINE


def _budget() -> bool:
    """One more read allowed? Counts it, or counts a read left out at the cap."""
    if _state["asked"] >= _state["cap"]:
        _state["unasked"] += 1
        return False
    _state["asked"] += 1
    return True


def cut(text, n: int = TEXT_CAP) -> str:
    text = "".join(ch for ch in str(text or "") if ch.isprintable())
    return text if len(text) <= n else text[: n - 1] + "…"


def evm_tx(tx_hash: str, chain: str) -> Optional[dict]:
    """One EVM transaction (to, input, value), read once and counted; None offline, at the
    cap, or when the read fails (not stored: asked again next time)."""
    if _offline() or not tx_hash or not _budget():
        return None
    from chainrecon.fetchers import etherscan
    try:
        return etherscan.get_tx(tx_hash, chain)
    except etherscan.EtherscanError:
        return None


# ---------------------------------------------------------------- XRPL EVM's XRP rows

MINTED = "minted by the chain"


def mark_coin_rows(rows: List[Dict], chain: str) -> List[Dict]:
    """XRPL EVM's XRP moved by Cosmos EVM's bank appears only as a token row of
    0xEeee…EEeE from or to the zero address (decision 4). Such a row inside an ITS
    transaction is shown from or to ITS, so the trace stops at the bridge; a mint not
    made by ITS keeps 0x0 and says it was minted by the chain. A burn is retargeted
    from a normal row of the same hash to ITS when the history has one, else after
    reading the transaction once."""
    if chain != "xrplevm":
        return rows
    to_its = {r.get("hash") for r in rows if r.get("to") == ITS and r.get("from") != ZERO}
    for r in rows:
        mint, burn = r.get("from") == ZERO, r.get("to") == ZERO
        if not (mint or burn) or r.get("axelar"):
            continue
        if burn and r.get("hash") in to_its:
            r["to"], r["axelar"] = ITS, "transfer"
            continue
        tx = evm_tx(r.get("hash", ""), chain)
        if tx is None:              # offline, at the cap or not read: left as it is
            continue
        if tx["to"] == ITS and mint and tx["input"].startswith(SEL_EXECUTE):
            r["from"], r["axelar"] = ITS, "execute"
        elif tx["to"] == ITS and burn:
            r["to"], r["axelar"] = ITS, "transfer"
        elif mint:
            r["note"] = MINTED
    return rows


# ---------------------------------------------------------------- decoding

# links (decision 10): who named the other side
KIND_LINK = "link"
METHOD_MEMO, METHOD_CALLDATA, METHOD_PAYLOAD = "axelar-memo", "axelar-calldata", "axelar-payload"
SOURCE = ("named by the sender in the Axelar transfer; the arrival is not checked")
SOURCE_PAYLOAD = "named by Axelar's message that paid it out"

XRPL_DROPS = 1_000_000


def _text(hexstr: str) -> Optional[str]:
    try:
        return bytes.fromhex(hexstr or "").decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None


def memos(tx: dict) -> Dict[str, str]:
    """An XRP Ledger transaction's memos as {type: data}, both hex-decoded text; a memo
    whose type or data is not text is left out."""
    out: Dict[str, str] = {}
    for m in tx.get("Memos") or []:
        body = m.get("Memo") or {}
        key, val = _text(body.get("MemoType", "")), _text(body.get("MemoData", ""))
        if key and val is not None and key not in out:
            out[key.strip()] = val.strip()
    return out


def _b58(raw: bytes) -> str:
    from chainrecon.addresses import B58_ALPHABET
    n, out = int.from_bytes(raw, "big"), ""
    while n:
        n, r = divmod(n, 58)
        out = B58_ALPHABET[r] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\0"))) + out


def _address(text: str, chain: Optional[str]) -> str:
    """An address named in a memo or message, in its chain's spelling: an EVM address
    without 0x gets it; 32 raw bytes for Solana are written in base58. Untrusted: cut."""
    t = cut(text).strip()
    if chain == "sol" and t.startswith("0x") and len(t) == 66:
        try:
            return _b58(bytes.fromhex(t[2:]))
        except ValueError:
            return t
    from chainrecon import chains as _chains
    if chain and _chains.is_evm(chain) and len(t) == 40 and all(c in "0123456789abcdefABCDEF" for c in t):
        t = "0x" + t
    return t.lower() if chain and _chains.is_evm(chain) else t


def valid_on(address: str, chain: Optional[str]) -> bool:
    if not chain or not address:
        return False
    from chainrecon import addresses
    try:
        return bool(addresses.validate(address, chain)[0])
    except Exception:
        return False


def follow_command(leg: Dict) -> Optional[str]:
    """`chainrecon trace …` for the other side, when its chain is read and the address
    valid there (decision 10); `--direction in` for an arrival's sender."""
    if leg.get("kind") == "out" and valid_on(leg.get("dst_address", ""), leg.get("dst_chain")):
        return f"chainrecon trace {leg['dst_address']} --chain {leg['dst_chain']}"
    if leg.get("kind") == "in" and valid_on(leg.get("src_address", ""), leg.get("src_chain")):
        return f"chainrecon trace {leg['src_address']} --chain {leg['src_chain']} --direction in"
    return None


def _xrp_amount(a) -> Optional[float]:
    """Drops as a string are XRP; an issued-token amount is a dict (value as text)."""
    if isinstance(a, str):
        try:
            return int(a) / XRPL_DROPS
        except ValueError:
            return None
    if isinstance(a, dict):
        try:
            return float(a.get("value"))
        except (TypeError, ValueError):
            return None
    return None


def xrpl_leg(entry: dict) -> Optional[Dict]:
    """An `account_tx` / `tx` entry as an Axelar leg (decisions 7, 9): a Payment to
    Axelar's account (`out`, `message` when its type is not a transfer) or from it
    (`payout`). None for anything else or a failed transaction."""
    tx, meta = entry.get("tx_json") or entry.get("tx") or {}, entry.get("meta") or {}
    if tx.get("TransactionType") != "Payment" or meta.get("TransactionResult") != "tesSUCCESS":
        return None
    frm, to = tx.get("Account", ""), tx.get("Destination", "")
    h = entry.get("hash") or tx.get("hash") or ""
    m = memos(tx)
    delivered = meta.get("delivered_amount", meta.get("DeliveredAmount"))
    amount = _xrp_amount(delivered if delivered is not None else tx.get("DeliverMax", tx.get("Amount")))
    token = "XRP" if isinstance(delivered, str) or delivered is None else \
        cut((delivered or {}).get("currency", "?"), 40)
    if to == XRPL_ACCOUNT and frm != XRPL_ACCOUNT:
        if m.get("type") != "interchain_transfer":
            return {"chain": "xrp", "tx_hash": h, "kind": "message", "src_chain": "xrp", "src_address": frm,
                    "dst_chain": our_chain(m.get("destination_chain", "")),
                    "dst_chain_name": cut(m.get("destination_chain", ""), 40), "dst_address": "",
                    "token": token, "amount": amount, "fee": None, "type": cut(m.get("type", ""), 40)}
        dst = our_chain(m.get("destination_chain", ""))
        try:
            fee = int(m.get("gas_fee_amount", "")) / XRPL_DROPS if token == "XRP" else float(m["gas_fee_amount"])
        except (KeyError, ValueError):
            fee = None
        return {"chain": "xrp", "tx_hash": h, "kind": "out", "src_chain": "xrp", "src_address": frm,
                "dst_chain": dst, "dst_chain_name": cut(m.get("destination_chain", ""), 40),
                "dst_address": _address(m.get("destination_address", ""), dst),
                "token": token, "amount": amount, "fee": fee}
    if frm == XRPL_ACCOUNT and to != XRPL_ACCOUNT:
        return {"chain": "xrp", "tx_hash": h, "kind": "payout", "src_chain": None, "src_address": "",
                "dst_chain": "xrp", "dst_address": to, "token": token, "amount": amount, "fee": None,
                "message_id": cut(m.get("message_id", ""), 100), "type": cut(m.get("type", ""), 40)}
    return None


# --- ABI (only what ITS uses: static words, dynamic bytes and strings)

def _words(data: bytes, at: int) -> int:
    return int.from_bytes(data[at:at + 32], "big")


def _dyn(data: bytes, head: int) -> bytes:
    """The dynamic `bytes`/`string` whose offset is the word at `head`."""
    off = _words(data, head)
    n = _words(data, off)
    if off + 32 + n > len(data):
        raise ValueError("short ABI data")
    return data[off + 32: off + 32 + n]


def _addr_bytes(b: bytes) -> str:
    """A destination/source address given as bytes: printable text (XRPL r-address) as
    text, 20 raw bytes as an EVM address, anything else as hex."""
    try:
        t = b.decode("ascii")
        if t and all(32 < ord(c) < 127 for c in t):
            return cut(t)
    except UnicodeDecodeError:
        pass
    return "0x" + b.hex()


def _amount(units: int, token_id: str, chain: Optional[str] = None) -> Optional[float]:
    """An ITS amount in coins for XRP's token id (18 decimals on EVM chains), else None."""
    if token_id == xrp_token_id():
        return units / 10 ** 18
    return None


def decode_transfer(input_hex: str) -> Optional[Dict]:
    """ITS `interchainTransfer(bytes32 tokenId, string destinationChain, bytes
    destinationAddress, uint256 amount, bytes metadata, uint256 gasValue)` (decision 8)."""
    h = (input_hex or "").lower()
    if not h.startswith(SEL_TRANSFER):
        return None
    try:
        d = bytes.fromhex(h[10:])
        token = "0x" + d[0:32].hex()
        return {"token_id": token, "dst_chain_name": cut(_dyn(d, 32).decode("utf-8", "replace"), 40),
                "dst_address": _addr_bytes(_dyn(d, 64)), "units": _words(d, 96),
                "gas": _words(d, 160)}
    except (ValueError, IndexError):
        return None


# ITS message types (InterchainTokenService.sol): 0 transfer, 3 sent to the hub, 4 from the hub
MSG_TRANSFER, MSG_TO_HUB, MSG_FROM_HUB = 0, 3, 4


def decode_payload(payload: bytes) -> Optional[Dict]:
    """An ITS message: (source chain from the hub, transfer fields), or None when it is not
    an interchain transfer."""
    try:
        typ = _words(payload, 0)
        src_chain = None
        if typ == MSG_FROM_HUB:
            src_chain = _dyn(payload, 32).decode("utf-8", "replace")
            payload = _dyn(payload, 64)
            typ = _words(payload, 0)
        if typ != MSG_TRANSFER:
            return None
        return {"src_chain_name": cut(src_chain or "", 40), "token_id": "0x" + payload[32:64].hex(),
                "src_address": _addr_bytes(_dyn(payload, 64)), "dst_address": _addr_bytes(_dyn(payload, 96)),
                "units": _words(payload, 128)}
    except (ValueError, IndexError, UnicodeDecodeError):
        return None


def decode_execute(input_hex: str) -> Optional[Dict]:
    """ITS `execute(bytes32 commandId, string sourceChain, string sourceAddress, bytes
    payload)` carrying an interchain transfer (decision 9)."""
    h = (input_hex or "").lower()
    if not h.startswith(SEL_EXECUTE):
        return None
    try:
        d = bytes.fromhex(h[10:])
        msg = decode_payload(_dyn(d, 96))
        if msg is None:
            return None
        if not msg["src_chain_name"]:          # straight from the source chain, not via the hub
            msg["src_chain_name"] = cut(_dyn(d, 32).decode("utf-8", "replace"), 40)
        return msg
    except (ValueError, IndexError):
        return None


def evm_leg(tx: dict, chain: str, me: str) -> Optional[Dict]:
    """An EVM transaction to ITS as an Axelar leg: `out` for `interchainTransfer` sent by
    `me`, `in` for an `execute` paying `me`, `call` for any other call to ITS."""
    if not tx or not is_its(tx.get("to", ""), chain):
        return None
    me = (me or "").lower()
    h = tx.get("hash", "")
    t = decode_transfer(tx.get("input", ""))
    if t is not None and tx.get("from", me) in (me, ""):
        dst = our_chain(t["dst_chain_name"])
        xrp = t["token_id"] == xrp_token_id()
        return {"chain": chain, "tx_hash": h, "kind": "out", "src_chain": chain, "src_address": me,
                "dst_chain": dst, "dst_chain_name": t["dst_chain_name"],
                "dst_address": _address(t["dst_address"], dst),
                "token": "XRP" if xrp else f"units of ITS token {t['token_id'][:18]}…",
                "amount": _amount(t["units"], t["token_id"]) if xrp else t["units"],
                "fee": t["gas"] / 10 ** 18}
    e = decode_execute(tx.get("input", ""))
    if e is not None:
        if (e["dst_address"] or "").lower() != me:
            return None                         # a message for someone else names no source here
        src = our_chain(e["src_chain_name"])
        xrp = e["token_id"] == xrp_token_id()
        return {"chain": chain, "tx_hash": h, "kind": "in", "src_chain": src,
                "src_chain_name": e["src_chain_name"], "src_address": _address(e["src_address"], src),
                "dst_chain": chain, "dst_address": me,
                "token": "XRP" if xrp else f"units of ITS token {e['token_id'][:18]}…",
                "amount": _amount(e["units"], e["token_id"]) if xrp else e["units"], "fee": None}
    return {"chain": chain, "tx_hash": h, "kind": "call", "src_chain": chain, "src_address": me,
            "dst_chain": None, "dst_address": "", "token": "", "amount": None, "fee": None}


def method_of(leg: Dict) -> str:
    if leg.get("kind") == "in":
        return METHOD_PAYLOAD
    return METHOD_MEMO if leg.get("chain") == "xrp" else METHOD_CALLDATA


# ---------------------------------------------------------------- legs in a trace

CHAIN_NAMES = {"xrp": "the XRP Ledger", "xrplevm": "XRPL EVM"}
NOT_LOOKED_UP = {"offline": "offline, and not read before",
                 "cap": f"over this command's cap of {DEFAULT_CAP} Axelar reads; legs read are stored, "
                        f"so running it again reads the next {DEFAULT_CAP}",
                 "failed": "the transaction could not be read",
                 "unread": "not read yet; Look up in the address's Transfers tab, or `chainrecon trace`, reads it"}


def chain_name(chain: Optional[str], axelar_name: str = "") -> str:
    if chain:
        return CHAIN_NAMES.get(chain, chain)
    return f"{cut(axelar_name, 40) or 'another chain'} (not read by ChainRecon)"


def _key(address: str, chain: str) -> str:
    from chainrecon import chains as _chains
    return _chains.norm_addr(address, chain)


_noted: Dict[tuple, Optional[Dict]] = {}      # (chain, hash, address) -> leg seen in a history read


def note_xrpl(entry: dict) -> None:
    """An XRP Ledger history entry touching Axelar's account: its memos are at hand, so
    the leg is kept (and stored) without reading the transaction again."""
    leg = xrpl_leg(entry)
    if not leg:
        return
    me = leg.get("src_address") if leg["kind"] in ("out", "message") else leg.get("dst_address")
    if not me:
        return
    key = ("xrp", leg["tx_hash"], me)
    if key in _noted:
        return
    _noted[key] = leg
    from chainrecon import chains as _chains, store
    if _chains.USE_STORE:
        try:
            store.axelar_put("xrp", leg["tx_hash"], me, leg)
        except Exception:
            pass


def leg_for(chain: str, tx_hash: str, address: str):
    """(leg or None, status) for one transaction on an edge with an Axelar address, seen
    from `address`: stored first; else read once (XRPL `tx`, EVM one transaction),
    counted against the cap, and stored. status: found, none, offline, cap, failed."""
    from chainrecon import chains as _chains, store
    me = _key(address, chain)
    if (chain, tx_hash, me) in _noted:
        return _noted[(chain, tx_hash, me)], "found"
    if _chains.USE_STORE:
        got = store.axelar_get(chain, tx_hash, me)
        if got is not None:
            return (None, "none") if got.get("kind") == "none" else (got, "found")
    if _state.get("store_only"):
        return None, "unread"
    if _offline():
        return None, "offline"
    if not _budget():
        return None, "cap"
    leg = None
    try:
        if chain == "xrp":
            from chainrecon.fetchers import xrpl
            entry = xrpl.rpc("tx", {"transaction": tx_hash, "binary": False, "api_version": 2})
            leg = xrpl_leg(entry)
            if leg and me not in (leg.get("src_address"), leg.get("dst_address")):
                leg = None
        else:
            from chainrecon.fetchers import etherscan
            leg = evm_leg(etherscan.get_tx(tx_hash, chain), chain, me)
    except Exception:
        return None, "failed"
    if _chains.USE_STORE:
        try:
            store.axelar_put(chain, tx_hash, me, leg)
        except Exception:
            pass
    return (leg, "found") if leg else (None, "none")


def edge_hashes(address: str, to: str, chain: str, asset=None, direction: str = "out") -> List[str]:
    """Transactions on the edge address→to (out) or to→address (in) when `to` is an Axelar
    address on `chain`, newest first."""
    if not is_axelar(to, chain):
        return []
    from chainrecon import chains as _chains
    me = _chains.norm_addr(address, chain)
    near, far = ("from", "to") if direction == "out" else ("to", "from")
    rows = [r for r in _chains.transfers(address, chain, asset=asset)
            if r.get(near) == me and r.get(far) == to and (r.get("value") or 0) > 0 and r.get("hash")]
    rows.sort(key=lambda r: r.get("timestamp") or 0, reverse=True)
    return list(dict.fromkeys(r["hash"] for r in rows))


def _num(x) -> str:
    return f"{x:.6g}" if isinstance(x, (int, float)) else "?"


def group(legs: List[Dict]) -> List[Dict]:
    """Legs to the same place (kind, other chain, other address, token, type) as one, amounts
    and fees summed, `count` and `hashes` kept (a bot bridging hundreds of times is one
    line, not hundreds)."""
    out: Dict[tuple, Dict] = {}
    for leg in legs:
        k = (leg.get("kind"), leg.get("dst_chain") if leg.get("kind") == "out" else leg.get("src_chain"),
             leg.get("dst_address") if leg.get("kind") == "out" else leg.get("src_address"),
             leg.get("token"), leg.get("type"), leg.get("dst_chain_name"), leg.get("src_chain_name"))
        g = out.get(k)
        if g is None:
            out[k] = dict(leg, count=1, hashes=[leg.get("tx_hash", "")])
            continue
        g["count"] += 1
        g["hashes"].append(leg.get("tx_hash", ""))
        for f in ("amount", "fee"):
            if isinstance(g.get(f), (int, float)) and isinstance(leg.get(f), (int, float)):
                g[f] += leg[f]
            else:
                g[f] = None
        if leg.get("kind") == "payout":
            g["message_id"] = ""
    return list(out.values())


def leg_text(leg: Dict) -> str:
    """One line for a leg (or a group of them), words from the rules; addresses and names
    already cut."""
    n = leg.get("count") or 1
    text = _leg_text(leg)
    if n > 1 and text.startswith("Axelar: "):
        return f"Axelar, {n} transfers: " + text[len("Axelar: "):]
    return f"{n}× {text}" if n > 1 else text


def _leg_text(leg: Dict) -> str:
    kind, tok = leg.get("kind"), leg.get("token") or ""
    if kind == "out":
        where = chain_name(leg.get("dst_chain"), leg.get("dst_chain_name", ""))
        fee = leg.get("fee")
        if leg.get("chain") == "xrp" and isinstance(fee, (int, float)) and isinstance(leg.get("amount"), (int, float)):
            money = (f"{_num(leg['amount'])} {tok} sent, fee {_num(fee)} {tok}, "
                     f"about {_num(leg['amount'] - fee)} {tok} expected there")
        else:
            from chainrecon import chains as _chains
            money = f"{_num(leg.get('amount'))} {tok}" + \
                (f" (gas paid {_num(fee)} {_chains.symbol(leg.get('chain', ''))})" if fee else "")
        return (f"Axelar: {money} → {leg.get('dst_address') or '?'} on {where} — receiver named by the "
                "sender; arrival not checked [link]")
    if kind == "in":
        where = chain_name(leg.get("src_chain"), leg.get("src_chain_name", ""))
        return (f"Axelar: {_num(leg.get('amount'))} {tok} sent by {leg.get('src_address') or '?'} on {where} "
                "— named by Axelar's message that paid it out [link]")
    if kind == "payout":
        mid = leg.get("message_id")
        what = f"Axelar payout (message {mid})" if mid else f"Axelar payouts, {_num(leg.get('amount'))} {tok}"
        return (f"{what} — the XRP Ledger does not name the sender; "
                "the message id can be looked up on axelarscan.io")
    if kind == "message":
        return f"Axelar message ({leg.get('type') or 'no type'}), not a transfer — no receiver to follow"
    return "Axelar ITS call, not a transfer to a named receiver"


def not_looked_up_text(status: str, tx_hash: str, count: int = 1) -> str:
    if count > 1:
        return (f"{count} Axelar transfers not looked up: {NOT_LOOKED_UP.get(status, status)} "
                f"(newest tx {tx_hash[:16]}…)")
    return f"Axelar transfer not looked up: {NOT_LOOKED_UP.get(status, status)} (tx {tx_hash[:16]}…)"


def finding(address: str, chain: str, tx_hash: str, direction: str, leg: Optional[Dict], status: str,
            symbol: str) -> Dict:
    """A finding of kind `link` (decision 10): no label, no risk."""
    follow = follow_command(leg) if leg else None
    text = leg_text(leg) if leg else not_looked_up_text(status, tx_hash)
    amount = (leg or {}).get("amount") if isinstance((leg or {}).get("amount"), (int, float)) else 0
    return {"kind": KIND_LINK, "method": method_of(leg) if leg else METHOD_CALLDATA, "type": "axelar-transfer",
            "protocol": "axelar", "address": address, "chain": chain, "tx": tx_hash, "direction": direction,
            "label": text, "lines": [text], "status": status, "leg": leg or {},
            "follow": [follow] if follow else [],
            "source": SOURCE_PAYLOAD if (leg or {}).get("kind") == "in" else SOURCE,
            "looked_up": "found" if leg else status, "reason": "" if leg else NOT_LOOKED_UP.get(status, status),
            "risk": 0, "value_reached": round(amount or 0, 8), "symbol": symbol, "usd_reached": None,
            "tx_count": 1}


# ---------------------------------------------------------------- Axelarscan's record
# (add-axelarscan-legs). Every transfer is two Axelar messages through the hub: source
# chain → `axelar`, then `axelar` → destination chain, whose `call.parentMessageID` is
# the first message's id. Axelarscan is Axelar's indexer, not chain data: its record is
# shown next to the leg read from the chain, never in its place.

STATE_ARRIVED, STATE_FAILED, STATE_PENDING = "arrived", "failed", "pending"
HUB = "axelar"
SCAN_SOURCE = "named by Axelarscan (Axelar's indexer)"


def _m_chain(m: Dict, part: str) -> str:
    return str(((m.get(part) or {}).get("chain")) or "").strip().lower()


def _m_tx(m: Dict, part: str) -> str:
    return str(((m.get(part) or {}).get("transactionHash")) or "")


def _same_tx(a: str, b: str) -> bool:
    norm = lambda h: str(h or "").lower().removeprefix("0x")
    return bool(a) and norm(a) == norm(b)


def _scan_state(m: Optional[Dict]) -> str:
    s = str((m or {}).get("simplified_status") or "").lower()
    return STATE_ARRIVED if s == "received" else STATE_FAILED if s == "failed" else STATE_PENDING


def _scan_amount(it: Dict, chain: Optional[str]) -> Optional[float]:
    """`interchain_transfer.amount` in whole tokens (decision 4)."""
    try:
        units = int(str(it.get("amount")))
    except (TypeError, ValueError):
        return None
    dec = it.get("decimals")
    if not isinstance(dec, int) or isinstance(dec, bool) or not 0 <= dec <= 36:
        if chain != "xrp":
            return None
        dec = 6
    return units / 10 ** dec


def _side(m: Optional[Dict], part: str) -> Dict:
    """Chain (ours or None), Axelar's name for it, and the transaction of one end."""
    name = _m_chain(m or {}, part)
    return {"chain": our_chain(name), "chain_name": cut(name, 40), "tx": cut(_m_tx(m or {}, part), 100)}


def record_from(chain: str, tx_hash: str, search) -> Optional[Dict]:
    """Axelarscan's record of the transfer `tx_hash` on `chain` is part of (decisions 2–4),
    asking `search(txHash=…)` / `search(messageId=…)` at most 3 times. None when
    Axelarscan holds no message for it. Errors of `search` propagate."""
    msgs = search(txHash=tx_hash)
    src = next((m for m in msgs if our_chain(_m_chain(m, "call")) == chain
                and _same_tx(_m_tx(m, "call"), tx_hash)), None)
    if src is None:
        src = next((m for m in msgs if our_chain(_m_chain(m, "call")) == chain), None)
    if src is not None:                                     # the leg's transaction sent it
        first, last = src, None
        if _m_chain(first, "executed") == HUB and _m_tx(first, "executed"):
            hop = search(txHash=_m_tx(first, "executed"))
            last = next((m for m in hop if m.get("call", {}).get("parentMessageID") == first.get("message_id")), None)
        elif _m_chain(first, "executed"):
            last = first                                    # a direct route, no hub hop
        direction = "out"
    else:                                                   # the leg's transaction paid it out
        last = next((m for m in msgs if our_chain(_m_chain(m, "executed")) == chain
                     and _same_tx(_m_tx(m, "executed"), tx_hash)), None)
        if last is None:
            return None
        first = None
        pid = (last.get("call") or {}).get("parentMessageID")
        if pid:
            first = next((m for m in search(messageId=pid) if m.get("message_id") == pid), None)
        elif _m_chain(last, "call") != HUB:
            first = last
        direction = "in"
    it_first = (first or {}).get("interchain_transfer") or {}
    it_last = (last or {}).get("interchain_transfer") or {}
    s, d = _side(first, "call"), _side(last, "executed")
    if last is None:                                        # not past the hub yet
        d = {"chain": our_chain(it_first.get("destinationChain", "")),
             "chain_name": cut(it_first.get("destinationChain", ""), 40), "tx": ""}
    it = it_last or it_first
    amount_chain = d["chain"] if it_last else s["chain"]
    src_address = cut(it_first.get("sourceAddress") or "", TEXT_CAP)
    dst_address = cut(it.get("destinationAddress") or it_first.get("destinationAddress") or "", TEXT_CAP)
    return {"direction": direction, "state": _scan_state(last) if last else STATE_PENDING,
            "status": cut((last or first or {}).get("status") or "", 40),
            "message_id": cut((first or last or {}).get("message_id") or "", 100),
            "src_chain": s["chain"], "src_chain_name": s["chain_name"], "src_tx": s["tx"],
            "src_address": _address(src_address, s["chain"]) if s["chain"] else src_address,
            "dst_chain": d["chain"], "dst_chain_name": d["chain_name"], "dst_tx": d["tx"],
            "dst_address": _address(dst_address, d["chain"]) if d["chain"] else dst_address,
            "token": cut(it.get("symbol") or "", 40), "amount": _scan_amount(it, amount_chain)}


FINAL = (STATE_ARRIVED, STATE_FAILED)


def scan_unasked() -> int:
    return _scan["unasked"]


def scan_error() -> str:
    """The last Axelarscan failure of this command ("" if none)."""
    return _scan["error"]


def scan(chain: str, tx_hash: str):
    """(record or None, status) of Axelarscan's record for one leg's transaction
    (decisions 6, 7): stored first (final answers for good, pending and not found for an
    hour); else looked up, counted against the cap, and stored; a failure is not stored.
    status: found, notfound, offline, cap, failed."""
    from chainrecon import chains as _chains, store
    import time as _time
    stored = store.axelarscan_get(chain, tx_hash) if _chains.USE_STORE else None

    def answer(rec):
        return (None, "notfound") if rec.get("state") == "notfound" else (rec, "found")

    if stored is not None and (stored.get("state") in FINAL or _offline()
                               or _time.time() - (stored.get("fetched_at") or 0) < SCAN_TTL):
        return answer(stored)
    if _state.get("store_only"):
        return answer(stored) if stored is not None else (None, "unread")
    if _offline():
        return None, "offline"
    if _scan["asked"] >= _scan["cap"]:
        _scan["unasked"] += 1
        return answer(stored) if stored is not None else (None, "cap")
    _scan["asked"] += 1
    from chainrecon.fetchers import axelarscan
    try:
        rec = record_from(chain, tx_hash, axelarscan.search)
    except axelarscan.AxelarscanError as e:
        _scan["error"] = str(e)
        return answer(stored) if stored is not None else (None, "failed")
    if _chains.USE_STORE:
        try:
            store.axelarscan_put(chain, tx_hash, rec)
        except Exception:
            pass
    return (rec, "found") if rec else (None, "notfound")


# --- Axelarscan's record in the trace (decisions 5, 7)

SCAN_NOT_ASKED = {"offline": "offline, and not looked up before",
                  "cap": f"over this command's cap of {SCAN_CAP} Axelarscan lookups; running it again looks up the next ones",
                  "failed": "api.axelarscan.io could not be asked",
                  "unread": "not asked yet; Look up in the Transfers tab, or `chainrecon trace`, asks it"}


def _short(h: str) -> str:
    h = str(h or "")
    return h if len(h) <= 16 else f"{h[:8]}…{h[-6:]}"


def _same_address(a: str, b: str, chain: Optional[str]) -> bool:
    from chainrecon import chains as _chains
    if chain and _chains.is_evm(chain):
        return (a or "").lower() == (b or "").lower()
    return (a or "") == (b or "")


def _expected(leg: Dict) -> Optional[float]:
    """What the chain data says should arrive: an XRP Ledger payment less its fee, else
    the amount sent."""
    a, fee = leg.get("amount"), leg.get("fee")
    if not isinstance(a, (int, float)):
        return None
    if leg.get("chain") == "xrp" and isinstance(fee, (int, float)):
        return a - fee
    return a


def mismatch(leg: Dict, rec: Dict) -> List[str]:
    """Where Axelarscan names another receiver (or sender) or amount than the chain data."""
    out = []
    if leg.get("kind") == "out":
        if rec.get("dst_address") and leg.get("dst_address") and \
                not _same_address(rec["dst_address"], leg["dst_address"], leg.get("dst_chain")):
            out.append(f"receiver {rec['dst_address']} (the sender named {leg['dst_address']})")
        want = _expected(leg)
    elif leg.get("kind") == "in":
        if rec.get("src_address") and leg.get("src_address") and \
                not _same_address(rec["src_address"], leg["src_address"], leg.get("src_chain")):
            out.append(f"sender {rec['src_address']} (Axelar's message named {leg['src_address']})")
        want = leg.get("amount")
    else:
        want = leg.get("amount")
    got = rec.get("amount")
    if isinstance(got, (int, float)) and isinstance(want, (int, float)) and leg.get("token") == rec.get("token") \
            and abs(got - want) > max(1e-9, 1e-6 * abs(want)):
        out.append(f"amount {_num(got)} {rec.get('token')} (chain data: {_num(want)})")
    return out


def scan_text(leg: Dict, rec: Optional[Dict], status: str) -> str:
    """One line for one leg's Axelarscan record."""
    if rec is None:
        if status == "notfound":
            return "Axelarscan: not found on Axelarscan (not a sign that it did not arrive)"
        return f"Axelarscan: not looked up — {SCAN_NOT_ASKED.get(status, status)}"
    tok = rec.get("token") or leg.get("token") or ""
    money = f", {_num(rec['amount'])} {tok}" if isinstance(rec.get("amount"), (int, float)) else ""
    if leg.get("kind") in ("in", "payout"):
        where = chain_name(rec.get("src_chain"), rec.get("src_chain_name", ""))
        text = (f"Axelarscan: sent by {rec.get('src_address') or '?'} on {where} in "
                f"{_short(rec.get('src_tx')) or '?'}{money}")
    elif rec.get("state") == STATE_ARRIVED:
        where = chain_name(rec.get("dst_chain"), rec.get("dst_chain_name", ""))
        text = f"Axelarscan: arrived on {where} in {_short(rec.get('dst_tx')) or '?'}{money}"
    elif rec.get("state") == STATE_FAILED:
        text = f"Axelarscan: failed (status {rec.get('status') or '?'})"
    else:
        text = f"Axelarscan: still on its way (status {rec.get('status') or '?'})"
    diff = mismatch(leg, rec)
    if diff:
        text += " — differs from chain data: " + "; ".join(diff) + "; the trace keeps the chain data"
    return text


def scan_group(g: Dict, chain: str):
    """(lines, extra follow commands, summary) of Axelarscan's record for a leg or a group
    of legs, looked up newest first (the hashes come newest first)."""
    hashes = [h for h in g.get("hashes") or [g.get("tx_hash", "")] if h]
    looked = [(h,) + tuple(scan(chain, h)) for h in hashes]
    follow: List[str] = []
    if len(looked) == 1:
        h, rec, status = looked[0]
        lines = [scan_text(g, rec, status)]
        if rec and g.get("kind") == "payout" and valid_on(rec.get("src_address", ""), rec.get("src_chain")):
            follow.append(f"chainrecon trace {rec['src_address']} --chain {rec['src_chain']} --direction in")
        summary = {"state": (rec or {}).get("state") or status, "record": rec or {}}
    else:
        n = len(looked)
        count: Dict[str, int] = {}
        differ = 0
        for _h, rec, status in looked:
            key = rec.get("state") if rec else status
            count[key] = count.get(key, 0) + 1
            differ += bool(rec and mismatch(dict(g, amount=None, fee=None), rec))    # per leg: names only
        words = {STATE_ARRIVED: "arrived", STATE_FAILED: "failed", STATE_PENDING: "on its way",
                 "notfound": "not found", "offline": "not looked up (offline)",
                 "cap": f"not looked up (cap of {SCAN_CAP}; a new run looks up the next ones)",
                 "failed": "not looked up (api.axelarscan.io could not be asked)",
                 "unread": "not asked yet (Look up in the Transfers tab)"}
        parts = [f"{count[k]} {words[k]}" for k in words if count.get(k)]
        asked = n - sum(count.get(k, 0) for k in ("offline", "cap", "failed", "unread"))
        arrived = [r for _h, r, _s in looked if r and r.get("state") == STATE_ARRIVED]
        toks = {r.get("token") for r in arrived}
        if arrived and len(toks) == 1 and all(isinstance(r.get("amount"), (int, float)) for r in arrived):
            parts[0] += f" ({_num(sum(r['amount'] for r in arrived))} {toks.pop()})" \
                if parts and parts[0].endswith("arrived") else ""
        senders = {(r.get("src_chain"), r.get("src_address")) for _h, r, _s in looked if r}
        named = ""
        if g.get("kind") in ("in", "payout") and senders:
            shown = sorted(senders, key=str)[:3]
            named = "; sent by " + ", ".join(f"{a or '?'} on {chain_name(c, '')}" for c, a in shown) + \
                (f" and {len(senders) - 3} more" if len(senders) > 3 else "")
        lines = [f"Axelarscan: {asked} of {n} looked up — " + ", ".join(parts) + named
                 + (f"; {differ} name another address than the chain data" if differ else "")]
        if g.get("kind") == "payout":
            for c, a in sorted(senders, key=str):
                if valid_on(a or "", c):
                    follow.append(f"chainrecon trace {a} --chain {c} --direction in")
        summary = {"counts": count, "of": n}
    return lines, follow, summary


# ---------------------------------------------------------------- legs on the web page
# (add-axelar-step-trace). The step listing shows what the store already holds and
# never reads (decision 2); `/api/axelar` looks one transaction up on request. Both go
# through `row_info`, so the two cannot drift.

ROW_FOUND, ROW_NONE, ROW_UNREAD = "found", "none", "unread"


def follow_entries(leg: Dict, rec: Optional[Dict] = None) -> List[Dict]:
    """Where to continue on the other side, as data: the address chain data names (as
    `follow_command`), and for an XRP Ledger payout the sender Axelarscan names. Only
    addresses valid on a chain ChainRecon reads."""
    out: List[Dict] = []
    kind = leg.get("kind")
    if kind == "out" and valid_on(leg.get("dst_address", ""), leg.get("dst_chain")):
        out.append({"chain": leg["dst_chain"], "address": leg["dst_address"], "direction": "out",
                    "source": SOURCE})
    elif kind == "in" and valid_on(leg.get("src_address", ""), leg.get("src_chain")):
        out.append({"chain": leg["src_chain"], "address": leg["src_address"], "direction": "in",
                    "source": SOURCE_PAYLOAD})
    elif kind == "payout" and rec and valid_on(rec.get("src_address", ""), rec.get("src_chain")):
        out.append({"chain": rec["src_chain"], "address": rec["src_address"], "direction": "in",
                    "source": SCAN_SOURCE})
    return out


def _stored_leg(chain: str, tx_hash: str, address: str):
    """(leg or None, status) from what this process noted or the store holds; no read."""
    from chainrecon import chains as _chains, store
    me = _key(address, chain)
    if (chain, tx_hash, me) in _noted:
        leg = _noted[(chain, tx_hash, me)]
        return (leg, "found") if leg else (None, "none")
    if _chains.USE_STORE:
        got = store.axelar_get(chain, tx_hash, me)
        if got is not None:
            return (None, "none") if got.get("kind") == "none" else (got, "found")
    return None, "unread"


def _stored_scan(chain: str, tx_hash: str):
    """(record or None, status) of a stored Axelarscan answer; no request."""
    from chainrecon import chains as _chains, store
    rec = store.axelarscan_get(chain, tx_hash) if _chains.USE_STORE else None
    if rec is None:
        return None, "unread"
    return (None, "notfound") if rec.get("state") == "notfound" else (rec, "found")


def row_info(chain: str, address: str, tx_hash: str, lookup: bool = False) -> Dict:
    """The `axelar` field of one listed row (decision 1): `state` (found, none, unread),
    the leg line, Axelarscan's line, `scan_state` (found, notfound, unread, offline, cap,
    failed) and `follow` entries. `lookup` reads the transaction and asks Axelarscan as
    `trace` does (stored, capped); without it only the store is used."""
    if lookup:
        leg, status = leg_for(chain, tx_hash, address)
    else:
        leg, status = _stored_leg(chain, tx_hash, address)
    out: Dict = {"tx": tx_hash, "state": ROW_FOUND if leg else ROW_NONE if status == "none" else ROW_UNREAD,
                 "leg": "", "scan": "", "scan_state": "", "follow": [], "reason": ""}
    if not leg:
        if status not in ("none", "unread"):
            out["reason"] = NOT_LOOKED_UP.get(status, status)
        return out
    leg = dict(leg, tx_hash=leg.get("tx_hash") or tx_hash)
    out["leg"] = leg_text(leg)
    if leg.get("kind") in ("out", "in", "payout"):
        rec, sstatus = scan(chain, tx_hash) if lookup else _stored_scan(chain, tx_hash)
        out["scan_state"] = sstatus
        if sstatus != "unread":
            out["scan"] = scan_text(leg, rec, sstatus)
        out["follow"] = follow_entries(leg, rec)
    return out


def _command_entry(cmd: str, source: str) -> Dict:
    """`chainrecon trace <address> --chain <chain> [--direction in]` as a follow entry. The
    commands are built here from addresses `valid_on` their chain, so they split cleanly."""
    parts = cmd.split()
    return {"chain": parts[4], "address": parts[2], "direction": "in" if "--direction" in parts else "out",
            "source": source}


def edge_lines(address: str, to: str, chain: str, asset=None, direction: str = "out",
               symbol: str = "") -> Optional[Dict]:
    """What `trace` prints under an edge into (out) or from (in) an Axelar address, as
    data (add-axelar-step-trace decision 6), so the CLI tree and the page's arrows say the
    same: per group of legs its line, Axelarscan's lines, follow commands and entries, and
    the finding; per status of legs not looked up its line and finding. None when `to`
    is no Axelar address or the edge holds no transaction."""
    hashes = edge_hashes(address, to, chain, asset, direction)
    if not hashes:
        return None
    legs, missed = [], {}
    for h in hashes:
        leg, status = leg_for(chain, h, address)
        if leg:
            legs.append(dict(leg, tx_hash=leg.get("tx_hash") or h))
        elif status != "none":
            missed.setdefault(status, []).append(h)
    groups = []
    for g in group(legs):
        scan_lines, scan_follow, scan_summary = scan_group(g, chain)       # add-axelarscan-legs
        cmds = [c for c in [follow_command(g)] + scan_follow if c]
        own = follow_command(g)
        entries_ = [_command_entry(c, SOURCE_PAYLOAD if g.get("kind") == "in" else SOURCE if c == own else SCAN_SOURCE)
                    for c in dict.fromkeys(cmds)]
        f = finding(address, chain, g["hashes"][0], direction, g, "found", symbol)
        f["lines"] = f["lines"] + scan_lines
        f["follow"] = list(dict.fromkeys(f["follow"] + scan_follow))
        f["axelarscan"] = scan_summary
        if scan_follow and not f["follow"][:1] == [follow_command(g)]:
            f["axelarscan_source"] = SCAN_SOURCE
        groups.append({"leg": leg_text(g), "scan_lines": scan_lines, "commands": cmds, "follow": entries_,
                       "finding": f})
    not_read = [{"line": not_looked_up_text(status, hs[0], len(hs)),
                 "finding": finding(address, chain, hs[0], direction, None, status, symbol)}
                for status, hs in missed.items()]
    return {"groups": groups, "missed": not_read}
