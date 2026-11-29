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
# law-enforcement citations of the hack catalogue (add-incident-address-labels)
LE_DATASET = "hacks-le"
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


# ---------------------------------------------------------------- an address's categories

def _claim(row: dict) -> dict:
    """The list and programme an official row names (as `bulk.sanctioned_by` reads them)."""
    import json
    if row["dataset"] == "ofac-0xb10c":
        return {"list": "OFAC SDN", "program": ""}
    try:
        got = json.loads(row.get("sanction") or "")
    except (TypeError, ValueError):
        got = {}
    got = got if isinstance(got, dict) else {}
    return {"list": str(got.get("list") or row.get("title") or row["dataset"]),
            "program": str(got.get("program") or "")}


def official_entries(rows: List[dict]) -> List[dict]:
    """Categories from official rows, whatever label is shown (design decision 4):
    every current sanctions row — hidden ones too, marked — gives `sanctions` and
    its programme's `dprk` / `terrorism`; the FBI list gives `dprk` and `hack`;
    a hack catalogue law-enforcement citation gives `hack` and, for DPRK, `dprk`;
    an OpenSanctions row whose holder the FBI list also names gives `dprk`."""
    from chainrecon.labels import bulk
    out: List[dict] = []
    # lists in their naming order (OFAC first), a row naming its programme first,
    # so a basis reads "OFAC SDN · DPRK3" rather than another list's
    rows = sorted(rows, key=lambda r: (bulk.LIST_ORDER.get(r["dataset"], 9), not _claim(r)["program"],
                                       r["dataset"]))
    for r in rows:
        if r.get("kind") == "heuristic" or bulk.tier(r) != 0:
            continue
        hidden = bool(r.get("hidden"))
        if r["type"] == "sanctioned":
            c = _claim(r)
            b = basis(c["list"], c["program"])
            out += [entry(cat, r["dataset"], b, hidden) for cat in program_categories(r["dataset"], c["program"])]
            actor = r.get("actor") or ""
            if actor.startswith("os:") and bulk.dataset_has_actor(FBI_DATASET, actor):
                out.append(entry("dprk", r["dataset"], basis(c["list"], "holder named by the FBI Lazarus list"),
                                 hidden))
        elif r["dataset"] == FBI_DATASET and not hidden:
            b = "FBI Lazarus attribution"
            out += [entry("dprk", r["dataset"], b), entry("hack", r["dataset"], b)]
        elif r["dataset"] == LE_DATASET and not hidden:
            # the hack catalogue's law-enforcement citations (add-incident-address-labels
            # decision 5): `hack`, and `dprk` when law enforcement attributes the incident to DPRK
            if r.get("dprk"):
                out.append(entry("dprk", r["dataset"], r["basis"]))
            out.append(entry("hack", r["dataset"], r["basis"]))
    return out


def shown_entries(hit: Optional[dict]) -> List[dict]:
    """The category the shown label gives (design decision 3); none for a disputed
    curated entry or no label."""
    if not hit or hit.get("disputed"):
        return []
    cat = label_category(hit.get("dataset") or "", hit.get("category") or "", hit.get("type") or "")
    if not cat:
        return []
    return [entry(cat, hit.get("dataset") or "curated", str(hit.get("category") or hit.get("name") or cat))]


# the categories a curated entity record may carry (spec risk-scoring): high-risk
# exchanges (add-risk-engine) and custodial mixers (add-custodial-mixers decision 3)
ENTITY_RISKS = {"high-risk-exchange", "mixer"}


def entity_entries(rec: Optional[dict]) -> List[dict]:
    """`high-risk-exchange` or `mixer` from the shown label's curated entity
    record, only when it carries the flag and a source (design decision 3)."""
    if not rec or rec.get("risk") not in ENTITY_RISKS or not str(rec.get("risk_source") or "").strip():
        return []
    return [entry(rec["risk"], "curated", f"{rec['id']} — {rec['risk_source']}")]


def categories(address: str, hit: Optional[dict], entity_rec: Optional[dict] = None) -> List[dict]:
    """An address's risk categories: official rows (fail closed), the shown label
    `hit` and its curated entity record."""
    from chainrecon.labels import bulk
    if not address:
        return []
    shown = [] if not hit or hit.get("disputed") else entity_entries(entity_rec)
    return ordered(official_entries(bulk.imported_rows(address)) + shown_entries(hit) + shown)


# ---------------------------------------------------------------- sanctions screening

# lists older than this are reported as stale (design decision 5); 0xB10C updates
# daily, OpenSanctions sources daily to weekly
STALE_DAYS = 30


def _is_sanctions_dataset(name: str) -> bool:
    return name == "ofac-0xb10c" or (name.startswith("os-") and name != FBI_DATASET)


def screening(today: Optional[str] = None) -> dict:
    """Whether sanctions lists are loaded and how old they are:
    {screened, stale, newest, lists: [{dataset, imported_at}]}."""
    import datetime as dt
    from chainrecon.labels import bulk
    lists = sorted(({"dataset": n, "imported_at": str(m.get("imported_at") or "")[:10]}
                    for n, m in bulk.datasets().items() if _is_sanctions_dataset(n)),
                   key=lambda x: x["dataset"])
    newest = max((x["imported_at"] for x in lists), default="")
    stale = False
    if newest:
        try:
            now = dt.date.fromisoformat(today) if today else dt.date.today()
            stale = (now - dt.date.fromisoformat(newest)).days > STALE_DAYS
        except ValueError:
            stale = True            # an unreadable date is not a fresh list
    return {"screened": bool(lists), "stale": stale, "newest": newest, "lists": lists}


def screening_line(s: dict) -> str:
    """'sanctions lists from 2026-11-20', '… — stale, run update-labels', or 'not screened'."""
    if not s.get("screened"):
        return "sanctions lists not loaded — not screened"
    line = f"sanctions lists from {s['newest'] or 'an unknown date'}"
    return line + (" — stale, run update-labels" if s.get("stale") else "")


# ---------------------------------------------------------------- text

def categories_text(entries: List[dict]) -> str:
    """'sanctions (OFAC SDN · DPRK3), dprk' — a basis is named once, a hidden row
    says so (plain text; the caller escapes)."""
    parts, said = [], set()
    for e in entries:
        text = e["category"]
        if e.get("basis") and e["basis"] not in said:
            text += f" ({e['basis']})"
            said.add(e["basis"])
        if e.get("hidden"):
            text += " (hidden on this machine)"
        parts.append(text)
    return ", ".join(parts)


def risk_text(score_value: int, entries: List[dict]) -> str:
    """'risk 100/100 — sanctions (OFAC SDN · DPRK3), dprk', or 'risk 20/100'."""
    return f"risk {score_value}/100" + (f" — {categories_text(entries)}" if entries else "")
