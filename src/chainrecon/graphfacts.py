"""What this machine knows about addresses drawn on a graph (add-graph-groups decision 1).

For each address: the shown label and type, the entity named by that label's source,
the risk score and categories, and the stored common-input cluster (UTXO chains). Read
from the label database and `transfers.sqlite` only — never the network, so `--offline`
gives the same answer and `--fresh` has nothing to skip. Facts are this machine's, not
the chain's: they are never written into a journal or a saved investigation file.
"""
from typing import Dict, Iterable, List, Optional

from chainrecon import chains, store
from chainrecon.labels import labels

MAX_ADDRESSES = 100          # per /api/graph-facts request
CLUSTER_CHAINS = ("btc", "ltc", "doge", "bch")
CLUSTER_METHOD = "common-input"


def as_of() -> str:
    """The date the label database was last updated here ('' when nothing was imported)."""
    from chainrecon.labels import bulk
    return max((str(m.get("imported_at") or "")[:10] for m in bulk.datasets().values()), default="")


def one(address: str, chain: str, briefs: Optional[Dict[int, dict]] = None) -> Dict:
    hit = labels.lookup(address)
    ent = (hit or {}).get("entity")
    cats = labels.risk_categories(address, hit) if hit else labels.risk_categories(address)
    cluster = None
    if chain in CLUSTER_CHAINS:
        cid = store.cluster_id_of(chain, CLUSTER_METHOD, address)
        if cid is not None:
            if briefs is None or cid not in briefs:
                b = store.cluster_brief(cid)
                if briefs is not None:
                    briefs[cid] = b
            else:
                b = briefs[cid]
            if b:
                cluster = {"id": b["id"], "size": b["size"], "confidence": b["confidence"],
                           "complete": b["complete"], "method": CLUSTER_METHOD, "seeded_from": None}
                if b.get("seed_entity"):
                    # a custodial mixer's cluster (add-custodial-mixers decision 7): a lead
                    from chainrecon import mixers
                    cluster["seeded_from"] = {"entity": b["seed_entity"], "name": mixers.name_of(b["seed_entity"])}
    return {"type": hit["type"] if hit else "unknown",
            "label": hit["name"] if hit else None,
            "entity": {"id": ent["id"], "name": ent["name"], "how": ent.get("how")} if ent else None,
            "risk": labels.risk_score(address),
            "risk_categories": [dict(c) for c in cats or []],
            "cluster": cluster}


def facts(chain: str, addresses: Iterable[str]) -> Dict[str, Dict]:
    """{address: facts} for distinct addresses; EVM addresses are read in lower case."""
    out: Dict[str, Dict] = {}
    briefs: Dict[int, dict] = {}
    for a in addresses:
        if a in out:
            continue
        key = a.lower() if chains.is_evm(chain) else a
        out[a] = one(key, chain, briefs)
    return out


def split(raw: str) -> List[str]:
    """The `addresses` query argument as a list, empty parts dropped."""
    return [a.strip() for a in (raw or "").split(",") if a.strip()]
