"""Refresh the THORChain vault list on Tron and Solana — a maintainer tool
(add-thorchain-tron-solana decision 4).

On Tron and Solana a THORChain transaction is told by its memo. One case has no
memo in what ChainRecon reads: a USDT payout on Tron reaches the receiver only as
a TRC-20 transfer row. ChainRecon asks TronGrid for the memo of such a row only
when its sender is a THORChain vault, so it ships the vaults in
`src/chainrecon/labels/thorchain_vaults.json` (also used for the label
"THORChain: Vault").

THORNode's `vaults/asgard` lists only the vaults alive now (active and
inactive), so retired vaults are found from THORChain's own record instead:

  1. Midgard swaps paying out on TRON or SOL are sampled at THORChain heights
     from today back (`nextPageToken` = height × 10^10 reads the actions before
     that height) until no payout is left;
  2. the payout transaction is read on its chain (TronGrid `gettransactionbyid`,
     Solana RPC `getTransaction`);
  3. its sender is a vault when the transaction's memo is `OUT:` or `REFUND:`.

Only Midgard's sampled payout hashes are sent to TronGrid and the Solana RPC; no
address under investigation is involved.

    python tools/refresh_thorchain_vaults.py            # show the list found
    python tools/refresh_thorchain_vaults.py --write    # and write the file (merged: old vaults stay)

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
OUT = ROOT / "src" / "chainrecon" / "labels" / "thorchain_vaults.json"

MIDGARD = "https://gateway.liquify.com/chain/thorchain_midgard/v2"
NODE = "https://gateway.liquify.com/chain/thorchain_api/thorchain"
TRONGRID = "https://api.trongrid.io"
SOLANA = "https://api.mainnet-beta.solana.com"
CHAINS = {"TRON": ("tron", ("TRON.TRX", "TRON.USDT-TR7NHQJEKQXGTCI8Q8ZY4PL8OTSZGJLJ6T")),
          "SOL": ("sol", ("SOL.SOL",))}
STEP = 50_000            # THORChain blocks between samples (~3.5 days, about one churn)
PAUSE = 0.6
TIMEOUT = 40
B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def _req(method: str, url: str, **kw):
    for attempt in range(5):
        r = requests.request(method, url, timeout=TIMEOUT, **kw)
        if r.status_code in (429, 502, 503, 504):
            time.sleep(2 ** attempt * 2)
            continue
        r.raise_for_status()
        time.sleep(PAUSE)
        return r.json()
    r.raise_for_status()


def tron_b58(hex_addr: str) -> str:
    import hashlib
    raw = bytes.fromhex(hex_addr)
    raw += hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
    n, s = int.from_bytes(raw, "big"), ""
    while n:
        n, r = divmod(n, 58)
        s = B58[r] + s
    return s


def latest_height() -> int:
    return int(_req("GET", f"{MIDGARD}/health")["lastAggregated"]["height"])


def asgard() -> List[dict]:
    """[{tc_chain, address, status}] of THORNode's asgard vaults on TRON and SOL."""
    out = []
    for v in _req("GET", f"{NODE}/vaults/asgard"):
        for a in v.get("addresses") or []:
            if a.get("chain") in CHAINS:
                out.append({"tc_chain": a["chain"], "address": a["address"], "status": v.get("status") or ""})
    return out


def payouts(pool: str, tc: str, height: int) -> List[dict]:
    """Outbound legs on `tc` of swaps before `height`: [{txid, date}]."""
    d = _req("GET", f"{MIDGARD}/actions", params={"type": "swap,refund", "asset": pool, "limit": 50,
                                                 "nextPageToken": str(height * 10 ** 10)})
    out = []
    for a in d.get("actions") or []:
        for leg in a.get("out") or []:
            coins = leg.get("coins") or [{}]
            if (coins[0].get("asset") or "").startswith(tc + ".") and leg.get("txID"):
                out.append({"txid": leg["txID"],
                            "date": dt.datetime.fromtimestamp(int(a["date"]) / 1e9, dt.timezone.utc).date().isoformat()})
    return out


def _is_payout(memo: str) -> bool:
    return memo.strip().upper().startswith(("OUT:", "REFUND:"))


def sender(tc: str, txid: str) -> Optional[str]:
    """The vault that signed a payout, when its memo says OUT:/REFUND:."""
    if tc == "TRON":
        t = _req("POST", f"{TRONGRID}/wallet/gettransactionbyid", json={"value": txid.lower()})
        raw = (t or {}).get("raw_data") or {}
        try:
            memo = bytes.fromhex(raw.get("data") or "").decode("utf-8", "replace")
            owner = raw["contract"][0]["parameter"]["value"]["owner_address"]
        except (KeyError, IndexError, ValueError):
            return None
        return tron_b58(owner) if _is_payout(memo) else None
    res = _req("POST", SOLANA, json={"jsonrpc": "2.0", "id": 1, "method": "getTransaction",
                                     "params": [txid, {"encoding": "jsonParsed",
                                                       "maxSupportedTransactionVersion": 0}]})
    tx = (res or {}).get("result") or {}
    ins = ((tx.get("transaction") or {}).get("message") or {}).get("instructions") or []
    memo = next((i.get("parsed") for i in ins if i.get("program") == "spl-memo"
                 and isinstance(i.get("parsed"), str)), "")
    if not _is_payout(memo):
        return None
    for i in ins:
        p = i.get("parsed")
        if i.get("program") == "system" and isinstance(p, dict) and p.get("type") == "transfer":
            return (p.get("info") or {}).get("source")
    return None


def collect(start: int, stop: int) -> List[dict]:
    found: Dict[tuple, dict] = {}
    for tc, (chain, pools) in CHAINS.items():
        empty = 0
        for h in range(start, stop, -STEP):
            legs = []
            for pool in pools:
                try:
                    legs += payouts(pool, tc, h)[:1]
                except requests.RequestException as e:
                    print(f"  {tc} @{h}: Midgard failed ({e.__class__.__name__})", file=sys.stderr)
            if not legs:
                empty += 1
                if empty >= 3:            # three samples in a row with no payout: before the chain was added
                    break
                continue
            empty = 0
            for leg in legs:
                try:
                    v = sender(tc, leg["txid"])
                except requests.RequestException:
                    v = None
                if not v:
                    continue
                e = found.setdefault((chain, v), {"chain": chain, "address": v, "first_seen": leg["date"],
                                                  "last_seen": leg["date"], "payouts_checked": 0})
                e["first_seen"] = min(e["first_seen"], leg["date"])
                e["last_seen"] = max(e["last_seen"], leg["date"])
                e["payouts_checked"] += 1
            print(f"  {tc} @{h}: {len(legs)} payouts, vaults so far "
                  f"{len([k for k in found if k[0] == chain])}", file=sys.stderr)
    for a in asgard():
        chain = CHAINS[a["tc_chain"]][0]
        e = found.setdefault((chain, a["address"]), {"chain": chain, "address": a["address"], "first_seen": "",
                                                     "last_seen": "", "payouts_checked": 0})
        e["asgard"] = a["status"]
    return list(found.values())


def merge(old: List[dict], new: List[dict]) -> List[dict]:
    """Old vaults stay (a retired vault is still THORChain's); dates widen."""
    by = {(e["chain"], e["address"]): dict(e) for e in old}
    for e in old:
        by[(e["chain"], e["address"])].pop("asgard", None)     # today's state only
    for e in new:
        k = (e["chain"], e["address"])
        if k not in by:
            by[k] = dict(e)
            continue
        o = by[k]
        dates = [d for d in (o.get("first_seen"), e.get("first_seen")) if d]
        o["first_seen"] = min(dates) if dates else ""
        dates = [d for d in (o.get("last_seen"), e.get("last_seen")) if d]
        o["last_seen"] = max(dates) if dates else ""
        o["payouts_checked"] = max(o.get("payouts_checked", 0), e.get("payouts_checked", 0))
        if e.get("asgard"):
            o["asgard"] = e["asgard"]
    return sorted(by.values(), key=lambda e: (e["chain"], e.get("first_seen") or "9999", e["address"]))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help=f"write {OUT.relative_to(ROOT)}")
    ap.add_argument("--from-height", type=int, default=None, help="newest THORChain height to sample")
    ap.add_argument("--to-height", type=int, default=1, help="oldest THORChain height to sample")
    args = ap.parse_args(argv)
    start = args.from_height or latest_height()
    vaults = collect(start, args.to_height)
    try:
        doc = json.loads(OUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        doc = {}
    doc = {"source": ("THORChain vaults on Tron and Solana: the current ones from THORNode's asgard vaults "
                      f"({NODE}/vaults/asgard); earlier ones as the signer of payouts (memo OUT:/REFUND:) "
                      f"recorded by Midgard ({MIDGARD}/actions), sampled every {STEP:,} THORChain blocks back "
                      "from the latest, read on api.trongrid.io and api.mainnet-beta.solana.com; "
                      "tools/refresh_thorchain_vaults.py"),
           "fetched": dt.date.today().isoformat(),
           "vaults": merge(doc.get("vaults") or [], vaults)}
    print(json.dumps(doc, indent=1))
    if args.write:
        OUT.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(f"written {OUT.relative_to(ROOT)}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
