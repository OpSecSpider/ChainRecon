"""Freeze or re-accept a reference case (run by hand only; spec reference-cases).

    python3 tools/refresh_reference_cases.py dmm-2024            # read the chain, freeze the case
    python3 tools/refresh_reference_cases.py --expect dmm-2024   # accept today's trace output, no network

Fetch mode walks the case's own trace (`case.json`: seed, chain, window,
direction, depth, branching) and freezes the history of every address the walk
reads, trimmed to what ChainRecon's normalisers read, inside the window only
(design.md decisions 1, 5, 6):

* Ethereum: Etherscan `txlist` and `txlistinternal` for the window's block range,
  newest first, ITEM_CAP rows a page by the end-block cursor, at most PAGE_CAP
  pages each; dust rows are kept (widen-bybit-case-window). Needs ETHERSCAN_API_KEY (the one ChainRecon
  already uses); without it the tool stops and changes nothing.
* Bitcoin: mempool.space `/address/<a>/txs` paged back until older than the
  window, at most BTC_PAGE_CAP pages and ITEM_CAP transactions.

An address cut at a cap is written to `truncated` in case.json and printed.
The new files go to a temporary folder and replace the case only when every
fetch succeeded, the window check is clean, the case is within SIZE_BUDGET and
no file contains the Etherscan key. The old expected.json is kept, so selftest
shows what the new data changes; accept it with `--expect` after reading the diff.

Labels come only from the ones shipped with ChainRecon (a temporary
CHAINRECON_HOME), so downloaded lists do not leak into the accepted output.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

if __name__ == "__main__":
    os.environ["CHAINRECON_HOME"] = tempfile.mkdtemp(prefix="chainrecon-refcase-")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import reference_cases as rc  # noqa: E402

ITEM_CAP = 1000          # rows a page (Etherscan list) or transactions per address (Bitcoin)
PAGE_CAP = 5             # Etherscan pages per list: the --history-pages default
BTC_PAGE_CAP = 60
SIZE_BUDGET = 3 * 1024 * 1024
ETH_KEEP = ("hash", "from", "to", "value", "timeStamp", "isError", "blockNumber")
OUT_KEEP = ("scriptpubkey", "scriptpubkey_type", "scriptpubkey_address", "value")


class RefreshError(RuntimeError):
    pass


def trim_eth(tx: dict) -> dict:
    return {k: tx.get(k) for k in ETH_KEEP if tx.get(k) is not None}


def trim_btc(tx: dict) -> dict:
    """What bitcoin.transfers, coinjoin.detect and deadend.detect read."""
    return {
        "txid": tx.get("txid"), "locktime": tx.get("locktime"),
        "status": {k: (tx.get("status") or {}).get(k) for k in ("confirmed", "block_height", "block_time")},
        "vin": [{"txid": v.get("txid"), "vout": v.get("vout"), "sequence": v.get("sequence"),
                 "is_coinbase": bool(v.get("is_coinbase")),
                 "inner_witnessscript_asm": v.get("inner_witnessscript_asm"),
                 "prevout": {k: (v.get("prevout") or {}).get(k) for k in OUT_KEEP} if v.get("prevout") else None}
                for v in tx.get("vin") or []],
        "vout": [{k: (o or {}).get(k) for k in OUT_KEEP} for o in tx.get("vout") or []],
    }


def eth_list(call, action: str, address: str, first, last, page_cap: int = None):
    """One Etherscan list of `address` inside blocks [first, last], newest first,
    read ITEM_CAP rows a page by the end-block cursor ChainRecon uses (design.md
    decision 2). Returns (rows, cut).

    A full page's lowest block may go on below it, so its rows are dropped and the
    next page asks `endblock` = that block, which returns the block whole: no row
    is read twice and none is lost (two equal internal transfers of one
    transaction stay two). A short page ends the list; one a few rows short
    (`etherscan.maybe_full`) is read on from, as Etherscan can leave rows out.
    The list is cut when `page_cap` pages were full, or a full page is all one block or has a row
    without a block number (the cursor cannot move); the cut page is kept whole."""
    from chainrecon.fetchers import etherscan
    page_cap = PAGE_CAP if page_cap is None else page_cap
    rows, endblock, pages = [], int(last), 0
    while True:
        d = call({"module": "account", "action": action, "address": address,
                  "startblock": str(first), "endblock": str(endblock),
                  "page": "1", "offset": str(ITEM_CAP), "sort": "desc"})
        page = d.get("result") if isinstance(d.get("result"), list) else []
        pages += 1
        if not etherscan.maybe_full(len(page), ITEM_CAP):     # a few rows short may go on
            return rows + page, False
        blocks = [t.get("blockNumber") for t in page]
        if any(b in (None, "") for b in blocks) or pages >= page_cap:
            return rows + page, True
        lowest = min(int(b) for b in blocks)
        if lowest >= endblock:
            return rows + page, True
        rows += [t for t in page if int(t["blockNumber"]) != lowest]
        endblock = lowest


def eth_fetcher(case: dict, truncated: set):
    from chainrecon.fetchers import etherscan
    chain = case["chain"]
    start, end = rc.window(case)

    def block(ts, closest):
        d = etherscan._call(chain, {"module": "block", "action": "getblocknobytime",
                                    "timestamp": str(ts), "closest": closest})
        return str(d.get("result"))

    first, last = block(start, "after"), block(end - 1, "before")

    def fetch(address):
        out = {}
        for action in ("txlist", "txlistinternal"):
            rows, cut = eth_list(lambda params: etherscan._call(chain, params), action, address, first, last)
            if cut:
                truncated.add(rc.key(address, chain))
            out[action] = [trim_eth(t) for t in rows if start <= int(t.get("timeStamp") or 0) < end]
        return out
    return fetch


def btc_fetcher(case: dict, truncated: set):
    from chainrecon.fetchers import bitcoin
    start, end = rc.window(case)

    def fetch(address):
        kept, last, pages, reached_start = [], None, 0, False
        while pages < BTC_PAGE_CAP:
            path = f"/address/{address}/txs" if last is None else f"/address/{address}/txs/chain/{last}"
            batch = bitcoin._get(path)
            pages += 1
            if not isinstance(batch, list) or not batch:
                reached_start = True
                break
            for tx in batch:
                t = int((tx.get("status") or {}).get("block_time") or 0)
                if start <= t < end:
                    kept.append(trim_btc(tx))
                elif t and t < start:
                    reached_start = True
            if reached_start or len(kept) >= ITEM_CAP or len(batch) < 25:
                reached_start = reached_start or len(batch) < 25
                break
            nxt = batch[-1].get("txid")
            if not nxt or nxt == last:
                reached_start = True
                break
            last = nxt
        if len(kept) >= ITEM_CAP or not reached_start:
            truncated.add(address)
        return {"txs": kept[:ITEM_CAP]}
    return fetch


def secret_values():
    from chainrecon import config
    return [v for v in {config.ETHERSCAN_API_KEY} | {config.env(n) for n in config.SECRET_VARS} if v and len(v) >= 8]


def write_case(case: dict, data: dict, truncated: set) -> Path:
    """Write the new case folder and swap it in; returns the case folder."""
    d = Path(case["dir"])
    raw = json.loads((d / "case.json").read_text(encoding="utf-8"))
    raw["truncated"] = sorted(truncated)
    files = {"case.json": json.dumps(raw, indent=1, ensure_ascii=False) + "\n"}
    for addr, hist in sorted(data.items()):
        files[f"{addr}.json"] = json.dumps(hist, separators=(",", ":"), ensure_ascii=False) + "\n"
    size = sum(len(t.encode("utf-8")) for t in files.values())
    if size > SIZE_BUDGET:
        raise RefreshError(f"case is {size / 1e6:.1f} MB, over the {SIZE_BUDGET / 1e6:.0f} MB budget: "
                           "shorten the window or lower branching in case.json")
    for name, t in files.items():
        for secret in secret_values():
            if secret in t:
                raise RefreshError(f"{name} would contain an API key; nothing written")
    new = Path(tempfile.mkdtemp(prefix=f".{d.name}-", dir=d.parent))
    try:
        for name, t in files.items():
            (new / name).write_text(t, encoding="utf-8")
        if (d / "expected.json").is_file():
            shutil.copy2(d / "expected.json", new / "expected.json")
        old = d.with_name(f".{d.name}-old")
        if old.exists():
            shutil.rmtree(old)
        d.rename(old)
        new.rename(d)
        shutil.rmtree(old)
    except BaseException:
        if new.exists():
            shutil.rmtree(new, ignore_errors=True)
        raise
    print(f"{d.name}: {len(data)} addresses, {size / 1e3:.0f} kB" +
          (f", truncated at a cap: {', '.join(sorted(truncated))}" if truncated else ""))
    return d


def refresh(name: str, root: Path = rc.ROOT) -> Path:
    """Read the chain for one case and freeze it (network)."""
    from chainrecon import config
    from chainrecon.fetchers import http
    case = rc.load(name, root)
    bad = [p for p in rc.problems(case, data={})]
    if bad:
        raise RefreshError("; ".join(bad))
    if case["chain"] == "eth" and not config.ETHERSCAN_API_KEY:
        raise RefreshError("ETHERSCAN_API_KEY is not set: an Ethereum case needs the Etherscan key "
                           "ChainRecon already uses (export it, or add it to your shell profile)")
    truncated = set()
    fetch = (eth_fetcher if case["chain"] == "eth" else btc_fetcher)(case, truncated)
    data = {}
    was = http.FRESH
    http.FRESH = True
    try:
        rc.run(case, data, fetch=fetch)
    finally:
        http.FRESH = was
    out = rc.problems(case, data)
    if out:
        raise RefreshError("; ".join(out[:5]))
    return write_case(case, data, truncated)


def expect(name: str, root: Path = rc.ROOT) -> dict:
    """Accept the trace output over the frozen data (no network)."""
    case = rc.load(name, root)
    bad = rc.problems(case)
    if bad:
        raise RefreshError("; ".join(bad[:5]))
    result = rc.run(case)
    if result["network_calls"]:
        raise RefreshError(f"replay tried the network: {result['network_calls'][:3]}")
    if result["missing"]:
        raise RefreshError(f"the trace reads addresses the case has not frozen ({', '.join(result['missing'][:3])}"
                           f"{', …' if len(result['missing']) > 3 else ''}): refresh the case first")
    if rc.incident_line(case):
        print(f"{name}: {rc.incident_line(case)}")
    for line in rc.diff(case, result):
        print(line)
    for fact, ok, detail in rc.facts(case, result):
        print(f"  {'ok  ' if ok else 'FAIL'} {fact['kind']}: {detail}  [{fact['source']}]")
    rc.accept(case, result)
    print(f"{name}: expected.json written")
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("case", nargs="+", help="case name(s) under tools/fixtures/cases")
    ap.add_argument("--expect", action="store_true", help="accept the trace over the frozen data, no network")
    a = ap.parse_args(argv)
    from chainrecon.fetchers import bitcoin
    bitcoin.WARNINGS.clear()
    try:
        for name in a.case:
            (expect if a.expect else refresh)(name)
    except (RefreshError, Exception) as e:
        from chainrecon import config
        print(f"error: {config.redact(str(e))}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
