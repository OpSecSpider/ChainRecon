"""Refresh the offline dead-end fixtures from mempool.space (run by hand only).

    python3 tools/refresh_deadend_fixtures.py                 # every case in the index
    python3 tools/refresh_deadend_fixtures.py --add <case> <expect> <confidence|-> <address> <txid> [<txid> ...] \
        --source "..."

`tools/fixtures/deadend/index.json` lists the cases of design.md decision 7:
`{"<case>": {"address": "...", "expect": "lightning-channel" | "xmr-atomic-swap" | null,
"confidence": "high" | "medium" | null, "txids": [...], "source": "...", "synthetic": bool}}`.
`deadend.detect(address, txs)` is run over the case's transactions (the
address's history: funding and spending transaction). Each transaction is
stored as `<txid>.json` in Esplora's shape (`GET /api/tx/<txid>`), trimmed to
the fields `deadend.detect` reads. selftest reads these files; it never
touches the network. Only transaction ids are sent to mempool.space, which
ChainRecon already uses for Bitcoin.

No BTC→XMR swap transaction could be confirmed from a public source, so the
`xmr-swap` case is synthetic: built here from the eigenwallet lock template
`c:and_v(v:pk(A),pk_k(B))` (`<A> OP_CHECKSIGVERIFY <B> OP_CHECKSIG`) with the
secp256k1 points G and 2G as keys, and never fetched.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import requests

BASE = "https://mempool.space/api"
DIR = Path(__file__).resolve().parent / "fixtures" / "deadend"
INDEX = DIR / "index.json"
KEEP_OUT = ("scriptpubkey_type", "scriptpubkey_address", "value")

# synthetic swap lock (design.md decision 7)
G1 = "0279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798"
G2 = "02c6047f9441ed7d6d3045406e95c07cd85c778e4b8cef3ca7abac09b95c709ee5"
SWAP_ADDR = "synthetic-xmr-swap-lock"
SWAP_FUND, SWAP_SPEND = "5a" * 32, "5b" * 32


def trim(tx: dict) -> dict:
    """Only what detection reads; witnesses and script-sigs make files large."""
    return {
        "txid": tx["txid"],
        "locktime": tx.get("locktime"),
        "status": {k: (tx.get("status") or {}).get(k) for k in ("confirmed", "block_height", "block_time")},
        "vin": [{"txid": v.get("txid"), "vout": v.get("vout"), "sequence": v.get("sequence"),
                 "inner_witnessscript_asm": v.get("inner_witnessscript_asm"),
                 "prevout": {k: (v.get("prevout") or {}).get(k) for k in KEEP_OUT} if v.get("prevout") else None}
                for v in tx.get("vin") or []],
        "vout": [{k: o.get(k) for k in KEEP_OUT} for o in tx.get("vout") or []],
    }


def synthetic_swap() -> list:
    """Funding and redeem transaction of a swap lock, from the template."""
    out = {"scriptpubkey_address": SWAP_ADDR, "scriptpubkey_type": "v0_p2wsh", "value": 2_500_000}
    fund = {"txid": SWAP_FUND, "locktime": 0, "status": {"confirmed": False, "block_height": None, "block_time": None},
            "vin": [], "vout": [out]}
    spend = {"txid": SWAP_SPEND, "locktime": 0, "status": fund["status"],
             "vin": [{"txid": SWAP_FUND, "vout": 0, "sequence": 0xFFFFFFFF, "prevout": out,
                      "inner_witnessscript_asm": f"OP_PUSHBYTES_33 {G1} OP_CHECKSIGVERIFY OP_PUSHBYTES_33 {G2} OP_CHECKSIG"}],
             "vout": [{"scriptpubkey_address": "synthetic-swap-redeem", "scriptpubkey_type": "v0_p2wpkh",
                       "value": 2_499_000}]}
    return [fund, spend]


def fetch(txid: str) -> dict:
    r = requests.get(f"{BASE}/tx/{txid}", timeout=30, headers={"User-Agent": "chainrecon-fixtures"})
    r.raise_for_status()
    return trim(r.json())


def write(tx: dict) -> None:
    (DIR / f"{tx['txid']}.json").write_text(json.dumps(tx, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--add", nargs="+", metavar="ARG",
                    help="case, expected method (or 'none'), confidence (or '-'), address, txids")
    ap.add_argument("--source", default="", help="where the txids come from (kept in the index)")
    a = ap.parse_args(argv)
    DIR.mkdir(parents=True, exist_ok=True)
    index = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}
    if a.add:
        if len(a.add) < 5:
            ap.error("--add needs case, expect, confidence, address and at least one txid")
        case, expect, conf, address, txids = a.add[0], a.add[1], a.add[2], a.add[3], a.add[4:]
        index[case] = {"address": address, "expect": None if expect == "none" else expect,
                       "confidence": None if conf == "-" else conf, "txids": txids,
                       "source": a.source, "synthetic": False}
    swap = synthetic_swap()
    index["xmr-swap"] = {"address": SWAP_ADDR, "expect": "xmr-atomic-swap", "confidence": "medium",
                         "txids": [t["txid"] for t in swap], "synthetic": True,
                         "source": "synthetic from eigenwallet/core swap-core/src/bitcoin.rs MINISCRIPT_TEMPLATE "
                                   "c:and_v(v:pk(A),pk_k(B)); no public swap txid confirmed"}
    for tx in swap:
        write(tx)
    for case in sorted(index):
        if index[case].get("synthetic"):
            continue
        for txid in index[case]["txids"]:
            try:
                tx = fetch(txid)
            except requests.RequestException as e:
                print(f"  {case} {txid}: {e}", file=sys.stderr)
                continue
            write(tx)
            print(f"  {case} {txid}: {len(tx['vin'])} in / {len(tx['vout'])} out")
            time.sleep(0.5)
    INDEX.write_text(json.dumps(index, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
