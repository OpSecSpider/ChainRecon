"""Refresh the offline CoinJoin fixtures from mempool.space (run by hand only).

    python3 tools/refresh_coinjoin_fixtures.py               # every txid in the index
    python3 tools/refresh_coinjoin_fixtures.py --add whirlpool <txid> [<txid> ...]
    python3 tools/refresh_coinjoin_fixtures.py --add not-wasabi2 <txid> ...
    python3 tools/refresh_coinjoin_fixtures.py --false-lists <commit>   # rebuild coinjoin_false.json

`tools/fixtures/coinjoin/index.json` lists what each fixture is meant to be:
`{"<txid>": {"expect": "whirlpool" | "wasabi1" | "wasabi2" | "equal-output" |
"not-<protocol>", "source": "..."}}`. Each transaction is stored as
`<txid>.json` in Esplora's shape (`GET /api/tx/<txid>`), trimmed to the fields
`coinjoin.detect` reads. selftest reads these files; it never touches the
network. Only transaction ids are sent to mempool.space, which ChainRecon
already uses for Bitcoin.

`not-<protocol>` entries come from crocs-muni/coinjoin-analysis
`data/<protocol>/false_cjtxs.json` (MIT; see licenses-third-party): rounds the
Dumplings rules misdetected as that protocol.
"""
import argparse
import json
import sys
import time
from pathlib import Path

import requests

BASE = "https://mempool.space/api"
DIR = Path(__file__).resolve().parent / "fixtures" / "coinjoin"
INDEX = DIR / "index.json"
FALSE_JSON = Path(__file__).resolve().parents[1] / "src" / "chainrecon" / "coinjoin_false.json"
CROCS = "https://raw.githubusercontent.com/crocs-muni/coinjoin-analysis/{commit}/data/{path}"
CROCS_LISTS = {  # file in crocs-muni data/ -> ChainRecon protocol
    "wasabi1/false_cjtxs.json": "wasabi1",
    "wasabi1/false_cjtxs__ww1_other_2018.json": "wasabi1",
    "wasabi2/false_cjtxs.json": "wasabi2",
    "whirlpool/false_cjtxs.json": "whirlpool",
    "joinmarket/false_cjtxs.json": "equal-output",
}
PREFIX = 16
KEEP_OUT = ("scriptpubkey", "scriptpubkey_type", "scriptpubkey_address", "value")


def trim(tx: dict) -> dict:
    """Only what detection reads; witnesses and scripts-sigs make files large."""
    return {
        "txid": tx["txid"],
        "status": {k: tx.get("status", {}).get(k) for k in ("confirmed", "block_height", "block_time")},
        "vin": [{"is_coinbase": bool(v.get("is_coinbase")),
                 "prevout": {k: (v.get("prevout") or {}).get(k) for k in KEEP_OUT} if v.get("prevout") else None}
                for v in tx.get("vin") or []],
        "vout": [{k: o.get(k) for k in KEEP_OUT} for o in tx.get("vout") or []],
    }


def fetch(txid: str) -> dict:
    r = requests.get(f"{BASE}/tx/{txid}", timeout=30, headers={"User-Agent": "chainrecon-fixtures"})
    r.raise_for_status()
    return trim(r.json())


def false_lists(commit: str) -> None:
    """Rebuild src/chainrecon/coinjoin_false.json from crocs-muni at `commit` (MIT)."""
    out = {"source": f"crocs-muni/coinjoin-analysis data/<protocol>/false_cjtxs.json "
                     f"(+ wasabi1/false_cjtxs__ww1_other_2018.json), commit {commit[:12]}, MIT",
           "prefix_hex": PREFIX}
    sets = {p: set() for p in ("wasabi1", "wasabi2", "whirlpool", "equal-output")}
    for path, proto in CROCS_LISTS.items():
        r = requests.get(CROCS.format(commit=commit, path=path), timeout=60)
        r.raise_for_status()
        d = r.json()
        ids = [x for v in d.values() for x in v] if isinstance(d, dict) else list(d)
        sets[proto] |= {x[:PREFIX].lower() for x in ids}
    for p, s in sets.items():
        out[p] = sorted(s)
        print(f"  {p}: {len(s)} ids")
    FALSE_JSON.write_text(json.dumps(out, indent=0) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--add", nargs="+", metavar=("EXPECT", "TXID"),
                    help="expected protocol (or not-<protocol>) followed by txids to add")
    ap.add_argument("--source", default="", help="where the txids come from (kept in the index)")
    ap.add_argument("--false-lists", metavar="COMMIT",
                    help="rebuild coinjoin_false.json from crocs-muni at this commit, then stop")
    a = ap.parse_args(argv)
    if a.false_lists:
        false_lists(a.false_lists)
        return 0
    DIR.mkdir(parents=True, exist_ok=True)
    index = json.loads(INDEX.read_text(encoding="utf-8")) if INDEX.exists() else {}
    if a.add:
        expect, txids = a.add[0], a.add[1:]
        for t in txids:
            index[t] = {"expect": expect, "source": a.source}
    for txid in sorted(index):
        try:
            tx = fetch(txid)
        except requests.RequestException as e:
            print(f"  {txid}: {e}", file=sys.stderr)
            continue
        (DIR / f"{txid}.json").write_text(json.dumps(tx, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"  {txid}: {index[txid]['expect']}, {len(tx['vin'])} in / {len(tx['vout'])} out")
        time.sleep(0.5)
    INDEX.write_text(json.dumps(index, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
