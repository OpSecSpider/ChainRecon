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
