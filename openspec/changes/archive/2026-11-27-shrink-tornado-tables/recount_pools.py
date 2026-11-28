"""One-off re-count of the owner's stored Tornado Cash pool events (design decision 6).

Reads every pool's Deposit/Withdrawal logs from its first block to the stored events
cursor with etherscan.log_pages (which reads past nearly full pages), counts them per
kind and per 100,000-block window, and compares with the store. Writes JSON to argv[1].
Needs ETHERSCAN_API_KEY; does not write to the store.

    PYTHONPATH=src .venv/bin/python3 openspec/changes/shrink-tornado-tables/recount_pools.py out.json
"""
import json
import sqlite3
import sys
import time
from collections import Counter

from chainrecon import store, tornado
from chainrecon.fetchers import etherscan

WINDOW = 100_000
out_path = sys.argv[1]
db = sqlite3.connect(f"file:{store.DB_PATH}?immutable=1", uri=True)
out, calls, t0 = {}, 0, time.time()


def tick():
    global calls
    calls += 1


for p in [p for p in tornado.POOLS if p["chain"] == "eth"]:
    a = p["address"]
    cur = db.execute("SELECT last_block FROM tornado_sync WHERE chain='eth' AND source=? AND stream='events'",
                     (a,)).fetchone()[0]
    counted, keys = Counter(), set()
    dupes = 0
    for rows, _nxt in etherscan.log_pages(a, "eth", from_block=p["first_block"], to_block=cur, on_request=tick):
        for r in rows:
            e = tornado.parse_log(r, a)
            if not e:
                continue
            k = (e["tx"], e["log_index"])
            if k in keys:
                dupes += 1
                continue
            keys.add(k)
            counted[(e["kind"], e["block"] // WINDOW)] += 1
        print(p["name"], len(keys), calls, round(time.time() - t0), flush=True)
    stored = Counter({(k, w): n for k, w, n in db.execute(
        "SELECT kind, block / ?, COUNT(*) FROM tornado_events WHERE chain='eth' AND pool=? AND block <= ? "
        "GROUP BY 1, 2", (WINDOW, a, cur))})
    res = {"cursor": cur, "duplicates_read": dupes}
    for kind in ("deposit", "withdrawal"):
        c = sum(n for (k, _), n in counted.items() if k == kind)
        s = sum(n for (k, _), n in stored.items() if k == kind)
        gaps = sorted({w for (k, w) in set(counted) | set(stored)
                       if k == kind and counted[(k, w)] != stored[(k, w)]})
        res[kind] = {"counted": c, "stored": s,
                     "windows_differing": [{"from_block": w * WINDOW, "counted": counted[(kind, w)],
                                            "stored": stored[(kind, w)]} for w in gaps]}
    out[p["name"]] = res
    json.dump(out, open(out_path, "w"), indent=1)
out["requests"], out["seconds"] = calls, round(time.time() - t0)
json.dump(out, open(out_path, "w"), indent=1)
print(json.dumps(out, indent=1))
