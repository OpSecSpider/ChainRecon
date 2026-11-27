"""Tornado Cash deposit↔withdrawal linking (add-tornado-linking, phase-4 item 4.13).

Tornado Cash pools break the on-chain link between a deposit and a withdrawal.
Users often leak it anyway; the methods here name such leaks (Tutela, arXiv
2201.06811v1 §6; UZH, arXiv 2510.09433v1 §IV). A link is a probability about a
person's privacy, so every result is a `heuristic` lead with its method and
confidence, never a label (design.md decisions 4 and 9).

Pool events come from Etherscan `getLogs` into a local table (`tornado sync`);
everything else reads that table only.
"""
import time
from typing import Dict, List, Optional

from chainrecon.fetchers import etherscan as _etherscan

# keccak256 of the event signatures, as the pools emit them (checked 2026-11-25)
DEPOSIT_TOPIC = "0xa945e51eec50ab98c161376f0db4cf2aeba3ec92755fe2fcd388bdbbb80ff196"      # Deposit(bytes32,uint32,uint256)
WITHDRAWAL_TOPIC = "0xe9e508bad6d4c3227e881ca19068f099da81b5164dd6d62b2eaf1e8bc6c34931"   # Withdrawal(address,bytes32,address,uint256)
# EncryptedNote(address indexed sender, bytes encryptedNote): the routers and proxies
# emit it once per deposit, the depositor in topic 1 (checked 2026-11-27)
NOTE_TOPIC = "0xfa28df43db3553771f7209dcef046f3bdfea15870ab625dcda30ac58b82b4008"

# EIP-1559 (London) on Ethereum: after it the gas price Etherscan logs is the
# effective price (base fee + tip), not a price the user chose (decision 4)
LONDON_BLOCK = 12_965_000

WEI = 10 ** 18

# The ETH pools on Ethereum (decision 1). first_block = the pool's first event,
# read from getLogs on 2026-11-25; denomination checked with denomination() on
# 2026-11-27. Each address also has a known.json label of type mixer.
POOLS: List[Dict] = [
    {"chain": "eth", "address": "0x12d66f87a04a9e220743712ce6d9bb1b5616b8fc", "name": "0.1 ETH",
     "asset": "ETH", "denomination": WEI // 10, "first_block": 9_117_019},
    {"chain": "eth", "address": "0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936", "name": "1 ETH",
     "asset": "ETH", "denomination": WEI, "first_block": 9_117_802},
    {"chain": "eth", "address": "0x910cbd523d972eb0a6f4cae4618ad62622b39dbf", "name": "10 ETH",
     "asset": "ETH", "denomination": 10 * WEI, "first_block": 9_118_009},
    {"chain": "eth", "address": "0xa160cdab225685da1d56aa342ad8841c3b53f291", "name": "100 ETH",
     "asset": "ETH", "denomination": 100 * WEI, "first_block": 9_162_622},
]

# Contracts users call to deposit into and withdraw from the pools, with their first
# EncryptedNote event (decision 2, checked 2026-11-27). Before the old proxy, users
# called the pools directly; those senders come from the pools' own txlist.
ROUTERS: List[Dict] = [
    {"chain": "eth", "address": "0x905b63fff465b9ffbf41dea908ceb12478ec7601", "name": "old proxy",
     "first_block": 11_475_075},
    {"chain": "eth", "address": "0x722122df12d4e14e13ac3b6895a86e84145b6967", "name": "proxy",
     "first_block": 12_143_762},
    {"chain": "eth", "address": "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b", "name": "router",
     "first_block": 14_248_860},
]


def pool(address: str, chain: str = "eth") -> Optional[Dict]:
    """The catalogue pool at ADDRESS, or None."""
    a = (address or "").lower()
    return next((dict(p) for p in POOLS if p["chain"] == chain and p["address"] == a), None)


def is_router(address: str, chain: str = "eth") -> bool:
    a = (address or "").lower()
    return any(r["chain"] == chain and r["address"] == a for r in ROUTERS)


# ---------------------------------------------------------------- sync
# `tornado sync` (decisions 2 and 3): each pool's events and each contract's
# transaction senders are separate streams with their own cursor in
# `tornado_sync`, read oldest first over whole blocks, each page stored with its
# cursor before the next request.

MAX_REQUESTS = 500          # default Etherscan calls per run
MAX_REQUESTS_LIMIT = 5000   # largest allowed --max-requests
CONFIRMATIONS = 12          # sync stops this many blocks below the head (reorgs)
TXLIST_PAGE = _etherscan.MAX_OFFSET  # txlist returns at most 1,000 rows a call, whatever offset asks (2026-11-27)

NOT_SYNCED = "pool events not synced: run chainrecon tornado sync"


class Capped(Exception):
    """The run reached --max-requests (raised before the request that would exceed it)."""


def _int(v) -> int:
    """Etherscan's numbers: hex ('0x1f'), decimal ('31'), and '0x' for zero (logIndex 0)."""
    v = str(v or "0")
    if v.startswith("0x"):
        return int(v, 16) if len(v) > 2 else 0
    return int(v)


def _addr(word: str) -> str:
    """The address in a 32-byte ABI word (hex, with or without 0x)."""
    w = word[2:] if word.startswith("0x") else word
    return "0x" + w[-40:].lower()


def parse_log(row: dict, pool_address: str) -> Optional[dict]:
    """A stored event from one getLogs row, or None for another event."""
    topics = row.get("topics") or []
    if not topics:
        return None
    base = {"pool": pool_address, "block": _int(row.get("blockNumber")), "time": _int(row.get("timeStamp")),
            "tx": str(row.get("transactionHash", "")).lower(), "log_index": _int(row.get("logIndex")),
            "gas_price": str(_int(row.get("gasPrice")))}
    data = str(row.get("data") or "0x")[2:]
    if topics[0] == DEPOSIT_TOPIC and len(topics) >= 2:
        return dict(base, kind="deposit", note=topics[1].lower(), recipient=None, relayer=None, fee=None)
    if topics[0] == WITHDRAWAL_TOPIC and len(data) >= 192:
        relayer = _addr(topics[1]) if len(topics) >= 2 else ""
        return dict(base, kind="withdrawal", recipient=_addr(data[0:64]), note="0x" + data[64:128].lower(),
                    relayer="" if int(relayer, 16) == 0 else relayer, fee=str(int(data[128:192], 16)))
    return None


def senders_from(txs: List[dict], contract: str, deposits: set) -> List[dict]:
    """Senders of successful transactions sent straight to the pool CONTRACT whose hash
    is a stored deposit (calls from before the proxies existed)."""
    out = []
    for t in txs:
        h = str(t.get("hash", "")).lower()
        if str(t.get("isError", "0")) == "0" and str(t.get("to", "")).lower() == contract and h in deposits:
            out.append({"tx": h, "sender": str(t["from"]).lower(), "block": _int(t.get("blockNumber")), "via": contract})
    return out


def senders_from_notes(rows: List[dict], contract: str, deposits: set) -> List[dict]:
    """Depositors from EncryptedNote events whose transaction is a stored deposit of a
    catalogue pool (notes of other pools are not stored)."""
    out = []
    for r in rows:
        topics = r.get("topics") or []
        h = str(r.get("transactionHash", "")).lower()
        if len(topics) >= 2 and topics[0] == NOTE_TOPIC and h in deposits:
            out.append({"tx": h, "sender": _addr(topics[1]), "block": _int(r.get("blockNumber")), "via": contract})
    return out


def sync(chain: str = "eth", max_requests: int = MAX_REQUESTS, progress=None) -> Dict:
    """Read new pool events and senders into the store, within max_requests calls.

    Returns a report: requests made, rows stored per stream, where it stopped and
    why ('done', 'capped', 'error: …', 'interrupted'). Raises ValueError before any
    request for a bad cap, and RuntimeError when working offline."""
    from chainrecon import chains, store
    from chainrecon.fetchers import etherscan
    if not 1 <= int(max_requests) <= MAX_REQUESTS_LIMIT:
        raise ValueError(f"--max-requests must be 1–{MAX_REQUESTS_LIMIT:,} (got {max_requests})")
    if chains.OFFLINE:
        raise RuntimeError("tornado sync reads Etherscan; it does not run with --offline")
    say = progress or (lambda msg: None)
    rep = {"requests": 0, "events": {}, "senders": {}, "stopped": "done", "at": None, "to_block": None}

    def tick():
        if rep["requests"] >= max_requests:
            raise Capped()
        rep["requests"] += 1

    current = None
    try:
        tick()
        to_block = etherscan.head_block(chain) - CONFIRMATIONS
        rep["to_block"] = to_block
        for p in [p for p in POOLS if p["chain"] == chain]:
            cur = store.tornado_cursor(chain, p["address"], "events")
            frm = p["first_block"] if cur is None else cur + 1
            current = (p["name"] + " pool events", frm)
            n = 0
            if frm <= to_block:
                for rows, nxt in etherscan.log_pages(p["address"], chain, from_block=frm, to_block=to_block,
                                                     on_request=tick):
                    evs = [e for e in (parse_log(r, p["address"]) for r in rows) if e]
                    last = (nxt - 1) if nxt is not None else to_block
                    store.tornado_save_events(chain, p["address"], evs, last)
                    n += len(evs)
                    rep["events"][p["name"]] = n          # also when a later page stops the run
                    current = (p["name"] + " pool events", last + 1)
                    say(f"{p['name']} pool: {n:,} events stored, block {last:,} of {to_block:,}")
            rep["events"][p["name"]] = n
        for r in [r for r in ROUTERS if r["chain"] == chain]:
            cur = store.tornado_cursor(chain, r["address"], "senders")
            frm = r["first_block"] if cur is None else cur + 1
            current = (r["name"] + " senders", frm)
            n = 0
            if frm <= to_block:
                for rows, nxt in etherscan.log_pages(r["address"], chain, from_block=frm, to_block=to_block,
                                                     topic0=NOTE_TOPIC, on_request=tick):
                    last = (nxt - 1) if nxt is not None else to_block
                    lo = min((_int(x.get("blockNumber")) for x in rows), default=last)
                    got = senders_from_notes(rows, r["address"], store.tornado_deposit_txs(chain, lo, last))
                    store.tornado_save_senders(chain, r["address"], got, last)
                    n += len(got)
                    rep["senders"][r["name"]] = n
                    current = (r["name"] + " senders", last + 1)
                    say(f"{r['name']}: {n:,} depositors stored, block {last:,} of {to_block:,}")
            rep["senders"][r["name"]] = n
        for p in [p for p in POOLS if p["chain"] == chain]:
            name = p["name"] + " pool"
            cur = store.tornado_cursor(chain, p["address"], "senders")
            frm = p["first_block"] if cur is None else cur + 1
            current = (name + " senders", frm)
            n = 0
            while frm <= to_block:
                tick()
                txs = etherscan.get_txs(p["address"], chain, limit=TXLIST_PAGE, sort="asc",
                                        startblock=frm, endblock=to_block, cache=False)
                if not txs:                     # an empty answer is asked again once (as log_pages does)
                    time.sleep(etherscan.EMPTY_RETRY_WAIT)
                    tick()
                    txs = etherscan.get_txs(p["address"], chain, limit=TXLIST_PAGE, sort="asc",
                                            startblock=frm, endblock=to_block, cache=False)
                full = etherscan.maybe_full(len(txs), TXLIST_PAGE)   # 998 of 1,000 is not the end
                if full:
                    top = _int(txs[-1].get("blockNumber"))
                    keep = [t for t in txs if _int(t.get("blockNumber")) < top]
                    if not keep:
                        raise etherscan.EtherscanError(
                            f"block {top:,} has {TXLIST_PAGE:,}+ transactions to {p['address']}; cannot page it")
                    txs, last = keep, top - 1
                else:
                    last = to_block
                got = senders_from(txs, p["address"], store.tornado_deposit_txs(chain, frm, last))
                store.tornado_save_senders(chain, p["address"], got, last)
                n += len(got)
                rep["senders"][name] = n
                frm = last + 1
                current = (name + " senders", frm)
                say(f"{name}: {n:,} direct depositors stored, block {last:,} of {to_block:,}")
                if not full:
                    break
            rep["senders"][name] = n
    except Capped:
        rep["stopped"], rep["at"] = "capped", current
    except etherscan.EtherscanError as e:
        rep["stopped"], rep["at"] = f"error: {e}", current
    except KeyboardInterrupt:
        rep["stopped"], rep["at"] = "interrupted", current
    return rep


def stop_text(rep: Dict) -> str:
    """One line on how a sync run ended."""
    if rep["stopped"] == "done":
        return f"synced to block {rep['to_block']:,} with {rep['requests']} requests"
    where = f"{rep['at'][0]} at block {rep['at'][1]:,}" if rep.get("at") else "before the first page"
    if rep["stopped"] == "capped":
        return f"stopped after {rep['requests']} requests at {where}; run again to continue"
    if rep["stopped"] == "interrupted":
        return f"interrupted at {where}; what was stored is kept, run again to continue"
    return f"stopped by an error at {where}: {rep['stopped'][7:]}; what was stored is kept, run again to continue"


# ---------------------------------------------------------------- linking
# Decisions 4–6. Everything reads the local table (and stored transfers); nothing
# here makes a request.

DAY = 86_400
WINDOW_DAYS = 30            # default --window
WINDOW_DAYS_LIMIT = 365
MAX_CANDIDATES = 10         # default --max-candidates
MAX_CANDIDATES_LIMIT = 50
SCORED_LIMIT = 1000         # candidates scored per deposit or withdrawal
LINKED_MIN = 3              # Tutela §6.3: at least 3 transfers outside Tornado
MULTI_MIN_DEPOSITS = 3      # Tutela §6.4: ≥ 3 transactions, > 1 pool, 24 h windows
MULTI_WINDOW = DAY
READ_HISTORIES_LIMIT = 25

RANK = {"high": 3, "medium": 2, "low": 1}
NO_EVIDENCE = "no linking evidence; nearest withdrawals by time order"
NO_EVIDENCE_DEPOSITS = "no linking evidence; nearest deposits by time order"


def _pool_name(address: str) -> str:
    p = pool(address)
    return p["name"] if p else address


def _excluded() -> tuple:
    return tuple(p["address"] for p in POOLS) + tuple(r["address"] for r in ROUTERS)


def _gas_price(d: dict, w: dict, window: int, chain: str) -> Optional[dict]:
    from chainrecon import store
    if d["block"] >= LONDON_BLOCK or w["block"] >= LONDON_BLOCK or w.get("relayer"):
        return None
    if not d.get("gas_price") or d["gas_price"] != w.get("gas_price"):
        return None
    users = store.tornado_gas_users(chain, d["pool"], d["gas_price"], d["time"] - window, w["time"] + window)
    if users != 2:
        return None
    gwei = int(d["gas_price"]) / 1e9
    return {"method": "tornado-gas-price", "confidence": "medium",
            "evidence": f"both paid {gwei:g} gwei; no other transaction of the pool within the window did"}


def _address_match(d: dict, w: dict) -> Optional[dict]:
    s = d.get("sender")
    if not s:
        return None
    if w.get("recipient") == s:
        return {"method": "tornado-address-match", "confidence": "high",
                "evidence": f"{s} deposited and received the withdrawal"}
    return None


def _linked(d: dict, w: dict, chain: str, cache: dict) -> Optional[dict]:
    from chainrecon import store
    s, r = d.get("sender"), w.get("recipient")
    if not s or not r or s == r:
        return None
    key = (s, r)
    if key not in cache:
        cache[key] = store.transfers_between(chain, s, r, _excluded())
    rows = cache[key]                     # _candidates fills these for all candidates in one query
    if not rows:
        return None
    n = len(rows)
    return {"method": "tornado-linked-addresses", "confidence": "medium" if n >= LINKED_MIN else "low",
            "evidence": f"{n} stored transfer{'s' if n != 1 else ''} between {s} and {r} outside Tornado Cash"
                        + ("" if n >= LINKED_MIN else f" (fewer than {LINKED_MIN})"),
            "transfers": [x["hash"] for x in rows[:5]]}


def _mix(events: List[dict]) -> Dict[str, int]:
    out: Dict[str, int] = {}
    for e in events:
        out[e["pool"]] = out.get(e["pool"], 0) + 1
    return out


def _multi(d: dict, w: dict, chain: str, cache: dict) -> Optional[dict]:
    """Tutela §6.4 as ChainRecon reads it: the sender's deposits within 24 h of D and
    the recipient's withdrawals within 24 h of W (all after those deposits) form the
    same count per pool, with ≥ 3 deposits over ≥ 2 pools."""
    from chainrecon import store
    s, r = d.get("sender"), w.get("recipient")
    if not s or not r:
        return None
    if ("d", s) not in cache:
        cache[("d", s)] = store.tornado_events_by(chain, sender=s)
    deps = [e for e in cache[("d", s)] if abs(e["time"] - d["time"]) < MULTI_WINDOW]
    if len(deps) < MULTI_MIN_DEPOSITS:
        return None                       # the sender side first: most deposits stop here
    mix = _mix(deps)
    if len(mix) < 2:
        return None
    if ("w", r) not in cache:
        cache[("w", r)] = store.tornado_events_by(chain, recipient=r)
    last = max(e["time"] for e in deps)
    wds = [e for e in cache[("w", r)] if abs(e["time"] - w["time"]) < MULTI_WINDOW and e["time"] > last]
    if _mix(wds) != mix:
        return None
    shown = ", ".join(f"{n} × {_pool_name(p)}" for p, n in sorted(mix.items(), key=lambda kv: pool(kv[0])["denomination"]
                                                                if pool(kv[0]) else 0))
    return {"method": "tornado-multi-denomination", "confidence": "medium",
            "evidence": f"deposits and withdrawals within a day each: {shown}"}


def _fifo_pairs(chain: str, pool_address: str, t_from: int, t_to: int) -> Dict[tuple, tuple]:
    """One-to-one first-in, first-out matching of the pool's events between t_from and
    t_to (ChainRecon's reading of UZH §IV-D, which sets no window or tie rule):
    each withdrawal takes the oldest deposit not yet taken. deposit key → withdrawal key."""
    from chainrecon import store
    rows = store.tornado_window(chain, pool_address, None, t_from, t_to)["rows"]
    queue: List[tuple] = []
    pairs: Dict[tuple, tuple] = {}
    for e in rows:
        k = (e["tx"], e["log_index"])
        if e["kind"] == "deposit":
            queue.append(k)
        elif queue:
            pairs[queue.pop(0)] = k
    return pairs


def _key(e: dict) -> tuple:
    return (e["tx"], e["log_index"])


def _public(e: dict) -> dict:
    out = {k: e.get(k) for k in ("kind", "block", "time", "tx", "log_index", "sender", "recipient", "relayer",
                                 "fee", "gas_price")}
    out["pool"] = e["pool"]
    out["pool_name"] = _pool_name(e["pool"])
    p = pool(e["pool"])
    out["amount"] = p["denomination"] / WEI if p else None
    out["asset"] = p["asset"] if p else None
    return {k: v for k, v in out.items() if v not in (None, "")}


def _candidates(subject: dict, chain: str, window: int, max_candidates: int) -> dict:
    """Score the other side of SUBJECT (a deposit or a withdrawal) and rank it."""
    from chainrecon import heuristics, store
    is_dep = subject["kind"] == "deposit"
    if is_dep:
        win = store.tornado_window(chain, subject["pool"], "withdrawal", subject["time"], subject["time"] + window,
                                   limit=SCORED_LIMIT)
        others = [w for w in win["rows"] if (w["block"], w["log_index"]) > (subject["block"], subject["log_index"])]
        fifo = _fifo_pairs(chain, subject["pool"], subject["time"] - window, subject["time"] + window)
        fifo_mine = fifo.get(_key(subject))
    else:
        win = store.tornado_window(chain, subject["pool"], "deposit", subject["time"] - window, subject["time"],
                                   limit=SCORED_LIMIT, newest_first=True)
        others = [d for d in win["rows"] if (d["block"], d["log_index"]) < (subject["block"], subject["log_index"])]
        fifo = _fifo_pairs(chain, subject["pool"], subject["time"] - 2 * window, subject["time"])
        fifo_mine = next((dk for dk, wk in fifo.items() if wk == _key(subject)), None)
    cache: dict = {}
    # one query each for what the methods read per candidate (not one per candidate)
    d_sender = subject.get("sender") if is_dep else None
    if is_dep and d_sender:
        recips = [w.get("recipient") for w in others if w.get("recipient")]
        linked = store.transfers_with(chain, d_sender, recips, _excluded())
        for r in recips:
            cache[(d_sender, r)] = linked.get(r, [])
        deps_s = store.tornado_events_by(chain, sender=d_sender)
        cache[("d", d_sender)] = deps_s
        near = [e for e in deps_s if abs(e["time"] - subject["time"]) < MULTI_WINDOW]
        if len(near) >= MULTI_MIN_DEPOSITS and len(_mix(near)) >= 2:
            for r, evs in store.tornado_withdrawals_to(chain, recips).items():
                cache[("w", r)] = evs
    elif not is_dep and subject.get("recipient"):
        r = subject["recipient"]
        senders = [x.get("sender") for x in others if x.get("sender")]
        linked = store.transfers_with(chain, r, senders, _excluded())
        for sd in senders:
            cache[(sd, r)] = linked.get(sd, [])
    scored = []
    for o in others:
        d, w = (subject, o) if is_dep else (o, subject)
        found = [m for m in (_address_match(d, w), _gas_price(d, w, window, chain), _linked(d, w, chain, cache),
                             _multi(d, w, chain, cache)) if m]
        if fifo_mine is not None and _key(o) == fifo_mine:
            found.append({"method": "tornado-fifo", "confidence": "low",
                          "evidence": "first-in, first-out pair within the pool"})
        scored.append((o, found))
    evidence = [(o, f) for o, f in scored if any(m["method"] != "tornado-fifo" for m in f)]
    out = {"window_days": window // DAY, "scored": len(others), "not_scored": max(0, win["total"] - SCORED_LIMIT)}
    if evidence:
        evidence.sort(key=lambda of: (-max(RANK[m["confidence"]] for m in of[1]), -len(of[1]),
                                      abs(of[0]["time"] - subject["time"])))
        picked, out["note"] = evidence, None
    else:
        near = sorted(scored, key=lambda of: (0 if of[1] else 1, abs(of[0]["time"] - subject["time"])))
        picked, out["note"] = near, (NO_EVIDENCE if is_dep else NO_EVIDENCE_DEPOSITS)
    cands = []
    for o, found in picked[:max_candidates]:
        found = sorted(found, key=lambda m: -RANK[m["confidence"]])
        conf = found[0]["confidence"] if found else "low"
        c = {"other": _public(o), "confidence": conf, "methods": found,
             "delay_seconds": abs(o["time"] - subject["time"])}
        heuristics.mark(c, found[0]["method"] if found else "tornado-fifo")
        cands.append(c)
    out["candidates"] = cands
    return out


def _counterparties(res: Dict) -> List[str]:
    """The other side's addresses of every item's candidates, best first, once each:
    recipients of candidate withdrawals, senders of candidate deposits."""
    skip = set(_excluded()) | {res["query"]}
    out: List[str] = []
    for kind in ("deposits", "withdrawals"):
        for item in res[kind]:
            for c in item["candidates"]:
                a = c["other"].get("recipient") if kind == "deposits" else c["other"].get("sender")
                if a and a not in skip and a not in out:
                    out.append(a)
    return out


def link(query: str, chain: str = "eth", window_days: int = WINDOW_DAYS,
         max_candidates: int = MAX_CANDIDATES, read_histories: int = 0) -> Dict:
    """Candidates for every pool deposit and withdrawal of QUERY (an address or a
    transaction hash), from the local table and stored transfers only.

    read_histories=N (decision 6, at most 25) first reads the histories of QUERY and
    of the best N other-side addresses through the usual EVM history path, so
    tornado-linked-addresses can see their transfers, then scores again. Raises
    ValueError for bad limits."""
    from chainrecon import chains, store
    if not 1 <= int(window_days) <= WINDOW_DAYS_LIMIT:
        raise ValueError(f"--window must be 1–{WINDOW_DAYS_LIMIT} days (got {window_days})")
    if not 1 <= int(max_candidates) <= MAX_CANDIDATES_LIMIT:
        raise ValueError(f"--max-candidates must be 1–{MAX_CANDIDATES_LIMIT} (got {max_candidates})")
    if not 0 <= int(read_histories) <= READ_HISTORIES_LIMIT:
        raise ValueError(f"--read-histories must be 0–{READ_HISTORIES_LIMIT} (got {read_histories})")
    if read_histories:
        first = link(query, chain, window_days, max_candidates)
        if not first["synced"] or chains.OFFLINE:
            first["histories"] = {"read": [], "note": "not read: working offline" if chains.OFFLINE else first.get("note")}
            return first
        who = ([first["query"]] if len(first["query"]) == 42 else []) + _counterparties(first)[:int(read_histories)]
        read, failed = [], []
        for a in who:
            try:
                chains.transfers(a, chain)
                read.append(a)
            except Exception as e:           # one failed history does not stop the others
                from chainrecon import config
                failed.append({"address": a, "error": config.redact(str(e))[:200]})
        again = link(query, chain, window_days, max_candidates)
        again["histories"] = {"read": read, "failed": failed}
        return again
    q = (query or "").strip().lower()
    st = store.tornado_status(chain)
    synced = {p: v for p, v in st["pools"].items() if v.get("deposits") or v.get("withdrawals")}
    res = {"query": q, "chain": chain, "synced": bool(synced), "deposits": [], "withdrawals": [],
           "last_block": min((st["cursors"][(p["address"], "events")]["last_block"] for p in POOLS
                              if p["chain"] == chain and (p["address"], "events") in st["cursors"]),
                             default=None) if synced else None}
    if not synced:
        res["note"] = NOT_SYNCED
        return res
    if len(q) == 66:
        events = store.tornado_events_by(chain, tx=q)
    else:
        events = store.tornado_events_by(chain, sender=q) + store.tornado_events_by(chain, recipient=q)
    window = int(window_days) * DAY
    for e in events:
        item = {"event": _public(e), **_candidates(e, chain, window, int(max_candidates))}
        res["deposits" if e["kind"] == "deposit" else "withdrawals"].append(item)
    if not events:
        res["note"] = "no stored Tornado Cash deposit or withdrawal for this " + \
                      ("transaction" if len(q) == 66 else "address")
    return res


# ---------------------------------------------------------------- trace and profile
# Decision 7: a trace that sends funds to a pool or a router gets a finding with the
# sender's deposits and their best candidates. The trace still stops at the pool.

TRACE_CANDIDATES = 3


def trace_summary(sender: str, to: str, chain: str = "eth") -> Optional[Dict]:
    """For a trace edge SENDER → TO where TO is a catalogue pool or router: the sender's
    stored deposits (into that pool, or any pool for a router) with their top candidates.
    None when TO is neither. Reads the local table only."""
    if chain != "eth" or not (pool(to, chain) or is_router(to, chain)):
        return None
    from chainrecon import store
    res = link(sender, chain, max_candidates=TRACE_CANDIDATES)
    if not res["synced"]:
        return {"status": "not_synced", "text": NOT_SYNCED, "deposits": []}
    deps = [d for d in res["deposits"] if not pool(to, chain) or d["event"]["pool"] == to.lower()]
    if not deps:
        return {"status": "none", "deposits": [],
                "text": f"no synced deposit from this address (pool events stored to block "
                        f"{res['last_block']:,}); run chainrecon tornado sync if it is newer"}
    return {"status": "found", "deposits": deps}


def summary_line(item: dict) -> str:
    """'deposited 10 ETH into Tornado Cash: 10 ETH; 3 candidate withdrawals (heuristic)'."""
    e = item["event"]
    n = len(item["candidates"])
    ev = [c for c in item["candidates"] if any(m["method"] != "tornado-fifo" for m in c["methods"])]
    what = f"{len(ev)} candidate withdrawal{'s' if len(ev) != 1 else ''}" if ev else \
        f"no linking evidence ({n} nearest by time order)"
    return f"deposited {e.get('amount', 0):g} {e.get('asset', '')} into Tornado Cash: {e.get('pool_name', '')}; {what} (heuristic)"


def candidate_line(c: dict) -> str:
    o = c["other"]
    best = c["methods"][0]["method"] if c["methods"] else "time order"
    return (f"possible withdrawal of this deposit to {o.get('recipient', '?')}, {o.get('tx', '')} "
            f"(heuristic: {best}, {c['confidence']})")


def finding(sender: str, item: dict, symbol: str = "ETH") -> Dict:
    """A trace finding for one deposit: kind heuristic, never a label, risk 0."""
    from chainrecon import heuristics
    cands = item["candidates"]
    top = cands[0] if cands else None
    f = {"address": sender, "type": "tornado-deposit", "label": summary_line(item), "risk": 0,
         "pool": item["event"]["pool"], "deposit_tx": item["event"]["tx"],
         "value_reached": item["event"].get("amount"), "symbol": symbol, "tx_count": 1,
         "confidence": top["confidence"] if top else "low",
         "candidates": [{"tx": c["other"].get("tx"), "recipient": c["other"].get("recipient"),
                         "confidence": c["confidence"], "methods": [m["method"] for m in c["methods"]]}
                        for c in cands]}
    return heuristics.mark(f, (top["methods"][0]["method"] if top and top["methods"] else "tornado-fifo"))
