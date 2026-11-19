"""Where a Bitcoin trail ends on-chain (spec trace-dead-ends).

Some addresses are not wallets that pass money on but doors out of the
chain: a Lightning channel (payments inside it are off-chain) and the lock of
a BTC→Monero atomic swap (the other side of the trade is on Monero). The
trace cannot follow funds past them, so ChainRecon recognises them and stops
there, as a heuristic (`heuristics.METHODS["lightning-channel"]`,
`["xmr-atomic-swap"]`), never as a label or a risk score.

`detect(address, txs)` is a pure function over the address's history in
Esplora's shape (mempool.space `/address/<a>/txs`): per input
`prevout.{scriptpubkey_address, scriptpubkey_type}`, `inner_witnessscript_asm`
and `sequence`; per transaction `txid`, `locktime` and `vout[]`. It looks for
an input that spends `address` as P2WSH and reads the witness script it
reveals (design.md decision 1):

  * Lightning channel — BOLT 3 "Funding Transaction Output"
    (github.com/lightning/bolts, 03-transactions.md): the funding output is
    P2WSH of `2 <pubkey1> <pubkey2> 2 OP_CHECKMULTISIG`, where pubkey1 is the
    lexicographically lesser of the two compressed keys. A spend in a
    commitment transaction (BOLT 3 "Commitment Transaction": locktime upper
    8 bits 0x20, input sequence upper 8 bits 0x80, the obscured commitment
    number in the lower bits) is a force close → confidence `high`. Any other
    spend is a cooperative close, but a BIP67 2-of-2 multisig wallet looks the
    same → `medium`.
  * Monero atomic swap — eigenwallet/core `swap-core/src/bitcoin.rs`
    (`MINISCRIPT_TEMPLATE = "c:and_v(v:pk(A),pk_k(B))"`, wrapped in `Wsh`; the
    same template since comit-network/xmr-btc-swap). It compiles to
    `<A> OP_CHECKSIGVERIFY <B> OP_CHECKSIG`. Other two-key protocols may use
    the same miniscript, and a cancelled swap spends the same lock →
    confidence `medium`.

Unspent channels are not visible here; `bitcoin.lightning_channels` asks
mempool.space's Lightning index for those (design.md decision 2).
"""
from typing import Dict, List, Optional

LIGHTNING = "lightning-channel"
XMR_SWAP = "xmr-atomic-swap"

P2WSH = "v0_p2wsh"

# BOLT 3 commitment transaction markers (upper 8 bits)
COMMITMENT_LOCKTIME_TAG = 0x20
COMMITMENT_SEQUENCE_TAG = 0x80

# terminal wording (design.md decision 5) — ChainRecon's own text only
TITLES = {LIGHTNING: "Lightning channel", XMR_SWAP: "Monero atomic swap"}
REASONS = {LIGHTNING: "payments inside the channel are off-chain; trail ends here",
           XMR_SWAP: "the other side of the trade is on Monero; trail ends here"}

_RANK = {"high": 2, "medium": 1}


def _key(tok: str) -> Optional[str]:
    """A 33-byte compressed public key in hex, lower-cased, or None."""
    t = (tok or "").lower()
    if len(t) == 66 and t[:2] in ("02", "03") and all(c in "0123456789abcdef" for c in t):
        return t
    return None


def script_method(asm: str) -> Optional[str]:
    """Which dead-end script an `inner_witnessscript_asm` is, if any."""
    tok = (asm or "").split()
    if (len(tok) == 7 and tok[0] == "OP_PUSHNUM_2" and tok[1] == "OP_PUSHBYTES_33"
            and tok[3] == "OP_PUSHBYTES_33" and tok[5] == "OP_PUSHNUM_2" and tok[6] == "OP_CHECKMULTISIG"):
        k1, k2 = _key(tok[2]), _key(tok[4])
        # BOLT 3 sorts the funding keys; byte order equals lower-case hex order
        if k1 and k2 and k1 < k2:
            return LIGHTNING
        return None
    if (len(tok) == 6 and tok[0] == "OP_PUSHBYTES_33" and tok[2] == "OP_CHECKSIGVERIFY"
            and tok[3] == "OP_PUSHBYTES_33" and tok[5] == "OP_CHECKSIG"):
        if _key(tok[1]) and _key(tok[4]):
            return XMR_SWAP
    return None


def _is_commitment(tx: dict, vin: dict) -> bool:
    lt, seq = tx.get("locktime"), vin.get("sequence")
    if not isinstance(lt, int) or not isinstance(seq, int):
        return False
    return (lt >> 24) == COMMITMENT_LOCKTIME_TAG and (seq >> 24) == COMMITMENT_SEQUENCE_TAG


def _uniq(xs: List[str]) -> List[str]:
    return list(dict.fromkeys(x for x in xs if x))


def funding_txids(address: str, txs) -> List[str]:
    """Transactions in `txs` with an output paying `address`."""
    return _uniq([tx.get("txid") for tx in txs or []
                  if any((o or {}).get("scriptpubkey_address") == address for o in tx.get("vout") or [])])


def detect(address: str, txs) -> Optional[Dict]:
    """Classify `address` from its history, or None.

    Returns {"method", "confidence", "funding_txids", "closing_txids"}; with
    several spends of a reused address the strongest match wins.
    """
    best = None
    closing: Dict[str, List[str]] = {}
    for tx in txs or []:
        for vin in tx.get("vin") or []:
            prev = vin.get("prevout") or {}
            if prev.get("scriptpubkey_address") != address or prev.get("scriptpubkey_type") != P2WSH:
                continue
            method = script_method(vin.get("inner_witnessscript_asm") or "")
            if not method:
                continue
            closing.setdefault(method, []).append(tx.get("txid"))
            conf = "high" if method == LIGHTNING and _is_commitment(tx, vin) else "medium"
            # a channel match outranks a swap one at equal confidence (stricter script)
            score = (_RANK[conf], method == LIGHTNING)
            if best is None or score > best[0]:
                best = (score, method, conf)
    if best is None:
        return None
    _, method, conf = best
    return {"method": method, "confidence": conf,
            "funding_txids": funding_txids(address, txs), "closing_txids": _uniq(closing[method])}


def line(method: str, confidence: str) -> str:
    """Terminal step text: 'Lightning channel (confidence high) — … [heuristic: lightning-channel]'."""
    return f"{TITLES[method]} (confidence {confidence}) — {REASONS[method]} [heuristic: {method}]"


def of(address: str, chain: str, direction: str = "out") -> Optional[Dict]:
    """The dead-end mark of `address` as the trace sees it, or None.

    Read from the address's own transfer rows (`chains.transfers`, the same
    rows the trace reads next for flows, so no extra request online and the
    stored marks offline; design.md decisions 3, 6). Bitcoin only. Returns
    {method, confidence, funding_txids, closing_txids, value}: funding are the
    rows into the address, closing the rows out of it; `value` is what reached
    it (direction out) or left it (direction in).
    """
    if chain != "btc":
        return None
    from chainrecon import chains
    rows = chains.transfers(address, chain)
    mark = next((r for r in rows if r.get("deadend") in TITLES), None)
    if mark is None:
        return None
    me = chains.norm_addr(address, chain)
    into = [r for r in rows if r.get("to") == me]
    out_of = [r for r in rows if r.get("from") == me]
    near = into if direction == "out" else out_of
    return {"method": mark["deadend"], "confidence": mark.get("deadend_confidence") or "medium",
            "funding_txids": _uniq([r.get("hash") for r in into]),
            "closing_txids": _uniq([r.get("hash") for r in out_of]),
            "value": round(sum(r.get("value") or 0 for r in near), 8)}
