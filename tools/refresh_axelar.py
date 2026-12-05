"""Rebuild src/chainrecon/labels/axelar.json from Axelar's own deployment list
(add-xrpl-evm-axelar decision 6).

Source: github.com/axelarnetwork/axelar-contract-deployments,
axelar-chains-config/info/mainnet.json (MIT). For every Axelar chain that maps to a
ChainRecon chain — EVM chains by chainId, the XRP Ledger and Solana by chain type —
the AxelarGateway, InterchainTokenService and AxelarGasService addresses are kept,
each with the Axelar chain names it is deployed on. Run by hand:

    .venv/bin/python tools/refresh_axelar.py [COMMIT]

Without COMMIT the file's newest commit is asked from api.github.com and pinned.
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from chainrecon import config  # noqa: E402

REPO = "axelarnetwork/axelar-contract-deployments"
PATH = "axelar-chains-config/info/mainnet.json"
OUT = ROOT / "src" / "chainrecon" / "labels" / "axelar.json"
CONTRACTS = {"AxelarGateway": "Axelar Gateway", "InterchainTokenService": "Axelar ITS",
             "AxelarGasService": "Axelar Gas Service"}
BY_TYPE = {"xrpl": "xrp", "svm": "sol"}


def build(doc: dict, commit: str, fetched: str) -> dict:
    by_id = {cid: name for name, cid in config.CHAINS.items()}
    chains, entries = {}, {}
    for axl, c in sorted(doc.get("chains", {}).items()):
        cid = c.get("chainId")
        ours = by_id.get(cid) if c.get("chainType") == "evm" and isinstance(cid, int) else BY_TYPE.get(c.get("chainType"))
        if not ours:
            continue
        # messages name a chain by its axelarId ("xrpl-evm", "Ethereum", …), compared lower-case
        chains[str(c.get("axelarId") or axl).lower()] = ours
        for contract, label in CONTRACTS.items():
            addr = ((c.get("contracts") or {}).get(contract) or {}).get("address")
            if not addr:
                continue
            key = addr.lower() if ours not in ("xrp", "sol") else addr
            e = entries.setdefault(key, {"address": addr, "contracts": [], "chains": []})
            if contract not in e["contracts"]:
                e["contracts"].append(contract)
            if ours not in e["chains"]:
                e["chains"].append(ours)
    for e in entries.values():
        names = [CONTRACTS[c] for c in e["contracts"]]
        # the XRP Ledger's one multisig account is both Gateway and ITS
        e["name"] = "Axelar (XRP Ledger multisig)" if e["chains"] == ["xrp"] else " and ".join(names)
    return {"source": (f"Axelar's deployment list, https://github.com/{REPO}/blob/{commit}/{PATH} "
                       "(MIT): AxelarGateway, InterchainTokenService and AxelarGasService per chain"),
            "commit": commit, "fetched": fetched,
            # ITS token id of XRP (the same on every chain); messages name it, not a contract
            "xrp_token_id": doc["chains"]["xrpl-evm"]["contracts"]["XRP"]["tokenId"].lower(),
            "chains": chains, "entries": sorted(entries.values(), key=lambda e: e["address"].lower())}


def main() -> None:
    commit = sys.argv[1] if len(sys.argv) > 1 else requests.get(
        f"https://api.github.com/repos/{REPO}/commits", params={"path": PATH, "per_page": 1},
        timeout=30).json()[0]["sha"]
    doc = requests.get(f"https://raw.githubusercontent.com/{REPO}/{commit}/{PATH}", timeout=60).json()
    out = build(doc, commit, datetime.now(timezone.utc).strftime("%Y-%m-%d"))
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(out['entries'])} addresses on {len(out['chains'])} chains -> {OUT}")


if __name__ == "__main__":
    main()
