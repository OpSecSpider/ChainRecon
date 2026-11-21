"""Risk categories — what wrongdoing a source names for an address (spec risk-scoring).

A label's `type` says what an address is in a trace (an exchange the trail
stops at, a DEX, a bridge) and is left alone. Beside it, an address gets risk
categories from a fixed vocabulary, each with the dataset and the row that
gave it: the sanctions list and programme, the source's own category, or a
curated entity record. The score is the maximum of the type's weight and the
categories' weights, never a sum (add-risk-engine design decisions 1-3).

Categories come only from official sanctions rows (whatever label is shown —
sanctions fail closed), the FBI's Lazarus list, the shown label, and the shown
label's curated entity. A category names what a source says, not proof.
"""
import re
from typing import Dict, List, Optional

# vocabulary in the order categories are listed, with weights (design decision 2)
WEIGHTS: Dict[str, int] = {
    "sanctions": 100, "dprk": 100, "terrorism": 100, "mixer": 90,
    "ransomware": 85, "hack": 85, "darknet": 85, "scam": 85,
    "high-risk-exchange": 70,
}
ORDER = {c: i for i, c in enumerate(WEIGHTS)}

# the FBI's attribution of Lazarus wallets: not a sanction, but DPRK and a hack
FBI_DATASET = "os-us_fbi_lazarus_crypto"
# Israel's NBCTF orders are seizures against terror financing (design decision 3)
TERROR_DATASETS = {"os-il_mod_crypto"}
# OFAC programme codes for terrorism; UK regulations are matched by their title
TERROR_PROGRAMS = {"SDGT", "FTO"}
_TERROR_TEXT = re.compile(r"counter[- ]terrorism", re.I)
_PROGRAM_CODE = re.compile(r"[A-Z0-9]+(?:-[A-Z0-9]+)*")

# the shown label's dataset category → category; checked in this order. TagPack
# abuse `dark_web` is the darknet concept; its entity concept `market` is any
# marketplace, legitimate or not, so it gives nothing (checked 2026-11-21 in the
# INTERPOL DW-VA taxonomy). eth-labels `phish-hack` mixes phishing and hacks and
# stays `scam`.
HACK_PARTS = {"hack", "heist", "exploit", "service_hack"}
DARKNET_PARTS = {"darknet", "dark_web", "darknet_market"}
TERROR_PARTS = {"terrorism", "terrorist_financing", "extremism"}


def weight(category: str) -> int:
    return WEIGHTS.get(category, 0)


def _parts(category: str) -> List[str]:
    """A stored category split into its parts: eth-labels joins slugs with commas."""
    return [p.strip().lower() for p in str(category or "").split(",") if p.strip()]


def label_category(dataset: str, category: str, typ: str) -> Optional[str]:
    """The category the shown label gives from its dataset, category and type, or None."""
    parts = _parts(category)
    if dataset == "ransomwhere" or any(p.startswith("ransomware") for p in parts):
        return "ransomware"
    if any(p in HACK_PARTS or p.endswith("-exploit") for p in parts):
        return "hack"
    if any(p in DARKNET_PARTS for p in parts):
        return "darknet"
    if any(p in TERROR_PARTS for p in parts):
        return "terrorism"
    if typ in ("scam", "mixer"):
        return typ
    return None


def program_categories(dataset: str, program: str) -> List[str]:
    """Categories a current official sanctions row gives besides `sanctions`:
    `dprk` for OFAC DPRK programmes, `terrorism` for SDGT, FTO, the UK
    Counter-Terrorism regulations and Israel's NBCTF orders."""
    out = ["sanctions"]
    codes = set(_PROGRAM_CODE.findall(str(program or "").upper()))
    if any(c.startswith("DPRK") for c in codes):
        out.append("dprk")
    if codes & TERROR_PROGRAMS or _TERROR_TEXT.search(str(program or "")) or dataset in TERROR_DATASETS:
        out.append("terrorism")
    return out


def basis(list_name: str, program: str = "") -> str:
    """'OFAC SDN · DPRK3', or the list alone when no programme is named."""
    return f"{list_name} · {program}" if program else list_name


def entry(category: str, dataset: str, basis_text: str, hidden: bool = False) -> dict:
    return {"category": category, "weight": weight(category), "dataset": dataset,
            "basis": basis_text, "hidden": bool(hidden)}


def ordered(entries: List[dict]) -> List[dict]:
    """One entry per category (the first not hidden wins), by weight then vocabulary order."""
    best: Dict[str, dict] = {}
    for e in entries:
        have = best.get(e["category"])
        if have is None or (have["hidden"] and not e["hidden"]):
            best[e["category"]] = e
    return sorted(best.values(), key=lambda e: (-e["weight"], ORDER.get(e["category"], 99)))


def score(type_weight: int, entries: List[dict]) -> int:
    """The maximum of the type's weight and the categories' weights (design decision 2)."""
    return max([type_weight] + [e["weight"] for e in entries])
