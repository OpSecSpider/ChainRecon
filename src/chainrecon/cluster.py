"""Transitive common-input clusters on UTXO chains (spec address-clusters).

If two addresses sign inputs of one transaction, one party almost certainly holds
both keys; the relation is transitive, so a wallet that rotates addresses is the
closure of its co-spends, not just the first hop. This grows that closure
breadth-first from an address, one member history at a time, and keeps it in
`transfers.sqlite` so the next run continues where this one stopped.

Bounds (openspec/docs/architecture.md, "Resource limits"):

  * `max_addresses` members (default 500, at most 10,000) and `max_reads` member
    histories per run (default 25, Dogecoin 5, at most 500); each history is the
    explorer depth `bitcoin.CLUSTER_DEPTH` (500, Dogecoin 200 transactions);
  * a member labelled as a service (exchange, mixer, …) is kept but never read:
    co-spending with an exchange's wallet makes the address the exchange's, and
    reading on would pull in the exchange;
  * past PROBABLE_SERVICE members growth stops: that is a service's wallet.

A custodial mixer's cluster is grown from all of its published addresses at once
(`seeds`, `seed_entity`; add-custodial-mixers decision 4): the seeds start at
distance 0 and are read first, the mixer's own members are expanded, the
probable-service stop is off. An ordinary cluster never takes in a mixer's seed or
a member of a mixer's cluster: it records the meeting in `meets` and stops there
(decision 6); a mixer's cluster takes in an ordinary cluster it reaches, never
another mixer's.

Whatever stops growth is reported and the cluster is marked incomplete. The
result is a heuristic: it never becomes a label and never sets risk.
Largest structure in memory: the member map (≤ max_addresses entries) plus one
member's history.
"""
import json
import time
from typing import Callable, Dict, List, Optional

from chainrecon import chains, heuristics, store
from chainrecon.fetchers import bitcoin, http
from chainrecon.labels import labels

METHOD = "common-input"
DEFAULT_MAX_ADDRESSES = 500
MAX_ADDRESSES = 10_000
DEFAULT_MAX_READS = {"btc": 25, "ltc": 25, "doge": 5, "bch": 25}   # BlockCypher: ~100 requests an hour
MAX_READS = 500
PROBABLE_SERVICE = 2_000
SERVICE_TYPES = {"exchange", "service", "mixer", "dex", "bridge"}
CHAIN_NAMES = {"btc": "Bitcoin", "ltc": "Litecoin", "doge": "Dogecoin", "bch": "Bitcoin Cash"}


class ClusterError(ValueError):
    pass


def check_caps(chain: str, max_addresses: Optional[int], max_reads: Optional[int]) -> Dict[str, int]:
    """The caps of a run; values above the maximum (or below 1) are refused."""
    if chain not in bitcoin.UTXO_CHAINS:
        raise ClusterError("clusters are built on Bitcoin, Litecoin and Dogecoin only")
    ma = DEFAULT_MAX_ADDRESSES if max_addresses is None else int(max_addresses)
    mr = DEFAULT_MAX_READS[chain] if max_reads is None else int(max_reads)
    if not 1 <= ma <= MAX_ADDRESSES:
        raise ClusterError(f"--max-addresses must be between 1 and {MAX_ADDRESSES:,}")
    if not 1 <= mr <= MAX_READS:
        raise ClusterError(f"--max-reads must be between 1 and {MAX_READS}")
    return {"max_addresses": ma, "max_reads": mr, "depth": bitcoin.CLUSTER_DEPTH[bitcoin._net(chain)["api"]]}


def _service(address: str) -> str:
    """'Binance (exchange)' when the address's own label is a service, else ''."""
    hit = labels.attribution(address)
    if hit and hit.get("type") in SERVICE_TYPES:
        return f"{hit.get('name') or hit['type']} ({hit['type']})"
    return ""


def _mixer_at(chain: str, address: str, own: Optional[str]) -> Optional[dict]:
    """{entity, name} when `address` belongs to a custodial mixer other than `own`:
    a member of its stored seeded cluster, or one of its seeds. None otherwise."""
    from chainrecon import mixers
    ent = store.cluster_entity_of(chain, METHOD, address)
    if ent is None:
        rec = mixers.mixer_of(address)
        ent = rec["id"] if rec else None
    if ent is None or ent == own:
        return None
    return {"entity": ent, "name": mixers.name_of(ent)}


def _order(m: dict):
    return (m.get("distance") or 0, -(m.get("links") or 0), m["address"])


def _seed_list(stored: Optional[str], seeds: List[dict]) -> List[dict]:
    """The stored seed list brought up to date: current seeds in order, then seeds no
    longer in their source marked `gone` (they stay members; decision 5)."""
    try:
        old = json.loads(stored or "[]")
    except ValueError:
        old = []
    now = {s["address"] for s in seeds}
    out = [{"address": s["address"], "source": s.get("source") or "", "basis": s.get("basis") or ""}
           for s in seeds]
    out += [dict(o, gone=True) for o in old if isinstance(o, dict) and o.get("address") not in now]
    return out


def grow(address: str, chain: str = "btc", max_addresses: Optional[int] = None,
         max_reads: Optional[int] = None, fresh: Optional[bool] = None,
         progress: Optional[Callable[[int, int, int], None]] = None,
         seeds: Optional[List[dict]] = None, seed_entity: Optional[str] = None) -> Optional[Dict]:
    """Grow (or, offline, load) the cluster of `address`. None when offline and nothing
    is stored. Raises ClusterError for a non-UTXO chain or a cap out of range.

    With `seed_entity` and `seeds` ([{address, source, basis}], readable spellings
    only) it grows that custodial mixer's one cluster on `chain` from all its seeds;
    `address` is then only the seed named first when the cluster is created."""
    caps = check_caps(chain, max_addresses, max_reads)
    address = bitcoin.norm(address.strip(), chain)
    fresh = chains.FORCE_FRESH if fresh is None else fresh
    seeded = bool(seed_entity)
    cid = store.cluster_seeded(chain, METHOD, seed_entity) if seeded else store.cluster_id_of(chain, METHOD, address)
    if chains.OFFLINE:
        if cid is None:
            return None
        return result(store.cluster_load(cid), offline=True)
    if not seeded and _mixer_at(chain, address, None):
        info = _mixer_at(chain, address, None)
        raise ClusterError(f"{address} belongs to {info['name']} (mixer; heuristic cluster): "
                           f"see `mixers show`, not grown as an ordinary cluster")

    now = int(time.time())
    new_cluster = cid is None
    merged: List[dict] = []
    meets: List[dict] = []
    if cid is None:
        cid = store.cluster_create(chain, METHOD, address, json.dumps(caps), now,
                                   seed_entity=seed_entity if seeded else None)
        if not seeded:
            store.cluster_write(cid, chain, METHOD, {}, [{"address": address, "distance": 0, "links": 0}])
    k = store.cluster_load(cid)
    try:
        meets = json.loads(k.get("meets") or "[]")
    except ValueError:
        meets = []
    if seeded:
        # every seed at distance 0; a seed in an ordinary stored cluster takes that
        # cluster in, a seed in another mixer's cluster is left there (decision 6)
        have = {m["address"] for m in k["members"]}
        add = []
        for s_ in seeds or []:
            a = s_["address"]
            if a in have:
                continue
            other = store.cluster_id_of(chain, METHOD, a)
            if other is not None and other != cid:
                if store.cluster_brief(other).get("seed_entity"):
                    meets.append({"address": a, "entity": store.cluster_brief(other)["seed_entity"],
                                  "name": "", "via_tx": ""})
                    continue
                merged.append(store.cluster_absorb(cid, other, a, 0))
            add.append({"address": a, "distance": 0, "links": 0})
        store.cluster_write(cid, chain, METHOD, {"seeds": json.dumps(_seed_list(k.get("seeds"), seeds or []))}, add)
        k = store.cluster_load(cid)
    members: Dict[str, dict] = {m["address"]: m for m in k["members"]}
    seed = k["seed"]
    seed_set = {s_["address"] for s_ in seeds or []} if seeded else {seed}
    fields = {"coinjoins_skipped": k["coinjoins_skipped"] or 0, "wide_links": k["wide_links"] or 0,
              "params": json.dumps(caps)}
    reads, full, stopped, error = 0, False, set(), ""
    seen_tx = set()

    def queue() -> List[dict]:
        out = [m for m in members.values() if not m.get("not_expanded")
               and (fresh and m.get("_read_now") is None or m.get("read_at") is None)]
        return sorted(out, key=_order)

    was_fresh = http.FRESH
    http.FRESH = was_fresh or fresh
    try:
        while True:
            todo = queue()
            if not todo:
                break
            if reads >= caps["max_reads"]:
                stopped.add("max-reads")
                break
            if not seeded and len(members) > PROBABLE_SERVICE:
                stopped.add("probable-service")
                break
            m = todo[0]
            reason = _service(m["address"]) if m["address"] not in seed_set else ""
            if reason:
                m["not_expanded"] = reason
                store.cluster_write(cid, chain, METHOD, {}, [m])
                continue
            try:
                got = bitcoin.co_inputs(m["address"], chain, max_txs=caps["depth"])
            except (http.RateLimited, bitcoin.BitcoinError) as e:
                error = str(e)
                break
            reads += 1
            changed = {m["address"]: m}
            for link in got["links"]:
                if link["txid"] and link["txid"] in seen_tx:
                    continue
                seen_tx.add(link["txid"])
                if link["coinjoin"]:
                    fields["coinjoins_skipped"] += 1
                    continue
                added_wide = False
                for a in link["inputs"]:
                    if a in members:
                        members[a]["links"] = (members[a].get("links") or 0) + 1
                        changed[a] = members[a]
                        continue
                    met = _mixer_at(chain, a, seed_entity if seeded else None)
                    if met:
                        # never taken in: a mixer's wallet ends an ordinary cluster, and two
                        # mixers' clusters stay apart (decision 6)
                        if not any(x["address"] == a for x in meets):
                            meets.append({"address": a, "entity": met["entity"], "name": met["name"],
                                          "via_tx": link["txid"]})
                            fields["meets"] = json.dumps(meets)
                        continue
                    other = store.cluster_id_of(chain, METHOD, a)
                    if other is not None and other != cid:
                        store.cluster_write(cid, chain, METHOD, fields, list(changed.values()))
                        changed = {}
                        info = store.cluster_absorb(cid, other, a, (m.get("distance") or 0) + 1)
                        merged.append(info)
                        read_now = {x for x, v in members.items() if v.get("_read_now")}
                        k2 = store.cluster_load(cid)
                        members = {x["address"]: x for x in k2["members"]}
                        for x in read_now & set(members):
                            members[x]["_read_now"] = 1
                        fields["coinjoins_skipped"] = k2["coinjoins_skipped"] or 0
                        fields["wide_links"] = k2["wide_links"] or 0
                        continue
                    if len(members) >= caps["max_addresses"]:
                        full = True
                        continue
                    new = {"address": a, "distance": (m.get("distance") or 0) + 1, "via_tx": link["txid"],
                           "links": 1, "wide": int(link["wide"]), "read_at": None, "cut": 0,
                           "not_expanded": _service(a) or None}
                    members[a] = changed[a] = new
                    added_wide = added_wide or link["wide"]
                if added_wide:
                    fields["wide_links"] += 1
            m = members.get(m["address"], m)
            m["read_at"] = m["_read_now"] = int(time.time())
            m["cut"] = int(bool(got["cut"]))
            changed[m["address"]] = m
            fields["updated_at"] = int(time.time())
            store.cluster_write(cid, chain, METHOD, fields, list(changed.values()))
            if progress:
                progress(reads, caps["max_reads"], len(members))
            if full:
                stopped.add("max-addresses")
                break
    finally:
        http.FRESH = was_fresh

    k = store.cluster_load(cid)
    if new_cluster and error and reads == 0 and not merged:
        store.cluster_delete(cid)            # the seed itself could not be read: keep nothing
        out = result({**k, "members": []}, error=error)
        out["seed"] = address
        return out
    fields["meets"] = json.dumps(meets) if meets else None
    k["meets"] = fields["meets"]
    status = _status(k, caps, stopped, error)
    fields.update(status["stored"], updated_at=int(time.time()))
    store.cluster_write(cid, chain, METHOD, fields, [])
    out = result(store.cluster_load(cid), reads=reads, stop_codes=status["codes"], error=error)
    out["merged_from"] = [{"seed": i.get("seed"), "size": i.get("size")} for i in merged]
    return out


def _confidence(chain: str, wide_links: int):
    # Bitcoin Cash: CashFusion and equal-output rounds are recognised, so the Bitcoin
    # rule applies there too (add-cashfusion-detection)
    if chain not in ("btc", "bch"):
        return "medium", f"CoinJoins are not detected on {CHAIN_NAMES[chain]}"
    if wide_links:
        return "medium", (f"{wide_links} link{'s' if wide_links != 1 else ''} from wide transactions "
                          f"(≥ {bitcoin.WIDE_INPUTS} inputs)")
    return "high", f"every link from an ordinary transaction with fewer than {bitcoin.WIDE_INPUTS} inputs"


def _status(k: dict, caps: dict, stopped: set, error: str) -> dict:
    """Stop codes, the reason text and `complete` for a stored cluster after a run."""
    ms = k["members"]
    unread = [m for m in ms if m.get("read_at") is None and not m.get("not_expanded")]
    cut = [m for m in ms if m.get("cut")]
    services = [m for m in ms if m.get("not_expanded")]
    codes, texts = [], []
    if "max-addresses" in stopped:
        codes.append("max-addresses")
        texts.append(f"stopped at {caps['max_addresses']:,} addresses")
    if "probable-service" in stopped:
        codes.append("probable-service")
        texts.append(f"over {PROBABLE_SERVICE:,} addresses — probably a service's wallet; not grown further")
    if error:
        codes.append("error")
        texts.append(f"stopped: {error} — run again later to grow")
    seeded = bool(k.get("seed_entity"))
    unread_seeds = [m for m in unread if seeded and (m.get("distance") or 0) == 0]
    if unread and "max-reads" in stopped:
        codes.append("max-reads")
        left = (f"{len(unread_seeds)} seed{'s' if len(unread_seeds) != 1 else ''} and "
                f"{len(unread) - len(unread_seeds)} members" if unread_seeds else f"{len(unread)} members")
        texts.append(f"stopped after {caps['max_reads']} histories read — {left} not read yet; "
                     "run again to grow")
    elif unread:
        codes.append("unread")
        texts.append(f"{len(unread)} member{'s' if len(unread) != 1 else ''} not read yet"
                     + ("" if "max-addresses" in codes else "; run again to grow"))
    for m in services[:3]:
        texts.append(f"reaches {m['not_expanded']} — not expanded")
    if services:
        codes.append("service")
        if len(services) > 3:
            texts.append(f"{len(services) - 3} more service members not expanded")
    try:
        meets = json.loads(k.get("meets") or "[]")
    except ValueError:
        meets = []
    for x in meets[:3]:
        from chainrecon import mixers
        name = x.get("name") or mixers.name_of(x.get("entity"))
        texts.append(f"reaches {name} (mixer cluster) — not merged" if seeded
                     else f"reaches {name} (mixer; heuristic cluster) — not expanded")
    if meets:
        codes.append("mixer")
        if len(meets) > 3:
            texts.append(f"{len(meets) - 3} more mixer addresses reached")
    if cut:
        codes.append("history-cut")
        texts.append(f"{len(cut)} member histor{'ies' if len(cut) != 1 else 'y'} longer than "
                     f"{caps['depth']} transactions — older co-spends not read")
    conf, why = _confidence(k["chain"], k["wide_links"] or 0)
    if seeded:
        why += "; seeds from " + (_seed_sources(k.get("seeds")) or "the mixer's published addresses")
    complete = not codes
    return {"codes": codes, "stored": {"complete": int(complete), "stop_reason": "; ".join(texts),
                                       "confidence": conf, "confidence_reason": why}}


def _seed_sources(raw: Optional[str]) -> str:
    try:
        seeds = json.loads(raw or "[]")
    except ValueError:
        return ""
    srcs = []
    for s_ in seeds:
        for x in str((s_ or {}).get("source") or "").split(", "):
            if x and x not in srcs:
                srcs.append(x)
    return ", ".join(srcs)


def stored(address: str, chain: str = "btc") -> Optional[Dict]:
    """The stored cluster of an address, without reading anything."""
    cid = store.cluster_id_of(chain, METHOD, address.strip())
    return result(store.cluster_load(cid)) if cid is not None else None


def result(k: dict, offline: bool = False, reads: int = 0, stop_codes: Optional[List[str]] = None,
           error: str = "") -> Dict:
    """The JSON shape of a cluster (design decision 7); members without labels yet."""
    ms = k["members"]
    read = [m["read_at"] for m in ms if m.get("read_at")]
    stop = k.get("stop_reason") or ""
    if offline:
        stop = "; ".join(x for x in (stop, "offline — stored cluster only") if x)
    out = {"chain": k["chain"], "seed": k["seed"], "size": len(ms),
           "confidence": k.get("confidence") or _confidence(k["chain"], k.get("wide_links") or 0)[0],
           "confidence_reason": k.get("confidence_reason") or _confidence(k["chain"], k.get("wide_links") or 0)[1],
           "complete": bool(k.get("complete")), "stop_reason": stop, "stop_codes": stop_codes or [],
           "reads": reads, "read": len(read),
           "unread": sum(1 for m in ms if m.get("read_at") is None and not m.get("not_expanded")),
           "coinjoins_skipped": k.get("coinjoins_skipped") or 0, "wide_links": k.get("wide_links") or 0,
           "created_at": k.get("created_at"), "updated_at": k.get("updated_at"),
           "as_of": min(read) if read else None, "offline": offline, "merged_from": [],
           "description": heuristics.METHODS[METHOD],
           "members": [{f: m.get(f) for f in store.MEMBER_FIELDS} for m in ms],
           "seeded_from": None, "seeds": [], "meets": []}
    try:
        out["meets"] = json.loads(k.get("meets") or "[]")
    except ValueError:
        pass
    if k.get("seed_entity"):
        from chainrecon import mixers
        try:
            out["seeds"] = json.loads(k.get("seeds") or "[]")
        except ValueError:
            pass
        out["seeded_from"] = {"entity": k["seed_entity"], "name": mixers.name_of(k["seed_entity"]),
                              "source": _seed_sources(k.get("seeds"))}
    if error:
        out["error"] = error
    for m in out["members"]:
        m["wide"] = bool(m.get("wide"))
        m["cut"] = bool(m.get("cut"))
    return heuristics.mark(out, METHOD)


def with_labels(members: List[dict]) -> List[dict]:
    """Members with their own label, type and risk categories (leads, never the cluster's)."""
    out = []
    for m in members:
        hit = labels.lookup(m["address"])
        out.append({**m, "label": hit.get("name", "") if hit else "", "type": hit.get("type", "") if hit else "",
                    "risk_categories": labels.risk_categories(m["address"], hit) if hit else
                    labels.risk_categories(m["address"])})
    return out
