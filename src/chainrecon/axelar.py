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


def reset(cap: Optional[int] = None) -> None:
    """Start a new command: reads counted from zero."""
    _state.update(asked=0, unasked=0, cap=DEFAULT_CAP if cap is None else max(0, int(cap)))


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


def _address(text: str, chain: Optional[str]) -> str:
    """An address named in a memo or message, in its chain's spelling: an EVM address
    without 0x gets it. Untrusted: cut."""
    t = cut(text).strip()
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
                "token": "XRP" if xrp else f"token id {t['token_id'][:18]}…",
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
                "token": "XRP" if xrp else f"token id {e['token_id'][:18]}…",
                "amount": _amount(e["units"], e["token_id"]) if xrp else e["units"], "fee": None}
    return {"chain": chain, "tx_hash": h, "kind": "call", "src_chain": chain, "src_address": me,
            "dst_chain": None, "dst_address": "", "token": "", "amount": None, "fee": None}


def method_of(leg: Dict) -> str:
    if leg.get("kind") == "in":
        return METHOD_PAYLOAD
    return METHOD_MEMO if leg.get("chain") == "xrp" else METHOD_CALLDATA
