"""XRPL EVM's Cosmos side: bank sends, IBC transfers and fees (spec xrplevm-cosmos-side).

One key on XRPL EVM moves XRP both as EVM transactions and as Cosmos messages; the
explorer lists only the first. This module turns the Cosmos transactions of an
account (fetchers/cosmos.py) into rows of the same native history:

  * a bank send (`MsgSend`, `MsgMultiSend`, or any message whose `transfer` events
    move XRP between accounts) — a plain row between two 0x spellings;
  * an IBC transfer out (`ibc_transfer` + `send_packet`) — a row to the receiver on
    the other chain, as written in the event (`osmo1…`);
  * an IBC transfer in (`fungible_token_packet` on `recv_packet`) — a row from the
    sender on the other chain;
  * a refund of a timed-out or failed transfer — a row from the channel's escrow;
  * the fee of a transaction the account signed — a row to the fee collector, kind
    `fee` (counted by `verify`, never a counterparty in flows).

Rows carry the Cosmos tx hash (upper-case hex, no 0x). The IBC details of each row
(channel, counterparty chain, sequence) are kept per transaction in the store
(`cosmos_txs`) and read by the trace. Event text is untrusted: an address is used
only when it is valid bech32, cut to 120 characters (add-xrpl-evm-cosmos-side).
"""
import hashlib
import json
from typing import Dict, List, Optional, Tuple

from chainrecon import addresses, config

TEXT_CAP = 120
EVM_MSG = "/cosmos.evm.vm.v1.MsgEthereumTx"
# messages that move coins into or out of staking, rewards or governance: no rows,
# one note with their count (decision 2)
STAKING_PREFIXES = ("/cosmos.staking.", "/cosmos.distribution.", "/cosmos.gov.")
UNREADABLE = "ibc:unreadable"

# counterparty chain ids named in words (decision 4); others are shown as they are
CHAIN_NAMES = {"osmosis-1": "Osmosis", "cosmoshub-4": "Cosmos Hub", "injective-1": "Injective",
               "axelar-dojo-1": "Axelar", "noble-1": "Noble", "neutron-1": "Neutron",
               "stride-1": "Stride", "celestia": "Celestia", "dydx-mainnet-1": "dYdX",
               "akashnet-2": "Akash", "juno-1": "Juno", "kaiyo-1": "Kujira", "secret-4": "Secret",
               "stargaze-1": "Stargaze", "umee-1": "UX", "pacific-1": "Sei", "evmos_9001-2": "Evmos",
               "coreum-mainnet-1": "Coreum", "elys-1": "Elys", "persistence-core-1": "Persistence"}


def settings(chain: str) -> Optional[Dict]:
    c = (config.KEYLESS_EVM_APIS.get(chain) or {}).get("cosmos")
    return c if c and c.get("rest") else None


def has_cosmos_side(chain: str) -> bool:
    return settings(chain) is not None


def is_cosmos_hash(h: str) -> bool:
    """A Cosmos tx hash: 64 hex digits without 0x (EVM hashes carry 0x)."""
    return isinstance(h, str) and len(h) == 64 and all(c in "0123456789ABCDEFabcdef" for c in h)


def module_address(name: str) -> str:
    """A Cosmos SDK module account's 0x spelling: SHA-256(name)[:20]."""
    return "0x" + hashlib.sha256(name.encode()).digest()[:20].hex()


FEE_COLLECTOR = module_address("fee_collector")


def escrow(channel: str, port: str = "transfer") -> str:
    """The escrow account of an ICS-20 channel: SHA-256("ics20-1\\0" + port/channel)[:20]
    (checked live: channel-3 → ethm1krtrt…053p)."""
    return "0x" + hashlib.sha256(b"ics20-1\x00" + f"{port}/{channel}".encode()).digest()[:20].hex()


def local_denom(path: str) -> str:
    """The denom on this chain for a full denom path: a path through a channel
    ("transfer/channel-3/uosmo", base denoms may hold slashes) is the voucher
    `ibc/` + SHA-256(path); a denom of this chain (`axrp`) stays as it is."""
    if path.startswith("ibc/") or not path.startswith(("transfer/channel-", "transfer/")):
        return path
    return "ibc/" + hashlib.sha256(path.encode()).hexdigest().upper()


def chain_name(chain_id: Optional[str]) -> str:
    if not chain_id:
        return "another chain (its id not read)"
    name = CHAIN_NAMES.get(chain_id)
    return f"{name} ({chain_id})" if name else chain_id


def cut(text, n: int = TEXT_CAP) -> str:
    return str(text or "").replace("\n", " ")[:n]


def foreign(text: str) -> str:
    """An address on the other chain as written in an event: kept only when it is a
    bech32 address (any prefix) — else UNREADABLE."""
    t = cut(text)
    return t.lower() if addresses.bech32_decode(t) else UNREADABLE


def is_foreign(address: str) -> bool:
    """A counterparty in an IBC row that is not an account of this chain."""
    return bool(address) and not address.startswith("0x")


def local(text: str, hrp: str) -> Optional[str]:
    """This chain's `hrp1…` account as 0x, else None."""
    return addresses.evm_from_cosmos(cut(text), hrp)


def _attrs(e: Dict) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for a in e.get("attributes") or []:
        if isinstance(a, dict) and isinstance(a.get("key"), str):
            out.setdefault(a["key"], str(a.get("value") if a.get("value") is not None else ""))
    return out


def _coins(text: str) -> List[Tuple[int, str]]:
    """'123axrp,45ibc/AB…' → [(123, 'axrp'), (45, 'ibc/AB…')]."""
    out = []
    for part in (text or "").split(","):
        part = part.strip()
        i = 0
        while i < len(part) and part[i].isdigit():
            i += 1
        if i and i < len(part):
            out.append((int(part[:i]), part[i:][:TEXT_CAP]))
    return out


def _value(units: int, denom: str, cfg: Dict) -> Tuple[float, Optional[str]]:
    """(amount, contract): XRP for the chain's denom (contract None), raw units of
    another denom under that denom as its contract."""
    if denom == cfg["denom"]:
        return units / 10 ** cfg["decimals"], None
    return float(units), denom


def _row(cfg, chain, tx, frm, to, units, denom, **extra) -> Dict:
    from chainrecon import chains
    val, con = _value(units, denom, cfg)
    r = {"from": frm, "to": to, "value": val, "timestamp": tx["ts"], "hash": tx["hash"],
         "symbol": chains.symbol(chain), "block": tx["height"]}
    if con:
        r.update(contract=con, symbol="IBC", name=con)
    r.update({k: v for k, v in extra.items() if v is not None})
    return r


def _ts(text: str) -> int:
    from datetime import datetime
    try:
        return int(datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp())
    except (TypeError, ValueError):
        return 0


def parse(tx: Dict, me: str, chain: str) -> Dict:
    """Rows of one Cosmos transaction for the account `me` (0x) on `chain`:
    {"hash", "height", "rows": [...], "staking": n, "skipped": "evm"|None, "unknown": n}.
    Each row keeps its IBC details under `ibc` (channel, counterparty channel, sequence,
    direction, memo) for the store; `chain_id` is filled in later from the channel."""
    cfg = settings(chain)
    hrp = cfg["hrp"]
    me = me.lower()
    h = str(tx.get("txhash") or "").upper()
    info = {"hash": h, "height": int(tx.get("height") or 0), "ts": _ts(tx.get("timestamp")),
            "rows": [], "staking": 0, "skipped": None, "unknown": 0}
    msgs = [m.get("@type", "") for m in ((tx.get("tx") or {}).get("body") or {}).get("messages") or []
            if isinstance(m, dict)]
    if msgs and all(t == EVM_MSG for t in msgs):
        info["skipped"] = "evm"
        return info
    if not is_cosmos_hash(h):
        info["skipped"] = "bad hash"
        return info
    ok = int(tx.get("code") or 0) == 0
    # events by message: index None holds the ante handler's (the fee)
    groups: Dict[Optional[int], List[Tuple[str, Dict]]] = {}
    for e in tx.get("events") or []:
        if not isinstance(e, dict):
            continue
        a = _attrs(e)
        try:
            idx = int(a["msg_index"]) if "msg_index" in a else None
        except ValueError:
            idx = None
        groups.setdefault(idx, []).append((e.get("type", ""), a))
    rows = info["rows"]
    # fee: a transfer in the ante events from the account to the fee collector
    for typ, a in groups.get(None, []):
        if typ == "transfer" and local(a.get("sender", ""), hrp) == me \
                and local(a.get("recipient", ""), hrp) == FEE_COLLECTOR:
            for units, denom in _coins(a.get("amount", "")):
                rows.append(_row(cfg, chain, info, me, FEE_COLLECTOR, units, denom, kind="fee"))
    if not ok:
        return info
    for idx in sorted(i for i in groups if i is not None):
        evs = groups[idx]
        action = next((a.get("action", "") for t, a in evs if t == "message" and a.get("action")), "")
        if action == EVM_MSG:
            continue
        if action.startswith(STAKING_PREFIXES):
            if any(local(a.get(k, ""), hrp) == me for t, a in evs for k in ("sender", "recipient", "delegator",
                                                                           "receiver", "spender")):
                info["staking"] += 1
            continue
        kinds = {t for t, _ in evs}
        if "ibc_transfer" in kinds:                         # a transfer out
            sp = next((a for t, a in evs if t == "send_packet"), {})
            for t, a in evs:
                if t != "ibc_transfer" or local(a.get("sender", ""), hrp) != me:
                    continue
                try:
                    units = int(a.get("amount") or 0)
                except ValueError:
                    continue
                denom = local_denom(str(a.get("denom") or "")[:400])
                rows.append(_row(cfg, chain, info, me, foreign(a.get("receiver", "")), units, denom,
                                 ibc={"dir": "out", "channel": cut(sp.get("packet_src_channel"), 32),
                                      "dst_channel": cut(sp.get("packet_dst_channel"), 32),
                                      "sequence": cut(sp.get("packet_sequence"), 20),
                                      "memo": cut(a.get("memo"))}))
            continue
        if "recv_packet" in kinds:                          # a transfer in
            rp = next((a for t, a in evs if t == "recv_packet"), {})
            for t, a in evs:
                if t != "fungible_token_packet" or local(a.get("receiver", ""), hrp) != me:
                    continue
                if a.get("success", "true") not in ("true", "\u0001") or a.get("error"):
                    continue
                try:
                    units = int(a.get("amount") or 0)
                except ValueError:
                    continue
                src_port, src_ch = rp.get("packet_src_port", "transfer"), rp.get("packet_src_channel", "")
                dst_port, dst_ch = rp.get("packet_dst_port", "transfer"), rp.get("packet_dst_channel", "")
                path = str(a.get("denom") or "")[:400]
                prefix = f"{src_port}/{src_ch}/"
                if path.startswith(prefix):
                    denom = local_denom(path[len(prefix):])     # coming home: unescrowed
                else:
                    denom = local_denom(f"{dst_port}/{dst_ch}/{path}")   # a foreign token's voucher
                rows.append(_row(cfg, chain, info, foreign(a.get("sender", "")), me, units, denom,
                                 ibc={"dir": "in", "channel": cut(dst_ch, 32), "dst_channel": cut(src_ch, 32),
                                      "sequence": cut(rp.get("packet_sequence"), 20),
                                      "memo": cut(a.get("memo"))}))
            continue
        if "timeout_packet" in kinds or "acknowledge_packet" in kinds:   # a refund, if any
            pk = next((a for t, a in evs if t in ("timeout_packet", "acknowledge_packet")), {})
            esc = escrow(pk.get("packet_src_channel", ""), pk.get("packet_src_port", "transfer"))
            for t, a in evs:
                if t == "transfer" and local(a.get("recipient", ""), hrp) == me:
                    frm = local(a.get("sender", ""), hrp) or esc
                    for units, denom in _coins(a.get("amount", "")):
                        rows.append(_row(cfg, chain, info, frm, me, units, denom, kind=None,
                                         ibc={"dir": "refund", "channel": cut(pk.get("packet_src_channel"), 32),
                                              "dst_channel": cut(pk.get("packet_dst_channel"), 32),
                                              "sequence": cut(pk.get("packet_sequence"), 20),
                                              "why": "timeout" if "timeout_packet" in kinds else "failed"}))
            continue
        # anything else (bank sends, authz, …): the transfer events touching the account
        found = False
        for t, a in evs:
            if t != "transfer":
                continue
            frm, to = local(a.get("sender", ""), hrp), local(a.get("recipient", ""), hrp)
            if me not in (frm, to) or not frm or not to:
                continue
            found = True
            for units, denom in _coins(a.get("amount", "")):
                rows.append(_row(cfg, chain, info, frm, to, units, denom))
        if not found and action and any(me in (local(a.get("sender", ""), hrp), local(a.get("recipient", ""), hrp))
                                        for t, a in evs):
            info["unknown"] += 1
    return info


def detail(row: Dict) -> Optional[Dict]:
    return row.get("ibc") if isinstance(row.get("ibc"), dict) else None


def annotate(info: Dict, chain: str) -> Dict:
    """Fill each IBC row's counterparty chain id from its channel (read once per channel
    and cached); a channel that cannot be read leaves `chain_id` empty, which the trace
    says (decision 4)."""
    from chainrecon.fetchers import cosmos
    for r in info.get("rows") or []:
        d = detail(r)
        if not d or d.get("chain_id"):
            continue
        try:
            d["chain_id"] = cosmos.channel_chain(chain, d.get("channel") or "") or ""
        except cosmos.CosmosError:
            d["chain_id"] = ""
    return info


# How this process's Cosmos-side reads went, by (chain, 0x address): {state, …}. state:
# read (all newer pages read), cut (page cap), failed (error, with its text), offline
# (not asked; stored rows used), stored (the store answered without a read).
_STATUS: Dict[Tuple[str, str], Dict] = {}


def status(address: str, chain: str) -> Optional[Dict]:
    """How the last Cosmos-side read of the account went: this process's read first,
    then the store's record; None when it was never read."""
    me = address.lower()
    if (chain, me) in _STATUS:
        return _STATUS[(chain, me)]
    from chainrecon import chains, store
    if not chains.USE_STORE:
        return None
    try:
        return store.cosmos_read_get(chain, me)
    except Exception:
        return None


def _flat(infos: List[Dict]) -> List[Dict]:
    return [dict(r) for i in infos for r in i.get("rows") or []]


def read(address: str, chain: str) -> Tuple[List[Dict], Dict]:
    """Every Cosmos-side row of the account known after this call (stored ones and those
    newly read), and the read's status. Online: newer pages are asked (stopping at a
    stored hash), parsed, given their chain ids and stored. Offline, or when the read
    fails, the stored rows are returned and the status says why no read was made."""
    from chainrecon import chains, store
    from chainrecon.fetchers import cosmos
    cfg = settings(chain)
    me = address.lower()
    stored: List[Dict] = []
    if chains.USE_STORE:
        try:
            stored = store.cosmos_load(chain, me)
        except Exception:
            stored = []
    staking = sum(int(i.get("staking") or 0) for i in stored)
    if chains.OFFLINE:
        st = {"state": "offline", "staking": staking, "stored": len(stored)}
        _STATUS[(chain, me)] = st
        return _flat(stored), st
    try:
        txs, info = cosmos.account_txs(chain, addresses.cosmos_address(me, cfg["hrp"]),
                                       known={i["hash"] for i in stored}, pages=cosmos.MAX_PAGES)
    except cosmos.CosmosError as e:
        st = {"state": "failed", "error": str(e)[:300], "staking": staking, "stored": len(stored)}
        _STATUS[(chain, me)] = st
        if chains.USE_STORE:
            try:
                store.cosmos_read_put(chain, me, "failed", {"error": st["error"]})
            except Exception:
                pass
        return _flat(stored), st
    new = []
    unknown = 0
    for t in txs:
        p = parse(t, me, chain)
        if p.get("skipped"):
            continue
        unknown += p.get("unknown") or 0
        if p["rows"] or p["staking"]:
            new.append(annotate(p, chain))
    staking += sum(i["staking"] for i in new)
    state = "cut" if info.get("cut") else "read"
    st = {"state": state, "staking": staking, "pages": info.get("pages", 0), "new": len(new),
          "stored": len(stored), "unknown": unknown}
    _STATUS[(chain, me)] = st
    if chains.USE_STORE:
        try:
            store.cosmos_put(chain, me, new)
            store.cosmos_read_put(chain, me, state, {"staking": staking, "pages": st["pages"]})
        except Exception:
            pass
    seen = {i["hash"] for i in new}
    return _flat(new + [i for i in stored if i["hash"] not in seen]), st


def history_rows(address: str, chain: str, tokens: bool = False) -> List[Dict]:
    """The Cosmos-side rows of an account for its history: native XRP rows (tokens=False)
    or IBC token rows (tokens=True). Empty for a chain without a Cosmos side."""
    if not has_cosmos_side(chain):
        return []
    rows, _ = read(address, chain)
    return [r for r in rows if bool(r.get("contract")) == tokens]


def status_note(address: str, chain: str) -> Optional[str]:
    """A line when the Cosmos side was not fully read, or staking moves were left out."""
    st = status(address, chain)
    if not has_cosmos_side(chain) or st is None:
        return None
    from chainrecon import chains
    parts = []
    if st.get("state") == "cut":
        parts.append(f"older Cosmos-side moves not read (cap: {_PAGES_TEXT})")
    elif st.get("state") == "failed":
        parts.append(f"Cosmos side not read: {st.get('error') or 'request failed'}")
    elif st.get("state") == "offline" and not st.get("stored"):
        parts.append("Cosmos side not read (offline, nothing stored)")
    if st.get("staking"):
        parts.append(f"{st['staking']} staking move(s) on the Cosmos side not counted")
    return "; ".join(parts) or None


_PAGES_TEXT = "10 pages of 100 transactions per query"
