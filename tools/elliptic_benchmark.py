"""Benchmark ChainRecon's labels and heuristics against Elliptic++ — a research tool.

Elliptic++ (github.com/git-disl/EllipticPlusPlus) classes 822,942 real Bitcoin
addresses as illicit, licit or unknown. Download its "Actors Dataset" yourself
and point this script at the folder; ChainRecon never downloads or ships it.

    python tools/elliptic_benchmark.py ~/data/EllipticPlusPlus
    python tools/elliptic_benchmark.py ~/data/EllipticPlusPlus --max-inputs 50 --json out.json

Files read (found anywhere under the folder):

  wallets_classes.csv    address, class (1 illicit, 2 licit, 3 unknown)
  AddrTx_edgelist.csv    input_address, txId  — who signed which transaction's inputs
  AddrAddr_edgelist.csv  input_address, output_address — who paid whom

What is measured, each against Elliptic++'s classes:

  1. labels      the label ChainRecon shows for each address (`labels.attribution`,
                 from your local label database — run update-labels first):
                 type × class, and how well sanctioned/mixer/scam labels pick out
                 illicit addresses;
  2. clustering  common-input ownership (`chainrecon cluster` on Bitcoin): addresses
                 signing inputs of one transaction are one owner. Clusters are
                 joined transitively; reported are their sizes, how many mix
                 illicit and licit addresses, and how well "another member is
                 illicit" predicts that an address is illicit;
  3. exposure    one hop: an address is predicted illicit when a direct
                 counterparty is illicit.

Clustering and exposure are scored twice: seeded with Elliptic's own illicit
addresses (leave-one-out: an address never counts as its own evidence), and
seeded with ChainRecon's risky labels only — what ChainRecon would actually see.

Terms (design.md decision 8): Elliptic++ has no licence and builds on Elliptic's
data set (CC BY-NC-ND 4.0), so it is for non-commercial research only. This
script writes aggregate numbers only — counts, precision, recall — never a row
per address. Transaction ids in Elliptic++ are anonymised, so nothing here
looks anything up on the chain; no network is used.
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Dict, Iterator, List, Optional, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

FILES = {"classes": "wallets_classes.csv", "addrtx": "AddrTx_edgelist.csv",
         "addraddr": "AddrAddr_edgelist.csv"}
CLASSES = {"1": "illicit", "2": "licit", "3": "unknown",
           "illicit": "illicit", "licit": "licit", "unknown": "unknown"}
RISKY_MIN = 85          # labels.RISK at or above this counts as "risky": sanctioned, mixer, scam
TERMS = ("Elliptic++ has no licence and builds on Elliptic's CC BY-NC-ND 4.0 data set: "
         "non-commercial research only. This report holds aggregate numbers only.")


class DatasetError(Exception):
    pass


def find_files(folder: Path) -> Dict[str, Path]:
    """The Elliptic++ files under `folder`, matched by name in any letter case."""
    if not folder.is_dir():
        raise DatasetError(f"{folder} is not a folder")
    found: Dict[str, Path] = {}
    wanted = {name.lower(): key for key, name in FILES.items()}
    for p in sorted(folder.rglob("*.csv")):
        key = wanted.get(p.name.lower())
        if key and key not in found:
            found[key] = p
    missing = [FILES[k] for k in ("classes", "addrtx") if k not in found]
    if missing:
        raise DatasetError(f"not found under {folder}: {', '.join(missing)} "
                           "(the Elliptic++ Actors Dataset)")
    return found


def _rows(path: Path, width: int) -> Iterator[List[str]]:
    """Data rows of an edge list or class file; a header row is skipped."""
    with open(path, newline="", encoding="utf-8") as f:
        for i, row in enumerate(csv.reader(f)):
            if len(row) < width:
                continue
            row = [c.strip() for c in row[:width]]
            if i == 0 and any("address" in c.lower() or c.lower() in ("txid", "class")
                              for c in row):
                continue
            yield row


def read_classes(path: Path) -> Dict[str, str]:
    classes: Dict[str, str] = {}
    for addr, cls in _rows(path, 2):
        if cls.lower() in CLASSES:
            classes[addr] = CLASSES[cls.lower()]
    return classes


class _Union:
    def __init__(self):
        self.parent: Dict[str, str] = {}

    def find(self, a: str) -> str:
        p = self.parent.setdefault(a, a)
        while p != self.parent[p]:
            self.parent[p] = self.parent[self.parent[p]]
            p = self.parent[p]
        self.parent[a] = p
        return p

    def join(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


def clusters(path: Path, max_inputs: int = 0) -> Tuple[Dict[str, List[str]], dict]:
    """Common-input ownership over AddrTx: root → members. Transactions with more
    than `max_inputs` distinct inputs (0 = no limit) are left out — CoinJoins sign
    with many owners' inputs and would weld unrelated wallets together."""
    by_tx: Dict[str, set] = {}
    for addr, tx in _rows(path, 2):
        by_tx.setdefault(tx, set()).add(addr)
    u = _Union()
    stats = Counter(transactions=len(by_tx))
    for ins in by_tx.values():
        if max_inputs and len(ins) > max_inputs:
            stats["left_out_over_max_inputs"] += 1
            continue
        if len(ins) > 1:
            stats["multi_input"] += 1
        first, *rest = ins
        u.find(first)
        for a in rest:
            u.join(first, a)
    groups: Dict[str, List[str]] = {}
    for a in list(u.parent):
        groups.setdefault(u.find(a), []).append(a)
    return groups, dict(stats)


def _score(pred: Dict[str, bool], classes: Dict[str, str]) -> dict:
    """Precision/recall of "predicted illicit" over addresses Elliptic++ classes
    illicit or licit; unknown-class addresses are not scored."""
    tp = fp = fn = tn = 0
    for addr, cls in classes.items():
        if cls == "unknown":
            continue
        p = pred.get(addr, False)
        if cls == "illicit":
            tp, fn = tp + p, fn + (not p)
        else:
            fp, tn = fp + p, tn + (not p)
    known = tp + fp + fn + tn
    return {"predicted_illicit": tp + fp, "true_positive": tp, "false_positive": fp,
            "false_negative": fn, "true_negative": tn,
            "precision": round(tp / (tp + fp), 4) if tp + fp else None,
            "recall": round(tp / (tp + fn), 4) if tp + fn else None,
            "base_rate": round((tp + fn) / known, 4) if known else None}


def label_types(addrs) -> Dict[str, str]:
    """ChainRecon's shown label type per address that has one (local database only)."""
    from chainrecon.labels import labels
    out: Dict[str, str] = {}
    for a in addrs:
        hit = labels.attribution(a)
        if hit:
            out[a] = hit.get("type") or "unknown"
    return out


def benchmark(folder: Path, use_labels: bool = True, max_inputs: int = 0) -> dict:
    files = find_files(folder)
    classes = read_classes(files["classes"])
    if not classes:
        raise DatasetError(f"no address classes read from {files['classes'].name}")
    by_class = Counter(classes.values())
    result = {"dataset": "Elliptic++ actors", "terms": TERMS,
              "addresses": {k: by_class.get(k, 0) for k in ("illicit", "licit", "unknown")},
              "max_inputs": max_inputs or None}

    risky: Dict[str, bool] = {}
    if use_labels:
        from chainrecon.labels import labels
        types = label_types(classes)
        risky = {a: labels.RISK.get(t, 0) >= RISKY_MIN for a, t in types.items()}
        table: Dict[str, Counter] = {}
        for a, t in types.items():
            table.setdefault(t, Counter())[classes[a]] += 1
        result["labels"] = {
            "labelled": len(types),
            "by_type": {t: {k: c.get(k, 0) for k in ("illicit", "licit", "unknown")}
                        for t, c in sorted(table.items())},
            "risky_types": sorted(t for t, w in labels.RISK.items() if w >= RISKY_MIN),
            "risky_label_as_predictor": _score(risky, classes),
        }

    groups, cstats = clusters(files["addrtx"], max_inputs)
    sizes = sorted((len(m) for m in groups.values()), reverse=True)
    mixed = pure = 0
    seed_e: Dict[str, bool] = {}
    seed_r: Dict[str, bool] = {}
    for members in groups.values():
        cls = [classes.get(a, "unknown") for a in members]
        n_ill, n_lic = cls.count("illicit"), cls.count("licit")
        if n_ill + n_lic >= 2:
            if n_ill and n_lic:
                mixed += 1
            else:
                pure += 1
        n_risky = sum(risky.get(a, False) for a in members)
        for a, c in zip(members, cls):
            seed_e[a] = n_ill - (c == "illicit") > 0           # another member is illicit
            seed_r[a] = n_risky - risky.get(a, False) > 0      # another member has a risky label
    in_clusters = sum(sizes)
    result["clustering"] = {
        **cstats,
        "addresses_in_clusters": in_clusters,
        "clusters": len(sizes),
        "clusters_of_2_or_more": sum(1 for s in sizes if s > 1),
        "largest_cluster": sizes[0] if sizes else 0,
        "largest_cluster_share": round(sizes[0] / in_clusters, 4) if sizes else None,
        "clusters_with_2_classed": mixed + pure,
        "mixed_illicit_and_licit": mixed,
        "seeded_by_elliptic_illicit": _score(seed_e, classes),
    }
    if use_labels:
        result["clustering"]["seeded_by_chainrecon_labels"] = _score(seed_r, classes)

    if "addraddr" in files:
        exp_e: Dict[str, bool] = {}
        exp_r: Dict[str, bool] = {}
        edges = 0
        for a, b in _rows(files["addraddr"], 2):
            if a == b:
                continue
            edges += 1
            for x, y in ((a, b), (b, a)):
                if classes.get(y) == "illicit":
                    exp_e[x] = True
                if risky.get(y):
                    exp_r[x] = True
        result["exposure"] = {"edges": edges,
                              "seeded_by_elliptic_illicit": _score(exp_e, classes)}
        if use_labels:
            result["exposure"]["seeded_by_chainrecon_labels"] = _score(exp_r, classes)
    return result


def _pct(x: Optional[float]) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def _score_line(name: str, s: dict) -> str:
    return (f"  {name}: flagged {s['predicted_illicit']:,} — precision {_pct(s['precision'])}, "
            f"recall {_pct(s['recall'])} (illicit base rate {_pct(s['base_rate'])}; "
            f"TP {s['true_positive']:,}, FP {s['false_positive']:,}, FN {s['false_negative']:,})")


def render(r: dict) -> str:
    a = r["addresses"]
    out = [f"Elliptic++ benchmark — {sum(a.values()):,} addresses: illicit {a['illicit']:,}, "
           f"licit {a['licit']:,}, unknown {a['unknown']:,}", r["terms"], ""]
    if "labels" in r:
        lab = r["labels"]
        out.append(f"1. Labels: {lab['labelled']:,} addresses have a ChainRecon label")
        for t, c in lab["by_type"].items():
            out.append(f"  {t:<11} illicit {c['illicit']:>7,}  licit {c['licit']:>7,}  "
                       f"unknown {c['unknown']:>7,}")
        out.append(_score_line("risky label (" + ", ".join(lab["risky_types"]) + ")",
                               lab["risky_label_as_predictor"]))
    else:
        out.append("1. Labels: skipped (--no-labels)")
    c = r["clustering"]
    cap = f", transactions over {r['max_inputs']} inputs left out" if r["max_inputs"] else ""
    out += ["", f"2. Common-input ownership{cap}: {c['transactions']:,} transactions, "
                f"{c.get('multi_input', 0):,} with several inputs",
            f"  {c['clusters']:,} clusters, {c['clusters_of_2_or_more']:,} of two or more; "
            f"largest {c['largest_cluster']:,} addresses ({_pct(c['largest_cluster_share'])})",
            f"  {c['clusters_with_2_classed']:,} clusters hold two or more classed addresses; "
            f"{c['mixed_illicit_and_licit']:,} mix illicit and licit"]
    if c.get("left_out_over_max_inputs"):
        out.append(f"  left out: {c['left_out_over_max_inputs']:,} transactions")
    out.append(_score_line("another member illicit (Elliptic)", c["seeded_by_elliptic_illicit"]))
    if "seeded_by_chainrecon_labels" in c:
        out.append(_score_line("another member has a risky label", c["seeded_by_chainrecon_labels"]))
    if "exposure" in r:
        e = r["exposure"]
        out += ["", f"3. One-hop exposure over {e['edges']:,} payments",
                _score_line("a counterparty is illicit (Elliptic)", e["seeded_by_elliptic_illicit"])]
        if "seeded_by_chainrecon_labels" in e:
            out.append(_score_line("a counterparty has a risky label",
                                   e["seeded_by_chainrecon_labels"]))
    else:
        out += ["", "3. One-hop exposure: skipped (AddrAddr_edgelist.csv not found)"]
    return "\n".join(out)


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Benchmark ChainRecon against Elliptic++ "
                                             "(your own copy; aggregates only)")
    ap.add_argument("folder", type=Path, help="folder holding the Elliptic++ Actors Dataset CSVs")
    ap.add_argument("--max-inputs", type=int, default=0,
                    help="leave out transactions with more distinct inputs (0 = no limit)")
    ap.add_argument("--no-labels", action="store_true",
                    help="skip ChainRecon's label database")
    ap.add_argument("--json", type=Path, help="also write the aggregate numbers as JSON")
    args = ap.parse_args(argv)
    try:
        r = benchmark(args.folder.expanduser(), use_labels=not args.no_labels,
                      max_inputs=max(0, args.max_inputs))
    except DatasetError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(render(r))
    if args.json:
        args.json.write_text(json.dumps(r, indent=2) + "\n", encoding="utf-8")
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
