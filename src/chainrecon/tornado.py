"""Tornado Cash deposit↔withdrawal linking (add-tornado-linking, phase-4 item 4.13).

Tornado Cash pools break the on-chain link between a deposit and a withdrawal.
Users often leak it anyway; the methods here name such leaks (Tutela, arXiv
2201.06811v1 §6; UZH, arXiv 2510.09433v1 §IV). A link is a probability about a
person's privacy, so every result is a `heuristic` lead with its method and
confidence, never a label (design.md decisions 4 and 9).

Pool events come from Etherscan `getLogs` into a local table (`tornado sync`);
everything else reads that table only.
"""
from typing import Dict, List, Optional

# keccak256 of the event signatures, as the pools emit them (checked 2026-11-25)
DEPOSIT_TOPIC = "0xa945e51eec50ab98c161376f0db4cf2aeba3ec92755fe2fcd388bdbbb80ff196"      # Deposit(bytes32,uint32,uint256)
WITHDRAWAL_TOPIC = "0xe9e508bad6d4c3227e881ca19068f099da81b5164dd6d62b2eaf1e8bc6c34931"   # Withdrawal(address,bytes32,address,uint256)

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

# Contracts users call to deposit into and withdraw from the pools; a
# transaction's sender is read from their txlist (decision 2)
ROUTERS: List[Dict] = [
    {"chain": "eth", "address": "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b", "name": "router"},
    {"chain": "eth", "address": "0x722122df12d4e14e13ac3b6895a86e84145b6967", "name": "proxy"},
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
TXLIST_PAGE = 10_000        # Etherscan's largest txlist page

NOT_SYNCED = "pool events not synced: run chainrecon tornado sync"


class Capped(Exception):
    """The run reached --max-requests (raised before the request that would exceed it)."""


def _int(v) -> int:
    v = str(v or "0")
    return int(v, 16) if v.startswith("0x") else int(v)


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


def _pool_arg(tx: dict) -> Optional[str]:
    """The pool a router call names as its first argument, if it is one of ours."""
    inp = str(tx.get("input") or "")
    if len(inp) < 74:
        return None
    a = _addr(inp[10:74])
    return a if pool(a, "eth") else None


def senders_from(txs: List[dict], contract: str) -> List[dict]:
    """Senders of successful transactions to CONTRACT that concern one of our pools:
    any call to a pool itself, or a router call whose first argument is a pool."""
    out = []
    direct = pool(contract, "eth") is not None
    for t in txs:
        if str(t.get("isError", "0")) != "0" or str(t.get("to", "")).lower() != contract:
            continue
        if direct or _pool_arg(t):
            out.append({"tx": str(t["hash"]).lower(), "sender": str(t["from"]).lower(),
                        "block": _int(t.get("blockNumber")), "via": contract})
    return out


def _sender_sources(chain: str) -> List[Dict]:
    return [dict(r) for r in ROUTERS if r["chain"] == chain] + \
           [{"chain": p["chain"], "address": p["address"], "name": p["name"] + " pool"} for p in POOLS
            if p["chain"] == chain]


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
                    current = (p["name"] + " pool events", last + 1)
                    say(f"{p['name']} pool: {n:,} events stored, block {last:,} of {to_block:,}")
            rep["events"][p["name"]] = n
        for src in _sender_sources(chain):
            cur = store.tornado_cursor(chain, src["address"], "senders")
            frm = 0 if cur is None else cur + 1
            current = (src["name"] + " senders", frm)
            n = 0
            while frm <= to_block:
                tick()
                txs = etherscan.get_txs(src["address"], chain, limit=TXLIST_PAGE, sort="asc",
                                        startblock=frm, endblock=to_block, cache=False)
                full = len(txs) >= TXLIST_PAGE
                if full:
                    top = _int(txs[-1].get("blockNumber"))
                    keep = [t for t in txs if _int(t.get("blockNumber")) < top]
                    if not keep:
                        raise etherscan.EtherscanError(
                            f"block {top:,} has {TXLIST_PAGE:,}+ transactions to {src['address']}; cannot page it")
                    txs, last = keep, top - 1
                else:
                    last = to_block
                got = senders_from(txs, src["address"])
                store.tornado_save_senders(chain, src["address"], got, last)
                n += len(got)
                frm = last + 1
                current = (src["name"] + " senders", frm)
                say(f"{src['name']}: {n:,} senders stored, block {last:,} of {to_block:,}")
                if not full:
                    break
            rep["senders"][src["name"]] = n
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
