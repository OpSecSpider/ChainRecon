"""Refresh the THORChain router list — a maintainer tool (add-thorchain-swaps decision 2).

On EVM chains a THORChain deposit is a call to the router contract, which emits
an event carrying the swap memo. ChainRecon recognises deposits and payouts by
the router's address, so it ships the list of routers in
`src/chainrecon/labels/thorchain_routers.json`.

THORNode's `inbound_addresses` names only the current router, and the public
gateway keeps no archive state (`?height=` answers "no commit info found"), so
earlier routers are found from THORChain's own record of deposits instead:

  1. Midgard swaps are sampled at THORChain heights from today back to the start
     (`nextPageToken` = height × 10^10 reads the actions before that height);
  2. for an inbound leg on the chain (`ETH.`, `BSC.`, `BASE.`) its transaction
     receipt is read from a public RPC;
  3. the router is the contract whose log data holds that swap's memo.

Only Midgard's sampled transaction hashes are sent to the RPC; no address under
investigation is involved.

    python tools/refresh_thorchain_routers.py            # show the list found
    python tools/refresh_thorchain_routers.py --write    # and write the file

Review the diff and run selftest.py before committing.
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "chainrecon" / "labels" / "thorchain_routers.json"

MIDGARD = "https://gateway.liquify.com/chain/thorchain_midgard/v2"
THORNODE = "https://gateway.liquify.com/chain/thorchain_api/thorchain"
CHAINS = {   # THORChain name -> (ChainRecon chain, Midgard pool filter, public RPC)
    "ETH": ("eth", "ETH.ETH", "https://ethereum-rpc.publicnode.com"),
    "BSC": ("bsc", "BSC.BNB", "https://bsc-dataseed.bnbchain.org"),
    "BASE": ("base", "BASE.ETH", "https://mainnet.base.org"),
}
STEP = 750_000           # THORChain blocks between samples (~6 weeks)
PER_SAMPLE = 2           # deposits checked per sample
PAUSE = 0.6
TIMEOUT = 40


def _get(url: str, **params):
    for attempt in range(4):
        r = requests.get(url, params=params or None, timeout=TIMEOUT)
        if r.status_code in (429, 502, 503):
            time.sleep(2 ** attempt * 2)
            continue
        r.raise_for_status()
        time.sleep(PAUSE)
        return r.json()
    r.raise_for_status()


def _rpc(url: str, method: str, params: list):
    for attempt in range(4):
        r = requests.post(url, json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                          timeout=40)
        if r.status_code in (429, 502, 503):
            time.sleep(2 ** attempt * 2)
            continue
        r.raise_for_status()
        time.sleep(0.25)
        return r.json().get("result")
    r.raise_for_status()


def latest_height() -> int:
    return int(_get(f"{MIDGARD}/health")["lastAggregated"]["height"])


def current_routers() -> Dict[str, str]:
    out = {}
    for x in _get(f"{THORNODE}/inbound_addresses"):
        if x.get("chain") in CHAINS and x.get("router"):
            out[x["chain"]] = x["router"].lower()
    return out


def deposits(pool: str, chain: str, height: int) -> List[dict]:
    """Inbound legs on `chain` of swaps before `height`: [{txid, memo, date}]."""
    d = _get(f"{MIDGARD}/actions", type="swap", asset=pool, limit=50,
             nextPageToken=str(height * 10 ** 10))
    out = []
    for a in d.get("actions") or []:
        memo = ((a.get("metadata") or {}).get("swap") or {}).get("memo") or ""
        for leg in a.get("in") or []:
            coins = leg.get("coins") or [{}]
            if (coins[0].get("asset") or "").startswith(chain + ".") and leg.get("txID") and memo:
                out.append({"txid": "0x" + leg["txID"].lower(), "memo": memo,
                            "date": dt.datetime.fromtimestamp(int(a["date"]) / 1e9, dt.timezone.utc).date().isoformat()})
    return out


def router_of(rpc: str, txid: str, memo: str) -> Optional[str]:
    """The contract whose log data holds `memo` in the transaction's receipt."""
    rec = _rpc(rpc, "eth_getTransactionReceipt", [txid])
    if not rec:
        return None
    needle = memo.encode("utf-8")[:24].hex()
    for log in rec.get("logs") or []:
        if needle and needle in (log.get("data") or "").lower():
            return (log.get("address") or "").lower()
    return None


ONLY: List[str] = []


def collect(start: int, stop: int) -> List[dict]:
    found: Dict[tuple, dict] = {}
    cur = current_routers()
    for tc, (chain, pool, rpc) in CHAINS.items():
        if ONLY and tc not in ONLY:
            continue
        for h in range(start, stop, -STEP):
            try:
                legs = deposits(pool, tc, h)[:PER_SAMPLE]
            except requests.RequestException as e:
                print(f"  {tc} @{h}: Midgard failed ({e.__class__.__name__})", file=sys.stderr)
                continue
            for leg in legs:
                try:
                    r = router_of(rpc, leg["txid"], leg["memo"])
                except requests.RequestException:
                    r = None
                if not r:
                    continue
                e = found.setdefault((chain, r), {"chain": chain, "address": r, "first_seen": leg["date"],
                                                  "last_seen": leg["date"], "deposits_checked": 0})
                e["first_seen"] = min(e["first_seen"], leg["date"])
                e["last_seen"] = max(e["last_seen"], leg["date"])
                e["deposits_checked"] += 1
            print(f"  {tc} @{h}: {len(legs)} deposits, routers so far "
                  f"{sorted({a for (c, a) in found if c == chain})}", file=sys.stderr)
        if tc in cur:
            e = found.setdefault((chain, cur[tc]), {"chain": chain, "address": cur[tc], "first_seen": "",
                                                    "last_seen": "", "deposits_checked": 0})
            e["current"] = True
    return sorted(found.values(), key=lambda e: (e["chain"], e["first_seen"] or "9999"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help=f"write {OUT.relative_to(ROOT)}")
    ap.add_argument("--from-height", type=int, default=None, help="newest THORChain height to sample")
    ap.add_argument("--to-height", type=int, default=2_000_000, help="oldest THORChain height to sample")
    ap.add_argument("--chain", action="append", default=[], choices=sorted(CHAINS),
                    help="sample only this THORChain chain (repeatable)")
    ap.add_argument("--timeout", type=int, default=40, help="seconds per Midgard request")
    args = ap.parse_args(argv)
    global TIMEOUT
    ONLY[:] = args.chain
    TIMEOUT = args.timeout
    start = args.from_height or latest_height()
    routers = collect(start, args.to_height)
    today = dt.date.today().isoformat()
    doc = {
        "source": ("THORChain routers: the current one from THORNode inbound_addresses "
                   f"({THORNODE}/inbound_addresses), earlier ones from the contracts that emitted the "
                   f"memo of deposits recorded by Midgard ({MIDGARD}/actions), sampled every {STEP:,} "
                   f"THORChain blocks between heights {args.to_height:,} and {start:,}, receipts read "
                   "from the chains' public RPCs (" + ", ".join(sorted({v[2].split('//')[1] for v in CHAINS.values()}))
                   + ")"),
        "fetched": today,
        "routers": routers,
    }
    print(json.dumps(doc, indent=2))
    if args.write:
        OUT.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        print(f"written {OUT.relative_to(ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
