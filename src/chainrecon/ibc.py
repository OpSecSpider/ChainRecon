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
    `fee` (counted by `verify`, never a counterparty in flows);
  * a coin transfer made by a staking, distribution or governance message — a row
    to or from the module account, kind `reward` (distribution), `stake` (staking
    pools) or `gov-deposit` (governance); moves whose payout comes without a
    transaction (undelegations, governance deposits) are counted as `pending`
    (add-xrpl-evm-staking-rows);
  * a coin transfer in a block's end events (a deposit refund, a matured
    undelegation, a community-pool spend) — a row of the same kinds, hash
    `block:<height>`, read through the chain's CometBFT RPC; when those reads went
    through, `pending` is no longer a note (add-xrpl-evm-block-payouts).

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
EVM_SUFFIX = ".MsgEthereumTx"       # also the older /ethermint.evm.v1.MsgEthereumTx
# messages that move coins into or out of staking, rewards or governance: their
# transfer events with a module account give rows of a kind by module
# (add-xrpl-evm-staking-rows decision 1)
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
DISTRIBUTION = module_address("distribution")
BONDED_POOL = module_address("bonded_tokens_pool")
NOT_BONDED_POOL = module_address("not_bonded_tokens_pool")
GOV = module_address("gov")
# row kind of a transfer with a module account in a staking, distribution or
# governance message (add-xrpl-evm-staking-rows decision 1)
MODULE_KINDS = {DISTRIBUTION: "reward", BONDED_POOL: "stake", NOT_BONDED_POOL: "stake",
                GOV: "gov-deposit"}
MODULE_NAMES = {FEE_COLLECTOR: "fee collector", DISTRIBUTION: "distribution module (staking rewards)",
                BONDED_POOL: "staking bonded pool", NOT_BONDED_POOL: "staking unbonding pool",
                GOV: "governance module (deposits)"}


CHAIN_LABELS = {"xrplevm": "XRPL EVM"}
# what the step trace says in place of a counterparty for a module row
MODULE_TEXT = {"reward": "Staking reward from the distribution module",
               "stake": "Moved {dir} the staking pool",
               "gov-deposit": "Governance deposit{back}"}


def module_text(row: Dict, me: str) -> str:
    """The step trace's text for a reward, stake or governance-deposit row; a row paid in
    a block's end events says so (add-xrpl-evm-block-payouts)."""
    t = MODULE_TEXT.get(row.get("kind") or "", "")
    inc = (row.get("to") or "").lower() == me.lower()
    t = t.format(dir="out of" if inc else "into", back=" refunded" if inc else "")
    if is_block_hash(row.get("hash") or ""):
        t += f" (paid in block {block_height(row['hash'])}, no transaction)"
    return t


def module_labels(chain: str) -> List[Dict]:
    """`service` labels for the module accounts staking, distribution and governance
    rows go to or come from, and the fee collector (decision 4)."""
    if not has_cosmos_side(chain):
        return []
    return [{"address": a, "chain": chain, "label": f"{CHAIN_LABELS.get(chain, chain)} {n}"}
            for a, n in MODULE_NAMES.items()]


def is_evm_msg(msg_type: str) -> bool:
    """An EVM transaction message of any Cosmos EVM version (decision 6)."""
    return isinstance(msg_type, str) and msg_type.endswith(EVM_SUFFIX)


def is_money(denom: str, cfg: Dict) -> bool:
    """The chain's coin or an IBC token; a staking-only denom (`poa`) is not money."""
    return denom == cfg["denom"] or denom.startswith("ibc/")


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
    {"hash", "height", "rows": [...], "pending": n, "pending_value": XRP,
    "skipped": "evm"|None, "unknown": n}; `pending` counts moves whose payout comes
    without a transaction (native undelegations, governance deposits).
    Each row keeps its IBC details under `ibc` (channel, counterparty channel, sequence,
    direction, memo) for the store; `chain_id` is filled in later from the channel."""
    cfg = settings(chain)
    hrp = cfg["hrp"]
    me = me.lower()
    h = str(tx.get("txhash") or "").upper()
    info = {"hash": h, "height": int(tx.get("height") or 0), "ts": _ts(tx.get("timestamp")),
            "rows": [], "pending": 0, "pending_value": 0.0, "skipped": None, "unknown": 0}
    msgs = [m.get("@type", "") for m in ((tx.get("tx") or {}).get("body") or {}).get("messages") or []
            if isinstance(m, dict)]
    if msgs and all(is_evm_msg(t) for t in msgs):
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
        if is_evm_msg(action):
            continue
        if action.startswith(STAKING_PREFIXES):
            _staking(cfg, chain, info, me, action, evs)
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


def _staking(cfg: Dict, chain: str, info: Dict, me: str, action: str, evs: List[Tuple[str, Dict]]) -> None:
    """Rows of one staking, distribution or governance message: its transfer events
    touching the account in money denoms, kind by the module account on the other end
    (decisions 1, 2); a native undelegation or a governance deposit is also counted as
    pending, since its payout or refund comes without a transaction (decision 5)."""
    hrp = cfg["hrp"]
    for t, a in evs:
        if t != "transfer":
            continue
        frm, to = local(a.get("sender", ""), hrp), local(a.get("recipient", ""), hrp)
        if me not in (frm, to) or not frm or not to:
            continue
        kind = MODULE_KINDS.get(to if frm == me else frm)
        for units, denom in _coins(a.get("amount", "")):
            if not is_money(denom, cfg):
                continue
            r = _row(cfg, chain, info, frm, to, units, denom, kind=kind)
            info["rows"].append(r)
            if kind == "gov-deposit" and frm == me and denom == cfg["denom"]:
                info["pending"] += 1
                info["pending_value"] += r["value"]
    if action.endswith(".MsgUndelegate"):
        for t, a in evs:
            if t != "unbond" or local(a.get("delegator", ""), hrp) not in (me, None):
                continue
            for units, denom in _coins(a.get("amount", "")):
                if denom == cfg["denom"]:
                    info["pending"] += 1
                    info["pending_value"] += units / 10 ** cfg["decimals"]


BLOCK_PREFIX = "block:"


def is_block_hash(h: str) -> bool:
    """A row paid in a block's end events, not by a transaction."""
    return isinstance(h, str) and h.startswith(BLOCK_PREFIX) and h[len(BLOCK_PREFIX):].split("#")[0].isdigit()


def block_height(h: str) -> Optional[int]:
    return int(h[len(BLOCK_PREFIX):].split("#")[0]) if is_block_hash(h) else None


def parse_block(events: List[Dict], height: int, time_text: str, me: str, chain: str) -> Dict:
    """Rows of one block's finalize events for the account `me` (0x): each `transfer`
    whose sender or recipient is the account, in money denoms, kind by the module
    account on the other end (`MODULE_KINDS`; any other end is a plain row). Hash
    `block:<height>`, a repeat of the same move in the block `block:<height>#n`
    (add-xrpl-evm-block-payouts decisions 2, 3)."""
    cfg = settings(chain)
    hrp = cfg["hrp"]
    me = me.lower()
    info = {"hash": f"{BLOCK_PREFIX}{int(height)}", "height": int(height), "ts": _ts(time_text), "rows": []}
    seen: Dict[Tuple, int] = {}
    for e in events:
        if not isinstance(e, dict) or e.get("type") != "transfer":
            continue
        a = _attrs(e)
        frm, to = local(a.get("sender", ""), hrp), local(a.get("recipient", ""), hrp)
        if me not in (frm, to) or not frm or not to or frm == to:
            continue
        kind = MODULE_KINDS.get(to if frm == me else frm)
        for units, denom in _coins(a.get("amount", "")):
            if not is_money(denom, cfg):
                continue
            key = (frm, to, units, denom)
            n = seen[key] = seen.get(key, 0) + 1
            tx = dict(info, hash=info["hash"] if n == 1 else f"{info['hash']}#{n}")
            info["rows"].append(_row(cfg, chain, tx, frm, to, units, denom, kind=kind))
    return info


def detail(row: Dict) -> Optional[Dict]:
    return row.get("ibc") if isinstance(row.get("ibc"), dict) else None


def annotate(info: Dict, chain: str) -> Dict:
    """Fill each IBC row's counterparty chain id from its channel (read once per channel
    and cached); a channel that cannot be read leaves `chain_id` empty, which the trace
    says (decision 4)."""
    from chainrecon.fetchers import cosmos
    for r in info.get("rows") or []:
        con = r.get("contract") or ""
        if con.startswith("ibc/") and r.get("symbol") == "IBC":
            try:
                tr = cosmos.denom_trace(chain, con)
            except cosmos.CosmosError:
                tr = None
            if tr:
                r["symbol"] = cut(tr["base"].rsplit("/", 1)[-1], 32)
                r["name"] = cut(f"{tr['base']} (IBC, {tr['path']})")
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
        st = store.cosmos_read_get(chain, me)
        if st is not None:
            st["blocks"] = store.cosmos_block_read_get(chain, me)
        return st
    except Exception:
        return None


def open_pending(st: Optional[Dict]) -> int:
    """Moves that settle without a transaction and are not shown as rows: none when the
    block events were read, since those payouts are rows then, nor when they were partly
    read, which the block note says (add-xrpl-evm-block-payouts decision 5)."""
    if not st:
        return 0
    if ((st.get("blocks") or {}).get("state")) in ("read", "cut"):
        return 0        # read, or partly read and said so by the block note
    return int(st.get("pending") or 0)


def _read_blocks(me: str, chain: str) -> Tuple[List[Dict], Dict]:
    """Every stored block of the account, plus those newly read, and the block read's
    status {state: read|cut|failed|offline, new, left, unavailable, error}. The search is
    asked in full each time; only heights not stored are read (decision 4)."""
    from chainrecon import chains, store
    from chainrecon.fetchers import cosmos
    cfg = settings(chain)
    stored: List[Dict] = []
    record = None
    if chains.USE_STORE:
        try:
            stored = store.cosmos_blocks_load(chain, me)
            record = store.cosmos_block_read_get(chain, me)
        except Exception:
            stored, record = [], None
    if chains.OFFLINE or not cosmos.rpc_url(chain):
        st = dict(record or {}, state=(record or {}).get("state") or "offline", stored=len(stored))
        return stored, st
    have = {b["height"] for b in stored}
    try:
        found, sinfo = cosmos.account_blocks(chain, addresses.cosmos_address(me, cfg["hrp"]), 0, cosmos.BLOCK_PAGES)
    except cosmos.CosmosError as e:
        st = {"state": "failed", "error": str(e)[:300], "stored": len(stored)}
        if chains.USE_STORE:
            try:
                store.cosmos_block_read_put(chain, me, "failed", {"error": st["error"]})
            except Exception:
                pass
        return stored, st
    todo = [b for b in found if b["height"] not in have]
    new: List[Dict] = []
    unavailable, error = 0, None
    for b in todo[:cosmos.MAX_BLOCKS]:
        try:
            evs = cosmos.block_events(chain, b["height"])
        except cosmos.BlockUnavailable:
            unavailable += 1
            continue
        except cosmos.CosmosError as e:
            error = str(e)[:300]
            break
        new.append(parse_block(evs, b["height"], b.get("time") or "", me, chain))
    left = len(todo) - len(new) - unavailable
    state = "failed" if error else ("cut" if left or unavailable or sinfo.get("cut") else "read")
    st = {"state": state, "new": len(new), "left": left, "unavailable": unavailable,
          "search_cut": bool(sinfo.get("cut")), "stored": len(stored)}
    if error:
        st["error"] = error
    if chains.USE_STORE:
        try:
            store.cosmos_blocks_put(chain, me, new)
            store.cosmos_block_read_put(chain, me, state, {k: v for k, v in st.items() if k != "stored"})
        except Exception:
            pass
    return sorted(new + stored, key=lambda i: i["height"], reverse=True), st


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
    pending = sum(int(i.get("pending") or 0) for i in stored)
    pending_value = sum(float(i.get("pending_value") or 0) for i in stored)
    blocks, bst = _read_blocks(me, chain)
    if chains.OFFLINE:
        st = {"state": "offline", "pending": pending, "pending_value": pending_value, "stored": len(stored),
              "blocks": bst}
        _STATUS[(chain, me)] = st
        return _flat(stored + blocks), st
    try:
        prev = {}
        if chains.USE_STORE:
            try:
                prev = (store.cosmos_read_get(chain, me) or {}).get("totals") or {}
            except Exception:
                prev = {}
        txs, info = cosmos.account_txs(chain, addresses.cosmos_address(me, cfg["hrp"]),
                                       known={i["hash"] for i in stored}, pages=cosmos.MAX_PAGES,
                                       totals=prev if isinstance(prev, dict) else {})
    except cosmos.CosmosError as e:
        st = {"state": "failed", "error": str(e)[:300], "pending": pending, "pending_value": pending_value,
              "stored": len(stored), "blocks": bst}
        _STATUS[(chain, me)] = st
        if chains.USE_STORE:
            try:
                store.cosmos_read_put(chain, me, "failed", {"error": st["error"]})
            except Exception:
                pass
        return _flat(stored + blocks), st
    new = []
    unknown = 0
    for t in txs:
        p = parse(t, me, chain)
        if p.get("skipped"):
            continue
        unknown += p.get("unknown") or 0
        if p["rows"] or p["pending"]:
            new.append(annotate(p, chain))
    pending += sum(i["pending"] for i in new)
    pending_value += sum(i["pending_value"] for i in new)
    state = "cut" if info.get("cut") else "read"
    st = {"state": state, "pending": pending, "pending_value": pending_value, "pages": info.get("pages", 0), "new": len(new),
          "stored": len(stored), "unknown": unknown, "blocks": bst}
    _STATUS[(chain, me)] = st
    if chains.USE_STORE:
        try:
            store.cosmos_put(chain, me, new)
            store.cosmos_read_put(chain, me, state, {"pending": pending, "pending_value": pending_value,
                                                     "pages": st["pages"], "totals": info.get("totals") or {}})
        except Exception:
            pass
    seen = {i["hash"] for i in new}
    return _flat(new + [i for i in stored if i["hash"] not in seen] + blocks), st


def history_rows(address: str, chain: str, tokens: bool = False) -> List[Dict]:
    """The Cosmos-side rows of an account for its history: native XRP rows (tokens=False)
    or IBC token rows (tokens=True). Empty for a chain without a Cosmos side."""
    if not has_cosmos_side(chain):
        return []
    rows, _ = read(address, chain)
    return [r for r in rows if bool(r.get("contract")) == tokens]


def status_note(address: str, chain: str) -> Optional[str]:
    """A line when the Cosmos side was not fully read, or moves settle outside
    transactions (undelegations, governance deposits)."""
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
    b = st.get("blocks") or {}
    host = "cosmos-rpc.xrplevm.org"
    try:
        from chainrecon.fetchers import cosmos
        host = cosmos.rpc_host(chain) or host
    except Exception:
        pass
    if b.get("state") == "cut":
        n = int(b.get("left") or 0) + int(b.get("unavailable") or 0)
        why = []
        if b.get("left"):
            why.append(f"{b['left']} over the cap of 100 blocks a command")
        if b.get("unavailable"):
            why.append(f"{b['unavailable']} not held by the node that answered")
        if b.get("search_cut"):
            why.append("block search incomplete: page cap, or the RPC's node answered short")
        parts.append((f"{n} block(s) with payouts without a transaction not read yet" if n
                      else "payouts without a transaction partly read")
                     + (f" ({'; '.join(why)})" if why else "") + "; `chainrecon --fresh` (or a run after 24 h) reads them")
    elif b.get("state") == "failed":
        parts.append(f"payouts without a transaction not read from {host}: {b.get('error') or 'request failed'}")
    pending = open_pending(st)
    if pending:
        parts.append(f"{pending} staking/governance move(s) settle outside transactions "
                     f"({_n(float(st.get('pending_value') or 0))} {chains.symbol(chain)}); not counted")
    return "; ".join(parts) or None


_PAGES_TEXT = "10 pages of 100 transactions per query"


# ---------------------------------------------------------------- trace lines and findings
KIND_LINK = "link"
METHOD = "ibc-event"
SOURCE = ("named by the IBC transfer event on XRPL EVM's Cosmos side; the other chain is not "
          "read by ChainRecon, so the arrival there is not checked")


def detail_for(chain: str, address: str, row: Dict) -> Dict:
    """A row's IBC details: carried by the row (a read in this process), else found in the
    stored transaction by the same ends and amount; {} when none is known."""
    d = detail(row)
    if d:
        return d
    from chainrecon import chains, store
    if not chains.USE_STORE or not is_cosmos_hash(row.get("hash") or ""):
        return {}
    try:
        got = store.cosmos_tx(chain, row["hash"], address.lower())
    except Exception:
        got = None
    for r in (got or {}).get("rows") or []:
        if r.get("from") == row.get("from") and r.get("to") == row.get("to") \
                and abs(float(r.get("value") or 0) - float(row.get("value") or 0)) < 1e-9 and detail(r):
            return detail(r)
    return {}


def edge_legs(address: str, to: str, chain: str, asset=None, direction: str = "out",
              rows: Optional[List[Dict]] = None) -> List[Dict]:
    """IBC legs on the edge address→to (out) or to→address (in) when `to` is an account
    on another chain, grouped by (direction, chain id, channel, token): amount, fees of
    those transactions, count and hashes."""
    if not has_cosmos_side(chain) or not is_foreign(to):
        return []
    from chainrecon import chains
    me = address.lower()
    if rows is None:
        rows = chains.transfers(address, chain, asset=asset)
    near, far = ("from", "to") if direction == "out" else ("to", "from")
    fees: Dict[str, float] = {}
    for r in rows:
        if r.get("kind") == "fee" and r.get("from") == me:
            fees[r.get("hash", "")] = fees.get(r.get("hash", ""), 0.0) + float(r.get("value") or 0)
    out: Dict[tuple, Dict] = {}
    for r in sorted(rows, key=lambda r: r.get("timestamp") or 0, reverse=True):
        if r.get(near) != me or r.get(far) != to or r.get("kind"):
            continue
        d = detail_for(chain, me, r)
        k = (direction, d.get("chain_id") or "", d.get("channel") or "", r.get("contract") or "")
        g = out.get(k)
        if g is None:
            g = out[k] = {"dir": direction, "chain": chain, "chain_id": d.get("chain_id") or "",
                          "channel": d.get("channel") or "", "other": to, "token": r.get("symbol") or "",
                          "contract": r.get("contract") or "", "amount": 0.0, "fee": 0.0, "count": 0,
                          "hashes": []}
        g["amount"] += float(r.get("value") or 0)
        g["count"] += 1
        if r.get("hash") not in g["hashes"]:
            g["hashes"].append(r.get("hash"))
            g["fee"] += fees.get(r.get("hash"), 0.0) if direction == "out" else 0.0
    return list(out.values())


def _n(x) -> str:
    return f"{x:.6g}" if isinstance(x, (int, float)) else "?"


def leg_text(g: Dict) -> str:
    """One line for a group of IBC legs; words from the rules, addresses already checked."""
    from chainrecon import chains
    many = f"{g['count']} transfers: " if g.get("count", 1) > 1 else ""
    tok = g.get("token") or ""
    if g.get("contract"):
        tok = f"units of {g['contract'][:24]}… (another IBC token, not priced)"
    where = chain_name(g.get("chain_id"))
    over = f" over {g['channel']}" if g.get("channel") else ""
    who = g.get("other") if g.get("other") != UNREADABLE else "an unreadable receiver"
    if g.get("dir") == "out":
        fee = f"; fee {_n(g['fee'])} {chains.symbol(g.get('chain', ''))}" if g.get("fee") else ""
        return (f"IBC: {many}{_n(g['amount'])} {tok} → {who} on {where}{over}{fee} — receiver named by the "
                f"transfer; {where.split(' (')[0]} is not read by ChainRecon [link]")
    who = g.get("other") if g.get("other") != UNREADABLE else "an unreadable sender"
    return (f"IBC: {many}{_n(g['amount'])} {tok} from {who} on {where}{over} — named by the transfer; "
            f"{where.split(' (')[0]} is not read by ChainRecon [link]")


def finding(address: str, chain: str, g: Dict, symbol: str) -> Dict:
    """A finding of kind `link`: no label, no risk, no follow command (no Cosmos chain is read)."""
    text = leg_text(g)
    return {"kind": KIND_LINK, "method": METHOD, "type": "ibc-transfer", "protocol": "ibc",
            "address": address, "chain": chain, "tx": (g.get("hashes") or [""])[0], "direction": g.get("dir"),
            "label": text, "lines": [text], "status": "found", "leg": {k: v for k, v in g.items() if k != "hashes"},
            "follow": [], "source": SOURCE, "looked_up": "found", "reason": "", "risk": 0,
            "value_reached": round(g.get("amount") or 0, 8) if not g.get("contract") else 0,
            "symbol": symbol, "usd_reached": None, "tx_count": g.get("count", 1)}


# XRPL EVM's open transfer channels and their counterparty chains, read from each
# channel's client state on 2026-12-03 (cosmos-api.xrplevm.org). The escrow labels are
# made from this list, so labels load without the network; a newer channel is still
# read in a trace (its chain id from its client state), only its escrow is unlabelled.
CHANNELS = {"xrplevm": {"channel-0": "injective-1", "channel-1": "elys-1", "channel-2": "cosmoshub-4",
                        "channel-3": "osmosis-1", "channel-4": "noble-1", "channel-5": "sunrise-1",
                        "channel-6": "celestia", "channel-7": "celestia", "channel-8": "cosmoshub-4",
                        "channel-9": "injective-1", "channel-10": "celestia", "channel-11": "cosmoshub-4",
                        "channel-12": "injective-1"}}
CHANNELS_READ = "2026-12-03"


def escrow_labels(chain: str) -> List[Dict]:
    """`bridge` labels for the escrow account of each listed transfer channel, named by the
    counterparty chain id (decision 5)."""
    out = []
    for ch, cid in (CHANNELS.get(chain) or {}).items():
        out.append({"address": escrow(ch), "chain": chain, "channel": ch, "chain_id": cid,
                    "label": f"IBC escrow ({ch} → {cid})"})
    return out
