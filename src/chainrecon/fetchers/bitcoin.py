"""UTXO chains — Bitcoin, Litecoin, Dogecoin, Bitcoin Cash — with no API key required.

Bitcoin reads mempool.space and Litecoin its twin litecoinspace.org (both
Esplora). Dogecoin has no public Esplora, so it reads BlockCypher, whose
answers are turned into the same shape; its free tier allows about 100
requests an hour, which is enough for a check and a few hops of tracing.
Bitcoin Cash reads Haskoin's public server (api.haskoin.com, or
CHAINRECON_HASKOIN_URL), also turned into Esplora's shape; every Bitcoin Cash
address is handled as its prefixed CashAddr (addresses.bch_cashaddr).

These chains use the UTXO model, not accounts: a transaction consumes previous
outputs and creates new ones, so there is no single "from" or "to". To fit the
same tracing engine used for EVM chains, transactions are normalized into
directional transfer rows:

  * if our address signed an input, each output that isn't ours is an outflow
    (outputs back to ourselves are change and are skipped);
  * otherwise, outputs paying us are inflows, attributed to the first input.

UTXO chains also enable the strongest clustering heuristic in blockchain
forensics: common-input-ownership. If several addresses sign inputs of the
same transaction, one party almost certainly controls all of them.
"""
import datetime as dt
import sys
from typing import List, Dict, Optional, Tuple

import requests

from chainrecon import chainflip, coinjoin, deadend, thorchain
from chainrecon.config import redact

NETWORKS = {
    "btc": {"name": "Bitcoin", "symbol": "BTC", "api": "esplora", "base": "https://mempool.space/api",
            "host": "mempool.space"},
    "ltc": {"name": "Litecoin", "symbol": "LTC", "api": "esplora", "base": "https://litecoinspace.org/api",
            "host": "litecoinspace.org"},
    "doge": {"name": "Dogecoin", "symbol": "DOGE", "api": "blockcypher",
             "base": "https://api.blockcypher.com/v1/doge/main", "host": "BlockCypher"},
    "bch": {"name": "Bitcoin Cash", "symbol": "BCH", "api": "haskoin",
            "base": "https://api.haskoin.com/bch", "host": "Haskoin (api.haskoin.com)",
            "env": "CHAINRECON_HASKOIN_URL"},
}
UTXO_CHAINS = set(NETWORKS)
BASE = NETWORKS["btc"]["base"]
SATS = 100_000_000          # satoshis, litoshis and koinus alike
BLOCKCYPHER_MAX_TXS = 200   # history read per Dogecoin address: the free tier is ~100 calls an hour
HASKOIN_PAGE = 100          # transactions per Haskoin call (full transactions: ~100 kB a page)
HASKOIN_MAX_OFFSET = 50_000 # Haskoin refuses a larger offset ("offset exceeded")
LIGHTNING_INDEX = "https://mempool.space/api/v1/lightning/channels/txids"
LIGHTNING_BATCH = 150       # txids per call (mempool backend channels.routes.ts)
WARNINGS: List[str] = []    # non-fatal problems of this run, newest last


class BitcoinError(RuntimeError):
    pass


def _net(chain: str) -> dict:
    if chain not in NETWORKS:
        raise BitcoinError(f"not a UTXO chain: {chain}")
    return NETWORKS[chain]


def _base(chain: str) -> str:
    """The chain's API base: its own-endpoint variable when set, else the default."""
    n = _net(chain)
    if n.get("env"):
        from chainrecon import config
        own = (config.env(n["env"]) or "").strip().rstrip("/")
        if own:
            return own
    return n["base"]


def norm(address: str, chain: str) -> str:
    """The spelling the chain's API answers in: the prefixed CashAddr on Bitcoin Cash."""
    if chain == "bch":
        from chainrecon import addresses
        return addresses.bch_cashaddr(address) or address
    return address


def _get(path: str, timeout: int = 30, chain: str = "btc", params: Optional[dict] = None):
    """Cached, throttled GET against the chain's explorer API."""
    from chainrecon.fetchers import http
    n = _net(chain)
    try:
        data = http.request_json(f"{_base(chain)}{path}", params or {}, timeout=timeout)
    except http.RateLimited as e:
        raise BitcoinError(str(e) + (" (BlockCypher's free tier allows about 100 requests an hour)"
                                     if n["api"] == "blockcypher" else ""))
    except requests.HTTPError as e:
        code = getattr(e.response, "status_code", 0) or 0
        if n["api"] == "haskoin" and code >= 500:
            raise BitcoinError(f"{n['host']} is unavailable (HTTP {code}); its public server is "
                               "also Haskoin's test bench and may be restarting — try again later, "
                               "or set CHAINRECON_HASKOIN_URL to your own haskoin-store. "
                               "The address was not read; it is not empty.") from None
        raise BitcoinError(redact(f"{n['host']} request failed: {e}")) from None
    except requests.RequestException as e:
        raise BitcoinError(redact(f"{n['host']} request failed: {e}")) from None
    except ValueError as e:
        raise BitcoinError(redact(f"bad response from {n['host']}: {e}")) from None
    if isinstance(data, dict) and "__status__" in data:
        if data["__status__"] == 400:
            raise BitcoinError(f"{n['name']} address rejected by {n['host']} — check it is "
                               "exact (these addresses are case-sensitive).")
        raise BitcoinError(f"Address not found on the {n['name']} chain.")
    return data


def stats(address: str, chain: str = "btc") -> Dict:
    """Authoritative totals straight from the chain index.

    These are the numbers our own parsing must agree with — the reference for
    checking that a trace didn't miscount or silently miss history.
    """
    address = norm(address, chain)
    if _net(chain)["api"] == "haskoin":
        d = _get(f"/address/{address}/balance", chain=chain)
        recv = (d.get("received") or 0) / SATS
        bal = ((d.get("confirmed") or 0) + (d.get("unconfirmed") or 0)) / SATS
        return {"received": recv, "sent": recv - bal, "balance": bal,
                "tx_count": d.get("txs") or 0, "funded_outputs": None}
    if _net(chain)["api"] == "blockcypher":
        d = _get(f"/addrs/{address}/balance", chain=chain)
        recv, sent = (d.get("total_received") or 0) / SATS, (d.get("total_sent") or 0) / SATS
        return {"received": recv, "sent": sent, "balance": recv - sent,
                "tx_count": d.get("final_n_tx") or d.get("n_tx") or 0, "funded_outputs": None}
    d = _get(f"/address/{address}", chain=chain)
    cs = d.get("chain_stats", {}) or {}
    ms = d.get("mempool_stats", {}) or {}
    recv = (cs.get("funded_txo_sum", 0) + ms.get("funded_txo_sum", 0)) / SATS
    sent = (cs.get("spent_txo_sum", 0) + ms.get("spent_txo_sum", 0)) / SATS
    return {
        "received": recv,
        "sent": sent,
        "balance": recv - sent,
        "tx_count": (cs.get("tx_count", 0) + ms.get("tx_count", 0)),
        "funded_outputs": (cs.get("funded_txo_count", 0) + ms.get("funded_txo_count", 0)),
    }


def balance(address: str, chain: str = "btc") -> float:
    return stats(address, chain)["balance"]


def _bc_time(tx: dict) -> int:
    s = tx.get("confirmed") or tx.get("received") or ""
    try:
        return int(dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
    except ValueError:
        return 0


def _from_blockcypher(tx: dict) -> dict:
    """A BlockCypher transaction in Esplora's shape, so one parser serves every chain."""
    first = lambda xs: (xs or [None])[0]
    return {
        "txid": tx.get("hash", ""),
        "status": {"block_time": _bc_time(tx)},
        "vin": [_bc_in(i, first) for i in tx.get("inputs") or []],
        "vout": [_bc_out(o, first) for o in tx.get("outputs") or []],
    }


def _bc_in(i: dict, first) -> dict:
    """One BlockCypher input. A coinbase input (newly mined coins) has `output_index`
    -1 and no address or value; it is marked as Esplora marks it, with its script,
    so the block reward and its pool tag are read (spec mining-pools)."""
    if i.get("output_index") == -1:
        return {"is_coinbase": True, "scriptsig": i.get("script") or "", "prevout": None}
    addr = first(i.get("addresses"))
    return {"prevout": {"scriptpubkey_address": addr, "value": i.get("output_value") or 0,
                        **({} if addr else {"scriptpubkey_type": _bc_type(i.get("script_type"))})}}


# BlockCypher's script types of entries it gives no address for (spec script-outputs).
# BlockCypher names a P2PK key by its derived P2PKH address and indexes it there, so
# such outputs keep that address: its own totals count them (add-fix-addressless-scripts
# design, "BlockCypher").
_BC_TYPES = {"pay-to-pubkey": "p2pk", "pay-to-multi-pubkey-hash": "multisig", "null-data": "op_return"}


def _bc_type(script_type: Optional[str]) -> str:
    return _BC_TYPES.get(script_type or "", "nonstandard")


def _bc_out(o: dict, first) -> dict:
    """One BlockCypher output; a null-data output keeps its text (THORChain memos)."""
    out = {"scriptpubkey_address": first(o.get("addresses")), "value": o.get("value") or 0}
    if not out["scriptpubkey_address"]:
        out["scriptpubkey_type"] = _bc_type(o.get("script_type"))
    if o.get("script_type") == "null-data":
        out["scriptpubkey_type"] = "null-data"
        if o.get("data_string"):
            out["data_string"] = o["data_string"]
        elif o.get("data_hex"):
            out["scriptpubkey_asm"] = "OP_RETURN " + str(o["data_hex"])
    return out


def _op_return_hex(script_hex: str) -> Optional[str]:
    """The data pushed by an OP_RETURN script (hex), or None if it is not one."""
    try:
        b = bytes.fromhex(script_hex or "")
    except ValueError:
        return None
    if not b or b[0] != 0x6a:
        return None
    i, data = 1, b""
    while i < len(b):
        op = b[i]
        i += 1
        if 1 <= op <= 0x4b:
            n = op
        elif op in (0x4c, 0x4d, 0x4e):
            w = {0x4c: 1, 0x4d: 2, 0x4e: 4}[op]
            n = int.from_bytes(b[i:i + w], "little")
            i += w
        else:
            continue                    # OP_0 and other opcodes push nothing we keep
        data += b[i:i + n]
        i += n
    return data.hex()


def _script_type(script_hex: str) -> str:
    """The type of an output script that has no address, in Esplora's words:
    a 33- or 65-byte key push and OP_CHECKSIG is `p2pk`, a script ending in
    OP_CHECKMULTISIG is `multisig`, one starting with OP_RETURN is `op_return`,
    anything else `nonstandard` (spec script-outputs)."""
    try:
        b = bytes.fromhex(script_hex or "")
    except ValueError:
        return "nonstandard"
    if (len(b) == 35 and b[0] == 0x21 or len(b) == 67 and b[0] == 0x41) and b[-1] == 0xac:
        return "p2pk"
    if b and b[0] == 0x6a:
        return "op_return"
    if len(b) > 1 and b[-1] == 0xae and 0x51 <= b[0] <= 0x60:
        return "multisig"
    return "nonstandard"


def _from_haskoin(tx: dict) -> dict:
    """A Haskoin transaction in Esplora's shape, so one parser serves every chain.

    Inputs carry their address and value already; a coinbase input is marked as
    Esplora marks it; an OP_RETURN output keeps its data (THORChain memos). The
    BCH value of an output carrying CashTokens counts; the tokens are not read."""
    block = tx.get("block") or {}
    vin = []
    for i in tx.get("inputs") or []:
        if i.get("coinbase"):
            vin.append({"is_coinbase": True, "scriptsig": i.get("sigscript") or "", "prevout": None})
        else:
            prev = {"scriptpubkey_address": i.get("address"), "value": i.get("value") or 0}
            if not prev["scriptpubkey_address"]:
                prev["scriptpubkey_type"] = _script_type(i.get("pkscript") or "")
            vin.append({"prevout": prev})
    vout = []
    for o in tx.get("outputs") or []:
        out = {"scriptpubkey_address": o.get("address"), "value": o.get("value") or 0}
        data = None if o.get("address") else _op_return_hex(o.get("pkscript") or "")
        if data is not None:
            out["scriptpubkey_type"] = "op_return"
            out["scriptpubkey_asm"] = "OP_RETURN " + data
            # the raw script too: the CashFusion marker is told by its push lengths
            out["scriptpubkey"] = o.get("pkscript") or ""
        elif not o.get("address"):
            out["scriptpubkey_type"] = _script_type(o.get("pkscript") or "")
        vout.append(out)
    confirmed = "height" in block
    return {"txid": tx.get("txid", ""),
            "status": {"confirmed": confirmed, "block_time": int(tx.get("time") or 0) if confirmed else 0},
            "vin": vin, "vout": vout}


def raw_txs(address: str, max_txs: int = 500, chain: str = "btc") -> List[dict]:
    """Transactions touching this address, paging back through history.

    The explorers return ~50 per call. A single page is not enough for
    investigations: famous addresses get spammed with dust, which pushes the
    transactions that actually matter out of the recent window. So we follow
    the cursor back until we have enough history.
    """
    out: List[dict] = []
    address = norm(address, chain)
    if _net(chain)["api"] == "haskoin":
        seen, offset = set(), 0
        while len(out) < max_txs:
            if offset >= HASKOIN_MAX_OFFSET:
                _warn(f"Bitcoin Cash history of {address} cut at {offset:,} transactions: "
                      "Haskoin does not page further back.")
                break
            batch = _get(f"/address/{address}/transactions/full", chain=chain,
                         params={"limit": HASKOIN_PAGE, "offset": offset})
            if not isinstance(batch, list) or not batch:
                break
            for t in batch:
                if t.get("txid") not in seen:
                    seen.add(t.get("txid"))
                    out.append(_from_haskoin(t))
            if len(batch) < HASKOIN_PAGE:
                break
            offset += len(batch)
        return out[:max_txs]
    if _net(chain)["api"] == "blockcypher":
        seen, before = set(), None
        while len(out) < max_txs:
            params = {"limit": 50, "txlimit": 500}      # txlimit: inputs/outputs per tx (default 20)
            if before is not None:
                params["before"] = before
            d = _get(f"/addrs/{address}/full", chain=chain, params=params)
            batch = [t for t in (d.get("txs") or []) if t.get("hash") not in seen]
            if not batch:
                break
            for t in batch:
                seen.add(t.get("hash"))
                out.append(_from_blockcypher(t))
            heights = [t.get("block_height") for t in batch if (t.get("block_height") or -1) > 0]
            if not d.get("hasMore") or not heights:
                break
            before = min(heights)
        return out[:max_txs]
    last: Optional[str] = None
    while len(out) < max_txs:
        path = f"/address/{address}/txs" if last is None \
            else f"/address/{address}/txs/chain/{last}"
        batch = _get(path, chain=chain)
        if not isinstance(batch, list) or not batch:
            break
        out.extend(batch)
        if len(batch) < 25:      # last page
            break
        nxt = batch[-1].get("txid")
        if not nxt or nxt == last:
            break
        last = nxt
    return out[:max_txs]


def _in_addrs(tx: dict) -> List[str]:
    out = []
    for v in tx.get("vin", []) or []:
        a = (v.get("prevout") or {}).get("scriptpubkey_address")
        if a:
            out.append(a)
    return out


# Inputs and outputs whose script has no address (P2PK, bare multisig, nonstandard,
# OP_RETURN carrying value) stand for this sentinel counterparty (spec script-outputs):
# they count in totals and `verify`, never as a counterparty, node or funder.
SCRIPT_PREFIX = "script:"
SCRIPT_TYPES = ("p2pk", "multisig", "op_return", "nonstandard")


def script_party(o: dict) -> str:
    """`script:<type>` for an input's prevout or an output without an address."""
    t = (o.get("scriptpubkey_type") or "").lower()
    return SCRIPT_PREFIX + (t if t in SCRIPT_TYPES else "nonstandard")


def is_script(party) -> bool:
    return isinstance(party, str) and party.startswith(SCRIPT_PREFIX)


def _in_pairs(tx: dict, scripts: bool = True):
    """(address, value) for every input — a UTXO tx can be funded by many parties.
    An input without an address with value is `script:<type>`, unless `scripts` is off."""
    for v in tx.get("vin", []) or []:
        p = v.get("prevout") or {}
        a = p.get("scriptpubkey_address")
        val = (p.get("value", 0) or 0) / SATS
        if a:
            yield a, val
        elif scripts and val > 0 and not v.get("is_coinbase"):
            yield script_party(p), val


def _out_pairs(tx: dict, scripts: bool = True):
    """(address, value) for every output; one without an address and with value is
    `script:<type>`, unless `scripts` is off. A zero-value memo makes no pair."""
    for o in tx.get("vout", []) or []:
        a = o.get("scriptpubkey_address")
        val = (o.get("value", 0) or 0) / SATS
        if a:
            yield a, val
        elif scripts and val > 0:
            yield script_party(o), val


def is_coinbase(tx: dict) -> bool:
    """A coinbase transaction: newly mined coins, no input from any address."""
    vin = tx.get("vin") or []
    return bool(vin) and bool((vin[0] or {}).get("is_coinbase"))


def _script_text(hexstr: str) -> str:
    """The printable ASCII of a coinbase script, where pools put their tag."""
    try:
        raw = bytes.fromhex(hexstr or "")
    except ValueError:
        return ""
    return "".join(chr(b) for b in raw if 32 <= b < 127)


def coinbase_pool(tx: dict, pools: Optional[List[dict]] = None, chain: str = "btc") -> str:
    """The pool that mined a coinbase transaction (add-bitcoinheist-and-mining-pools
    decision 4): first a pool whose tag occurs in the coinbase script, compared as
    literal text, case-insensitively — tags are untrusted and never compiled as
    patterns — then, on Bitcoin only, a pool one of whose payout addresses the
    transaction pays (the list's addresses are Bitcoin's; add-utxo-block-rewards
    decision 3); '' when neither."""
    if pools is None:
        from chainrecon.labels import bulk
        try:
            pools = bulk.mining_pools()
        except Exception:               # an unreadable labels database names no pool
            pools = []
    if not pools:
        return ""
    script = _script_text(((tx.get("vin") or [{}])[0] or {}).get("scriptsig", "")).lower()
    for p in pools:
        if any(tag and str(tag).lower() in script for tag in p.get("tags") or []):
            return p["name"]
    if chain != "btc":
        return ""
    paid = {a.lower() for a, _ in _out_pairs(tx, scripts=False)}
    for p in pools:
        if any(str(a).lower() in paid for a in p.get("addresses") or []):
            return p["name"]
    return ""


def _depth(limit: int, chain: str) -> int:
    """How many transactions of history to read for `limit` transfer rows."""
    depth = max(limit, 200)
    if _net(chain)["api"] == "blockcypher":
        depth = min(depth, BLOCKCYPHER_MAX_TXS)        # 4 calls of the ~100 an hour
    return depth


def change(address: str, limit: int = 1000, chain: str = "btc") -> Dict[str, float]:
    """What the address paid back to itself as change, over the same history
    `transfers` reads. Transfers leave change out — it is not money moving — but
    the chain's totals count it twice, so a check against them adds it back:
    in full to "received" (the change output is the address's), and in the
    address's share of the inputs to "sent" (when others funded the transaction
    too, only that share of what came back was the address's own spending)."""
    received = sent = 0.0
    address = norm(address, chain)
    for tx in raw_txs(address, max_txs=_depth(limit, chain), chain=chain):
        ins = list(_in_pairs(tx))
        mine_in = sum(v for a, v in ins if a == address)
        if mine_in <= 0:
            continue
        back = sum(v for a, v in _out_pairs(tx) if a == address)
        received += back
        sent += back * mine_in / sum(v for _, v in ins)
    return {"received": received, "sent": sent}


BCH_FORK_HEIGHT = 478_558
BCH_FORK_TIME = 1_501_611_136   # 1 August 2017: Bitcoin Cash's first own block


def prefork_note(rows: List[Dict]) -> str:
    """On Bitcoin Cash, history before the 2017 split is Bitcoin's too: say so when
    the rows read reach back that far; '' otherwise."""
    times = [r.get("timestamp") or 0 for r in rows or []]
    old = sum(1 for t in times if 0 < t < BCH_FORK_TIME)
    if not old:
        return ""
    return (f"{old} transfer{'s' if old != 1 else ''} read predate{'' if old != 1 else 's'} the Bitcoin Cash "
            f"split (block {BCH_FORK_HEIGHT:,}, 1 August 2017): that history is shared with Bitcoin, "
            "where the same address may hold the same coins' Bitcoin side.")


def _warn(text: str) -> None:
    WARNINGS.append(text)
    print(f"warning: {text}", file=sys.stderr)


def lightning_channels(txids: List[str]) -> Dict[str, set]:
    """Which outputs of `txids` mempool.space's Lightning index lists as channels.

    Returns {txid: {vout, ...}} (design.md decision 2). Only transaction ids
    are sent, in batches of at most LIGHTNING_BATCH, through the same cache and
    pacing as other mempool.space calls. Nothing is asked with --offline. A
    failed lookup is a warning and an empty answer: the outputs are then simply
    not recognised, it never fails the caller.
    """
    from chainrecon import chains
    from chainrecon.fetchers import http
    ids = list(dict.fromkeys(t for t in txids or [] if t))
    if not ids or chains.OFFLINE:
        return {}
    out: Dict[str, set] = {}
    for i in range(0, len(ids), LIGHTNING_BATCH):
        batch = ids[i:i + LIGHTNING_BATCH]
        try:
            data = http.request_json(LIGHTNING_INDEX, {"txId[]": batch},
                                     cache_key=LIGHTNING_INDEX + "?" + ",".join(batch))
        except (http.RateLimited, requests.RequestException, ValueError) as e:
            _warn(redact(f"mempool.space Lightning index lookup failed ({e}); "
                         "open channels are not recognised in this run"))
            return out
        if not isinstance(data, list):
            continue          # 400/404: none of these is a known channel
        for txid, entry in zip(batch, data):
            outs = (entry or {}).get("outputs") if isinstance(entry, dict) else None
            vouts = {int(k) for k, ch in (outs or {}).items() if ch and str(k).isdigit()}
            if vouts:
                out[txid] = vouts
    return out


def dead_end(address: str, txs: List[dict]) -> Optional[Dict]:
    """Is this Bitcoin address a Lightning channel or a Monero swap lock?

    First from how it was spent (`deadend.detect`); an address never spent
    whose P2WSH funding outputs the Lightning index lists is an open channel,
    confidence high (design.md decisions 1, 2).
    """
    found = deadend.detect(address, txs)
    if found:
        return found
    if any((v.get("prevout") or {}).get("scriptpubkey_address") == address
           for tx in txs for v in tx.get("vin") or []):
        return None           # spent with some other script: not a channel
    outs = [(tx.get("txid"), i) for tx in txs for i, o in enumerate(tx.get("vout") or [])
            if (o or {}).get("scriptpubkey_address") == address
            and o.get("scriptpubkey_type") == deadend.P2WSH and tx.get("txid")]
    if not outs:
        return None
    listed = lightning_channels([t for t, _ in outs])
    hits = [t for t, i in outs if i in listed.get(t, ())]
    if not hits:
        return None
    return {"method": deadend.LIGHTNING, "confidence": "high",
            "funding_txids": list(dict.fromkeys(hits)), "closing_txids": []}


def _script_mark(party: str) -> dict:
    """The kind and script type of a row whose counterparty is `script:<type>`."""
    if is_script(party):
        return {"kind": "script", "script_type": party[len(SCRIPT_PREFIX):]}
    return {}


def transfers(address: str, limit: int = 1000, chain: str = "btc") -> List[Dict]:
    """Normalized {from,to,value,timestamp,hash,symbol} rows.

    A UTXO transaction has no single sender: it can be funded by many inputs
    from different owners and pay many outputs. Attributing a whole transfer to
    the first input address — the naive shortcut — badly misreports
    consolidations, e.g. crediting one wallet with funds a hundred others
    supplied. So value is split in proportion to what each side actually
    contributed or received.
    """
    address = norm(address, chain)
    me = address
    sym = _net(chain)["symbol"]
    rows: List[Dict] = []
    txs = raw_txs(address, max_txs=_depth(limit, chain), chain=chain)
    # Is this address itself a door out of the chain (spec trace-dead-ends)?
    # Marked on every row of the address; values and kinds stay as they are.
    dead = dead_end(address, txs) if chain == "btc" else None
    for tx in txs:
        ts = int((tx.get("status") or {}).get("block_time") or 0)
        h = tx.get("txid", "")
        # A CoinJoin round is many owners mixing, not payments between them: its
        # rows keep their values (balances still reconcile) but carry kind
        # "coinjoin", which every counterparty view skips (spec coinjoin-detection).
        cj = coinjoin.detect(tx) if chain == "btc" else None
        mark = {"kind": "coinjoin", "coinjoin": cj["protocol"], "confidence": cj["confidence"],
                "denomination": cj["denomination"]} if cj else {}
        start = len(rows)
        # inputs and outputs without an address are script:<type> parties, so shares
        # and the fee are taken over the whole transaction (spec script-outputs)
        ins = list(_in_pairs(tx))
        outs = list(_out_pairs(tx))
        if is_coinbase(tx):
            # newly mined coins: no sender, so one row from the sentinel `coinbase`
            # with the pool that mined it (spec mining-pools), on every UTXO chain
            # (add-utxo-block-rewards); never a counterparty
            mine_out = sum(v for a, v in outs if a == me)
            if mine_out > 0:
                rows.append({"from": "coinbase", "to": me, "value": mine_out, "timestamp": ts,
                             "hash": h, "symbol": sym, "kind": "coinbase",
                             "pool": coinbase_pool(tx, chain=chain)})
            if len(rows) >= limit:
                break
            continue
        total_in = sum(v for _, v in ins)
        if total_in <= 0:
            continue

        if me in (a for a, _ in ins):
            # outgoing: our share of the inputs funds our share of each output
            mine_in = sum(v for a, v in ins if a == me)
            share = mine_in / total_in
            # The chain counts a spent output at full value; the recipient gets
            # less, because the miner fee comes out in between. Carry our share
            # of that fee so totals can be reconciled exactly rather than
            # hidden inside a tolerance.
            fee_share = (total_in - sum(v for _, v in outs)) * share
            # one row per recipient: several equal outputs to one address in one
            # transaction would otherwise be identical rows, and the store keeps one
            paid: Dict[str, float] = {}
            for a, v in outs:
                if a == me or v <= 0:
                    continue                      # change back to self
                paid[a] = paid.get(a, 0.0) + v
            for a, v in paid.items():
                rows.append({"from": me, "to": a, "value": v * share,
                             "timestamp": ts, "hash": h, "symbol": sym,
                             "fee_share": fee_share, **_script_mark(a)})
        else:
            # incoming: credit every funder in proportion to what it put in
            mine_out = sum(v for a, v in outs if a == me)
            if mine_out <= 0:
                continue
            merged: Dict[str, float] = {}
            for a, v in ins:
                merged[a] = merged.get(a, 0.0) + v
            for a, v in merged.items():
                rows.append({"from": a, "to": me, "value": mine_out * (v / total_in),
                             "timestamp": ts, "hash": h, "symbol": sym, **_script_mark(a)})
        if mark:
            for r in rows[start:]:
                r.update(mark)
        # A THORChain deposit or payout carries its memo in OP_RETURN (spec thorchain-swaps);
        # the mark is stored per transaction so --offline finds it again
        tc = thorchain.memo_kind(thorchain.tx_memo(tx) or "")
        if tc:
            for r in rows[start:]:
                r["thorchain"] = tc
        elif chain == "btc":
            # a Chainflip vault swap carries a binary payload in output 1 (spec chainflip-swaps)
            cf = chainflip.tx_mark(tx)
            for r in rows[start:]:
                r["chainflip"] = cf
        if len(rows) >= limit:
            break
    if dead:
        for r in rows:
            r["deadend"], r["deadend_confidence"] = dead["method"], dead["confidence"]
    return rows


WIDE_INPUTS = 20            # distinct input addresses from which a co-spend is a weaker link
CLUSTER_DEPTH = {"esplora": 500, "blockcypher": BLOCKCYPHER_MAX_TXS, "haskoin": 500}


def co_inputs(address: str, chain: str = "btc", max_txs: Optional[int] = None) -> Dict:
    """Common-input links of one address: every transaction it signed an input of
    together with other addresses.

    Returns {"links": [{"txid", "inputs" (other distinct input addresses),
    "wide" (≥ WIDE_INPUTS distinct inputs), "coinjoin" (protocol or None; Bitcoin only)}],
    "txs" (transactions read), "cut" (the history may be longer than what was read)}.
    """
    depth = max_txs or CLUSTER_DEPTH[_net(chain)["api"]]
    address = norm(address, chain)
    txs = raw_txs(address, max_txs=depth, chain=chain)
    links = []
    for tx in txs:
        ins = list(dict.fromkeys(_in_addrs(tx)))
        if address not in ins or len(ins) < 2:
            continue
        cj = coinjoin.detect(tx) if chain == "btc" else None
        links.append({"txid": tx.get("txid") or "", "inputs": [a for a in ins if a != address],
                      "wide": len(ins) >= WIDE_INPUTS, "coinjoin": cj["protocol"] if cj else None})
    return {"links": links, "txs": len(txs), "cut": len(txs) >= depth}


def cluster(address: str, chain: str = "btc") -> Tuple[List[tuple], int]:
    """Common-input-ownership: addresses that co-signed inputs with `address`.

    Returns ([(address, times_seen_together)], coinjoins_skipped) — likely the
    same owner's wallets. A CoinJoin round's inputs belong to many owners by
    design, so on Bitcoin recognised rounds link nothing and are counted
    instead (spec coinjoin-detection). Litecoin and Dogecoin are not checked.
    """
    peers: Dict[str, int] = {}
    skipped = 0
    for link in co_inputs(address, chain, max_txs=500)["links"]:
        if link["coinjoin"]:
            skipped += 1
            continue
        for a in link["inputs"]:
            peers[a] = peers.get(a, 0) + 1
    return sorted(peers.items(), key=lambda kv: kv[1], reverse=True), skipped
