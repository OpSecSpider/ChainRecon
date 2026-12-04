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


def _search(chain: str, query: str, known: set, pages: int) -> Tuple[List[Dict], Dict]:
    """Newest first, page by page, until `total`, a page holding a known hash (an
    earlier read has the rest), or `pages`. Returns (tx_responses, info)."""
    out: List[Dict] = []
    info = {"pages": 0, "total": None, "cut": False, "met_known": False}
    page = 1
    while True:
        data = _get(chain, "/cosmos/tx/v1beta1/txs",
                    {"query": query, "limit": PAGE, "page": page, "order_by": "ORDER_BY_DESC"})
        info["pages"] += 1
        try:
            info["total"] = int(data.get("total") or 0)
        except (TypeError, ValueError):
            info["total"] = None
        got = [t for t in (data.get("tx_responses") or []) if isinstance(t, dict)]
        for t in got:
            if t.get("txhash") in known:
                info["met_known"] = True        # newest first: the rest is older, stored
                break
            out.append(t)
        if info["met_known"] or len(got) < PAGE:
            break
        if info["total"] is not None and page * PAGE >= info["total"]:
            break
        if info["pages"] >= pages:
            info["cut"] = True
            break
        page += 1
    return out, info


def account_txs(chain: str, cosmos_address: str, known: Optional[set] = None,
                pages: int = MAX_PAGES) -> Tuple[List[Dict], Dict]:
    """Cosmos transactions sent by the account or paying it, merged by hash, newest
    first; `known` hashes stop each query (incremental read). info: pages read, cut
    (a query stopped at `pages`)."""
    known = known or set()
    merged: Dict[str, Dict] = {}
    info = {"pages": 0, "cut": False}
    for q in (f"message.sender='{cosmos_address}'", f"transfer.recipient='{cosmos_address}'"):
        txs, i = _search(chain, q, known, pages)
        info["pages"] += i["pages"]
        info["cut"] = info["cut"] or i["cut"]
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
    stopping at a block not above `stop_height` (an earlier read has the rest), at the
    last page, or after `pages` pages (info cut)."""
    out: List[Dict] = []
    info = {"pages": 0, "total": None, "cut": False}
    page = 1
    while True:
        res = _rpc(chain, "block_search", {"query": f'"{query}"', "page": page,
                                           "per_page": BLOCK_PAGE, "order_by": '"desc"'})
        info["pages"] += 1
        try:
            info["total"] = int(res.get("total_count") or 0)
        except (TypeError, ValueError):
            info["total"] = None
        got = [b for b in (res.get("blocks") or []) if isinstance(b, dict)]
        met = False
        for b in got:
            head = (b.get("block") or {}).get("header") or {}
            try:
                height = int(head.get("height") or 0)
            except (TypeError, ValueError):
                continue
            if height <= stop_height:
                met = True
                break
            out.append({"height": height, "time": str(head.get("time") or "")[:40]})
        if met or len(got) < BLOCK_PAGE:
            break
        if info["total"] is not None and page * BLOCK_PAGE >= info["total"]:
            break
        if info["pages"] >= pages:
            info["cut"] = True
            break
        page += 1
    return out, info


def account_blocks(chain: str, cosmos_address: str, stop_height: int = 0,
                   pages: int = BLOCK_PAGES) -> Tuple[List[Dict], Dict]:
    """Blocks whose end events transfer coins to or from the account, merged, newest
    first, above `stop_height`. info: pages, cut. The reader searches in full each
    time (stop_height 0): the host's nodes index different depths, so one answer can
    lack old blocks another has (decision 4)."""
    merged: Dict[int, Dict] = {}
    info = {"pages": 0, "cut": False}
    for q in (f"transfer.recipient='{cosmos_address}'", f"transfer.sender='{cosmos_address}'"):
        got, i = block_search(chain, q, stop_height, pages)
        info["pages"] += i["pages"]
        info["cut"] = info["cut"] or i["cut"]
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
