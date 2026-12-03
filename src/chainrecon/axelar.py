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
