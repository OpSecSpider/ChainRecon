"""A Cosmos EVM chain's own Cosmos REST API (spec xrplevm-cosmos-side).

XRPL EVM is a Cosmos EVM chain: one key moves coins both as EVM transactions (read
from the Blockscout explorer) and as Cosmos messages — bank sends, IBC transfers —
which the explorer does not list. This module asks the chain's Cosmos REST API
(`config.KEYLESS_EVM_APIS[chain]["cosmos"]["rest"]`, cosmos-api.xrplevm.org) for:

  * the transactions of an account's `ethm1…` spelling (`/cosmos/tx/v1beta1/txs`,
    two event queries: sent by it, coins received by it), newest first, paged;
  * an IBC channel's counterparty chain id (its client state) and the open
    transfer channels;
  * the trace of an `ibc/…` denom.

Keyless. What is sent: the `ethm1…` address, channel ids, denom hashes. Requests
are paced 0.5 s apart (no published limit). An error is raised naming the host and
never cached (add-xrpl-evm-cosmos-side decisions 1, 10).
"""
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from chainrecon import config
from chainrecon.fetchers import http

PAGE = 100                  # rows per tx-search page
MAX_PAGES = 10              # per query, address and command (decision 10)
INTERVAL = 0.5
STATIC_TTL = 30 * 24 * 3600         # channel client states and denom traces
EVM_MSG = "/cosmos.evm.vm.v1.MsgEthereumTx"


class CosmosError(RuntimeError):
    pass


def api(chain: str) -> Optional[Dict]:
    """The chain's Cosmos-side settings, or None for a chain without one."""
    c = (config.KEYLESS_EVM_APIS.get(chain) or {}).get("cosmos")
    return c if c and c.get("rest") else None


def base_url(chain: str) -> str:
    return api(chain)["rest"].rstrip("/")


def host(chain: str) -> str:
    return urlparse(base_url(chain)).netloc


def _get(chain: str, path: str, params: Optional[Dict] = None, *, ttl: int = 0) -> Dict:
    """One GET. ttl=0: not cached (histories go to the store). Errors name the host
    and are never cached: a non-200, a timeout, or a gRPC error body ({code, message})."""
    h = host(chain)
    http.MIN_INTERVAL.setdefault(h, INTERVAL)
    try:
        data = http.request_json(base_url(chain) + path, params, ttl=ttl or 1,
                                 cache=bool(ttl), timeout=60, retries=2)
    except http.RateLimited:
        raise CosmosError(f"{h} rate limit reached; the Cosmos side of {chain} could not be read now — "
                          "it is not that the account has no Cosmos-side moves") from None
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        said = ""
        try:
            said = str((e.response.json() or {}).get("message") or "")[:120]
        except (ValueError, AttributeError):
            pass
        raise CosmosError(f"{h} answered HTTP {code}" + (f": {said}" if said else "")) from None
    except (requests.RequestException, ValueError) as e:
        raise CosmosError(config.redact(f"{h} request failed: {type(e).__name__}")) from None
    if not isinstance(data, dict) or "__status__" in data:
        raise CosmosError(f"{h} answered HTTP {(data or {}).get('__status__', '?')}")
    if data.get("code") and data.get("message") is not None and "tx_responses" not in data:
        raise CosmosError(f"{h} answered: {str(data.get('message'))[:120]}")
    return data


# The chain's REST and RPC hosts each balance over nodes whose indexes differ (2026-12-04:
# 55 or 42 transactions, 38 or 27 blocks for one query; the shorter node lacks what is
# older than about height 3.2M). Newest first, both list the same newest entries and the
# shorter one ends early. So every search first learns the largest total (a one-entry
# page asked until two totals differ, at most PROBE_TRIES times), then pages, asking a
# page again (at most PROBE_TRIES times) while it ends short of that total
# (add-xrpl-evm-block-payouts decision 8).
PROBE_TRIES = 4


def _paged(ask, size: int, pages: int, key=None, known: Optional[set] = None) -> Tuple[List[Dict], Dict]:
    """Entries of one search, newest first. `ask(page, per_page)` gives (entries, total).
    Stops at the largest total seen, at an entry whose `key` is in `known` (an earlier
    read has the rest; met_known), or after `pages` pages (cut). info: pages, asks,
    total, cut, met_known, short (a page still short of the total after its retries)."""
    known = known or set()
    info = {"pages": 0, "asks": 0, "total": None, "cut": False, "met_known": False, "short": False}
    first = None
    for _ in range(PROBE_TRIES):
        _, total = ask(1, 1)
        info["asks"] += 1
        if total is not None:
            info["total"] = max(info["total"] or 0, total)
        if first is None:
            first = total
        elif total != first:
            break                       # both nodes have answered
    out: List[Dict] = []
    page = 1
    while True:
        best: List[Dict] = []
        for _ in range(PROBE_TRIES):
            got, total = ask(page, size)
            info["asks"] += 1
            if total is not None:
                info["total"] = max(info["total"] or 0, total)
            if len(got) > len(best):
                best = got
            want = size if info["total"] is None else min(size, max(0, info["total"] - (page - 1) * size))
            if len(best) >= want:
                break
        info["pages"] += 1
        want = size if info["total"] is None else min(size, max(0, info["total"] - (page - 1) * size))
        if len(best) < want:
            info["short"] = True
        for t in best:
            if key is not None and key(t) in known:
                info["met_known"] = True        # newest first: the rest is older, stored
                break
            out.append(t)
        if info["met_known"] or len(best) < size:
            break
        if info["total"] is not None and page * size >= info["total"]:
            break
        if info["pages"] >= pages:
            info["cut"] = True
            break
        page += 1
    return out, info


def _int(x) -> Optional[int]:
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _search(chain: str, query: str, known: set, pages: int) -> Tuple[List[Dict], Dict]:
    """Transactions matching `query`, newest first (see `_paged`)."""
    def ask(page, limit):
        data = _get(chain, "/cosmos/tx/v1beta1/txs",
                    {"query": query, "limit": limit, "page": page, "order_by": "ORDER_BY_DESC"})
        return [t for t in (data.get("tx_responses") or []) if isinstance(t, dict)], _int(data.get("total"))
    return _paged(ask, PAGE, pages, key=lambda t: t.get("txhash"), known=known)


QUERIES = (("sent", "message.sender"), ("recv", "transfer.recipient"))


def account_txs(chain: str, cosmos_address: str, known: Optional[set] = None,
                pages: int = MAX_PAGES, totals: Optional[Dict] = None) -> Tuple[List[Dict], Dict]:
    """Cosmos transactions sent by the account or paying it, merged by hash, newest
    first. `known` hashes stop a query (incremental read) only when `totals` holds that
    query's total from a complete earlier read, and only if that total plus what is new
    reaches today's total; otherwise the query is read in full, so entries an earlier
    read missed (a shorter node answered) are taken in. info: pages, asks, cut, totals
    (per query; None when the read was cut or short)."""
    known = known or set()
    totals = totals or {}
    merged: Dict[str, Dict] = {}
    info = {"pages": 0, "asks": 0, "cut": False, "totals": {}}
    for name, field in QUERIES:
        q = f"{field}='{cosmos_address}'"
        prev = totals.get(name)
        txs, i = _search(chain, q, known if prev is not None else set(), pages)
        info["pages"] += i["pages"]
        info["asks"] += i["asks"]
        if i["met_known"] and i["total"] is not None and prev + len(txs) < i["total"]:
            txs, i = _search(chain, q, set(), pages)          # older entries were missed
            info["pages"] += i["pages"]
            info["asks"] += i["asks"]
        info["cut"] = info["cut"] or i["cut"]
        info["totals"][name] = None if (i["cut"] or i["short"]) else i["total"]
        for t in txs:
            merged.setdefault(t.get("txhash"), t)
    rows = sorted(merged.values(), key=lambda t: int(t.get("height") or 0), reverse=True)
    return rows, info


def channel_chain(chain: str, channel: str) -> Optional[str]:
    """The counterparty chain id of a transfer channel (its client state), cached 30 days."""
    if not channel or not channel.startswith("channel-") or not channel[8:].isdigit():
        return None
    data = _get(chain, f"/ibc/core/channel/v1/channels/{channel}/ports/transfer/client_state", ttl=STATIC_TTL)
    cid = ((data.get("identified_client_state") or {}).get("client_state") or {}).get("chain_id")
    return str(cid)[:64] if cid else None


def transfer_channels(chain: str) -> List[Dict]:
    """Open transfer channels: [{channel, counterparty_channel}], cached 30 days."""
    data = _get(chain, "/ibc/core/channel/v1/channels", {"pagination.limit": 200}, ttl=STATIC_TTL)
    out = []
    for c in data.get("channels") or []:
        if c.get("port_id") == "transfer" and c.get("state") == "STATE_OPEN":
            out.append({"channel": c.get("channel_id"),
                        "counterparty_channel": (c.get("counterparty") or {}).get("channel_id")})
    return out


def denom_trace(chain: str, ibc_denom: str) -> Optional[Dict]:
    """{base, path} of an `ibc/HASH` denom, cached 30 days; None when unknown."""
    h = ibc_denom.split("/", 1)[-1] if ibc_denom.startswith("ibc/") else ""
    if not h or not all(c in "0123456789ABCDEFabcdef" for c in h):
        return None
    data = _get(chain, f"/ibc/apps/transfer/v1/denoms/{h}", ttl=STATIC_TTL)
    d = data.get("denom") or {}
    base = d.get("base")
    if not base:
        return None
    path = "/".join(f"{t.get('port_id')}/{t.get('channel_id')}" for t in d.get("trace") or [])
    return {"base": str(base)[:120], "path": path[:120]}


# ---------------------------------------------------------------- block events (CometBFT RPC)
# Coins paid without a transaction — a governance deposit refunded, a matured
# undelegation, a community-pool spend — move only in a block's end events. The
# chain's CometBFT RPC (`cosmos.rpc`, cosmos-rpc.xrplevm.org, keyless) indexes them:
# `block_search` finds the blocks whose finalize events transfer coins to or from an
# account, `block_results` gives those events (add-xrpl-evm-block-payouts). Sent: the
# `ethm1…` address and block heights. Errors name the host and are never cached.

BLOCK_PAGE = 100            # blocks per search page (the RPC's maximum)
BLOCK_PAGES = 5             # per query, address and command (decision 1)
MAX_BLOCKS = 100            # block_results per address and command (decision 2)


class BlockUnavailable(CosmosError):
    """The node no longer holds this block's results (pruned); asked again next run."""


def rpc_url(chain: str) -> Optional[str]:
    c = api(chain) or {}
    return c.get("rpc", "").rstrip("/") or None


def rpc_host(chain: str) -> str:
    return urlparse(rpc_url(chain) or "").netloc


def _rpc(chain: str, method: str, params: Dict) -> Dict:
    """One CometBFT RPC GET (`/<method>?…`), the JSON-RPC `result`. An error answer
    (HTTP 500 with {error: {data}}), a timeout or a body without `result` raises
    CosmosError naming the host; "height N is not available" raises BlockUnavailable."""
    h = rpc_host(chain)
    http.MIN_INTERVAL.setdefault(h, INTERVAL)
    try:
        data = http.request_json(f"{rpc_url(chain)}/{method}", params, ttl=1, cache=False,
                                 timeout=60, retries=2)
    except http.RateLimited:
        raise CosmosError(f"{h} rate limit reached; block events of {chain} could not be read now") from None
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else "?"
        said = ""
        try:
            err = (e.response.json() or {}).get("error") or {}
            said = str(err.get("data") or err.get("message") or "")[:160]
        except (ValueError, AttributeError):
            pass
        if "is not available" in said:
            raise BlockUnavailable(f"{h}: {said}") from None
        raise CosmosError(f"{h} answered HTTP {code}" + (f": {said}" if said else "")) from None
    except (requests.RequestException, ValueError) as e:
        raise CosmosError(config.redact(f"{h} request failed: {type(e).__name__}")) from None
    if not isinstance(data, dict) or not isinstance(data.get("result"), dict):
        status = (data or {}).get("__status__", "?") if isinstance(data, dict) else "?"
        raise CosmosError(f"{h} answered without a result (HTTP {status})")
    return data["result"]


def block_search(chain: str, query: str, stop_height: int = 0,
                 pages: int = BLOCK_PAGES) -> Tuple[List[Dict], Dict]:
    """Blocks whose finalize events match `query`, newest first: [{height, time}],
    stopping at a block not above `stop_height`, at the largest total, or after `pages`
    pages (info cut); see `_paged` for the differing nodes."""
    def ask(page, per_page):
        res = _rpc(chain, "block_search", {"query": f'"{query}"', "page": page,
                                           "per_page": per_page, "order_by": '"desc"'})
        out = []
        for b in res.get("blocks") or []:
            head = ((b or {}).get("block") or {}).get("header") or {} if isinstance(b, dict) else {}
            h = _int(head.get("height"))
            if h:
                out.append({"height": h, "time": str(head.get("time") or "")[:40]})
        return out, _int(res.get("total_count"))
    got, info = _paged(ask, BLOCK_PAGE, pages)
    out = []
    for b in got:
        if b["height"] <= stop_height:
            break
        out.append(b)
    return out, info


def account_blocks(chain: str, cosmos_address: str, stop_height: int = 0,
                   pages: int = BLOCK_PAGES) -> Tuple[List[Dict], Dict]:
    """Blocks whose end events transfer coins to or from the account, merged, newest
    first, above `stop_height`. info: pages, asks, cut (a search stopped at its page cap
    or ended short of its total). The reader searches in full on every read (stop_height
    0) (decision 4)."""
    merged: Dict[int, Dict] = {}
    info = {"pages": 0, "asks": 0, "cut": False}
    for q in (f"transfer.recipient='{cosmos_address}'", f"transfer.sender='{cosmos_address}'"):
        got, i = block_search(chain, q, stop_height, pages)
        info["pages"] += i["pages"]
        info["asks"] += i["asks"]
        info["cut"] = info["cut"] or i["cut"] or i["short"]
        for b in got:
            merged.setdefault(b["height"], b)
    return sorted(merged.values(), key=lambda b: b["height"], reverse=True), info


UNAVAILABLE_TRIES = 3       # the RPC balances over nodes that keep different history


def block_events(chain: str, height: int) -> List[Dict]:
    """The finalize (begin/end block) events of one block. The host balances over
    nodes of different depth (2026-12-04: one keeps every block, one from 3199201),
    so a block one node no longer holds is asked again, up to UNAVAILABLE_TRIES."""
    for attempt in range(UNAVAILABLE_TRIES):
        try:
            res = _rpc(chain, "block_results", {"height": int(height)})
            break
        except BlockUnavailable:
            if attempt == UNAVAILABLE_TRIES - 1:
                raise
    evs = res.get("finalize_block_events")
    if evs is None:     # an older CometBFT spells them apart
        evs = (res.get("begin_block_events") or []) + (res.get("end_block_events") or [])
    return [e for e in evs if isinstance(e, dict)]
