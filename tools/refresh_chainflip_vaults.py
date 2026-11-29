"""Refresh the Chainflip vault list — a maintainer tool (add-chainflip-swaps decision 2).

ChainRecon recognises Chainflip deposits and payouts by Chainflip's vaults, so it
ships them in `src/chainrecon/labels/chainflip_vaults.json`.

  * EVM and Tron Vaults are fixed contracts, listed on docs.chainflip.io
    ("Mainnet addresses"); they are written from the table below.
  * Bitcoin's vault is a Taproot address that changes with every Chainflip epoch
    (about 2.5 days). Payouts spend the vault and return the change to it, and a
    new vault's first transaction has one input: the previous vault. So:
      1. a recent BTC payout hash is read from Chainflip's status API
         (chainflip-swap.chainflip.io/v2/swaps/{id}, one request every 4 s);
         the current vault is that payout's input address that also gets an
         output (the change);
      2. the vault's history is paged on mempool.space to its first
         transaction; the input address that put in at least half of its value
         (often the only input; sometimes swept deposit addresses come along)
         is the previous vault; repeated --epochs times.
      3. every epoch also has a vault-swap address: Bitcoin vault swaps
         (OP_RETURN starting with version byte 0x01) are paid into it, and it is
         spent alone or together with the vault. While a vault's history is
         paged, `bc1p` addresses spent in the same transaction as the vault at
         least twice are candidates (deposit channels are swept with it once); one with at least 20 transactions whose incoming
         transactions mostly carry such an OP_RETURN is written as kind
         `btc-vault-swap` (add-chainflip-vault-swap-addresses). Existing
         `btc-vault` entries are re-checked by the same rule.

mempool.space is asked at most once every --mempool-pace seconds (default 1.5);
after a 429 the tool waits 30, 60, 90… seconds. Every fully paged address is kept
in a checkpoint (tools/.chainflip_vaults.partial.json), so a stopped run goes on
with --resume; the checkpoint is removed after --write.

Only swap ids and public transaction hashes and vault addresses are sent; no
address under investigation is involved.

    python tools/refresh_chainflip_vaults.py                 # show what is found
    python tools/refresh_chainflip_vaults.py --write         # and write the file
    python tools/refresh_chainflip_vaults.py --epochs 60 --write
    python tools/refresh_chainflip_vaults.py --start bc1p… --merge --write   # walk on from a vault
    python tools/refresh_chainflip_vaults.py --recheck --resume --write      # vault-swap addresses of the listed epochs

Review the diff and run selftest.py before committing.
"""
import argparse
import datetime as dt
import json
import sys
import time
from pathlib import Path
from typing import Dict, List, Optional

import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "src" / "chainrecon" / "labels" / "chainflip_vaults.json"

STATUS = "https://chainflip-swap.chainflip.io/v2/swaps"
MEMPOOL = "https://mempool.space/api"
DOCS = "https://docs.chainflip.io/protocol/supported-chains-assets/mainnet-addresses"
PACE = 4.0                     # seconds between status API requests (429 for ~12 min after a burst)
UA = {"User-Agent": "chainrecon-maintainer-tool"}

# docs.chainflip.io "Mainnet addresses" (page updated 2026-09-21)
CONTRACTS = [
    ("eth", "0xf5e10380213880111522dd0efd3dbb45b9f62bcc"),
    ("arbitrum", "0x79001a5e762f3befc8e5871b42f6734e00498920"),
    ("bsc", "0x79001a5e762f3befc8e5871b42f6734e00498920"),
    ("tron", "TEcDijvKSXcfWT7S6rd44H5vNgufm7Y4XC"),
]

_last = [0.0]
START = [""]
MIN_VAULT_TXS = 20
# A vault-swap address is spent together with its vault again and again (3 to 117 times in the
# 13 epochs checked live 2026-11-29); a deposit-channel address is swept with it once (99% of
# the 250–1,600 co-inputs per epoch). Co-inputs seen once are not asked about.
MIN_COSPENDS = 2


def _status(swap_id) -> Optional[Dict]:
    """One status API answer, or None for an unknown id; stops on 429."""
    wait = PACE - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    r = requests.get(f"{STATUS}/{swap_id}", headers=UA, timeout=30)
    if r.status_code == 429:
        sys.exit("status API: 429 (rate limit) — wait about 15 minutes and run again")
    if r.status_code in (400, 404):
        return None
    r.raise_for_status()
    return r.json()


class MempoolError(RuntimeError):
    pass


MEMPOOL_PACE = [1.5]
ESPLORA = [MEMPOOL]            # --esplora: another Esplora host (same API), e.g. https://blockstream.info/api
_mlast = [0.0]
CKPT = ROOT / "tools" / ".chainflip_vaults.partial.json"
_ckpt: Dict[str, Dict] = {}


def _mempool(path: str):
    """One mempool.space answer, at most one request per MEMPOOL_PACE seconds;
    after a 429 or a network error wait 30, 60, 90… s; 8 tries."""
    for attempt in range(8):
        wait = MEMPOOL_PACE[0] - (time.time() - _mlast[0])
        if wait > 0:
            time.sleep(wait)
        _mlast[0] = time.time()
        try:
            r = requests.get(f"{ESPLORA[0]}/{path}", headers=UA, timeout=30)
            if r.status_code == 429:
                print(f"  {ESPLORA[0]} 429 — waiting {30 * (attempt + 1)} s", file=sys.stderr)
                time.sleep(30 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.json()
        except requests.RequestException:
            time.sleep(30 * (attempt + 1))
    raise MempoolError(f"{ESPLORA[0]}: {path} failed")


def _ckpt_files() -> List[Path]:
    """The checkpoint and those of parallel runs (--checkpoint …partial-NAME.json) beside it."""
    return sorted(CKPT.parent.glob(".chainflip_vaults.partial*.json"))


def _ckpt_load() -> None:
    """Merge every checkpoint beside CKPT (a parallel run may have paged other vaults)."""
    for f in _ckpt_files():
        d = json.loads(f.read_text(encoding="utf-8"))
        stats = d.pop("_stats", {})
        _ckpt.update(d)
        _ckpt.setdefault("_stats", {}).update(stats)
        print(f"  resume: {len(d)} addresses from {f.name}", file=sys.stderr)


def _ckpt_save(addr: str, summary: Dict) -> None:
    _ckpt[addr] = summary
    CKPT.write_text(json.dumps(_ckpt), encoding="utf-8")


def latest_swap_id(hint: int) -> int:
    """The newest swap id: doubling from `hint`, then bisection (about 25 requests)."""
    lo = hint
    if _status(lo) is None:
        sys.exit(f"swap id {lo} unknown; pass --hint with an existing id")
    step = 4096
    hi = lo + step
    while _status(hi) is not None:
        lo, step = hi, step * 2
        hi = lo + step
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if _status(mid) is None:
            hi = mid
        else:
            lo = mid
    return lo


def recent_btc_payout(top: int, tries: int) -> str:
    """A completed swap's BTC payout hash, looking back from swap id `top`."""
    sid = top
    for _ in range(tries):
        d = _status(sid) or {}
        tx = (d.get("swapEgress") or {}).get("txRef")
        if d.get("destChain") == "Bitcoin" and tx:
            print(f"  BTC payout of swap {sid}: {tx}", file=sys.stderr)
            return tx
        sid -= 97        # skip runs of FLIP buy-back swaps, which never pay BTC
    sys.exit("no BTC payout found among the sampled swaps; raise --tries")


def vault_of_payout(txid: str) -> str:
    tx = _mempool(f"tx/{txid}")
    ins = {v["prevout"].get("scriptpubkey_address") for v in tx["vin"]}
    outs = {o.get("scriptpubkey_address") for o in tx["vout"]}
    both = [a for a in ins & outs if a and a.startswith("bc1p")]
    if len(both) != 1:
        sys.exit(f"payout {txid}: expected one input address that also gets the change, found {both}")
    return both[0]


def _day(ts: int) -> str:
    return dt.datetime.fromtimestamp(ts or 0, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def summarize(addr: str, txs: List[Dict]) -> Dict:
    """What the tool keeps of an address's whole history (newest first, as mempool.space pages it):
    first/last seen, count, the first transaction's inputs by value, the `bc1p` addresses spent
    together with it, and how many incoming transactions are Chainflip vault swaps."""
    if not txs:
        return {}
    first_in: Dict[str, int] = {}
    for v in txs[-1]["vin"]:
        a = (v.get("prevout") or {}).get("scriptpubkey_address") or ""
        first_in[a] = first_in.get(a, 0) + int((v.get("prevout") or {}).get("value") or 0)
    co: Dict[str, int] = {}
    incoming = swaps = 0
    for t in txs:
        ins = [(v.get("prevout") or {}).get("scriptpubkey_address") or "" for v in t["vin"]]
        outs = [o.get("scriptpubkey_address") or "" for o in t["vout"]]
        if addr in ins:
            for a in set(ins):
                if a != addr and a.startswith("bc1p"):
                    co[a] = co.get(a, 0) + 1
        elif addr in outs:
            incoming += 1
            swaps += is_vault_swap_tx(t)
    return {"first_seen": _day(txs[-1]["status"].get("block_time")), "last_seen": _day(txs[0]["status"].get("block_time")),
            "tx_count": len(txs), "first_inputs": first_in, "co_inputs": co, "incoming": incoming, "vault_swaps": swaps}


def is_vault_swap_tx(tx: Dict) -> bool:
    """Output 1 is an OP_RETURN whose payload starts with Chainflip's version byte 0x01."""
    vout = tx.get("vout") or []
    if len(vout) < 2 or vout[1].get("scriptpubkey_type") != "op_return":
        return False
    spk = vout[1].get("scriptpubkey") or ""
    if not spk.startswith("6a") or len(spk) < 6:
        return False
    n = int(spk[2:4], 16)
    data = spk[6:] if n == 0x4c else spk[4:]          # OP_PUSHDATA1 for payloads over 75 bytes
    return data.startswith("01")


def classify(summary: Dict) -> str:
    """'btc-vault-swap' when at least half of the incoming transactions are vault swaps, else 'btc-vault'.
    A vault's incoming transactions are its rotation and sweeps; vault swaps are paid elsewhere."""
    inc = summary.get("incoming") or 0
    return "btc-vault-swap" if inc and summary.get("vault_swaps", 0) * 2 >= inc else "btc-vault"


def history(addr: str) -> Dict:
    """The summary of an address's whole history, from the checkpoint or paged on mempool.space."""
    if addr in _ckpt and addr != "_stats":
        return _ckpt[addr]
    txs: List[Dict] = []
    last = None
    while True:
        page = _mempool(f"address/{addr}/txs/chain" + (f"/{last}" if last else ""))
        if not page:
            break
        txs.extend(page)
        last = page[-1]["txid"]
        if len(page) < 25:
            break
    s = summarize(addr, txs)
    _ckpt_save(addr, s)
    return s


def tx_count(addr: str) -> int:
    stats = _ckpt.setdefault("_stats", {})
    if addr not in stats:
        st = _mempool(f"address/{addr}")
        stats[addr] = int((st.get("chain_stats") or {}).get("tx_count") or 0)
        CKPT.write_text(json.dumps(_ckpt), encoding="utf-8")
    return stats[addr]


def vault_swap_addresses(vault: str, h: Dict) -> List[Dict]:
    """Vault-swap addresses among the `bc1p` addresses spent together with `vault`."""
    out = []
    for a, n in sorted((h.get("co_inputs") or {}).items(), key=lambda kv: -kv[1]):
        if n < MIN_COSPENDS:
            continue                       # swept once: a deposit-channel address
        if a in _ckpt:
            s = _ckpt[a]
        elif tx_count(a) < MIN_VAULT_TXS:
            continue                       # a swept deposit address
        else:
            s = history(a)
        if s.get("tx_count", 0) < MIN_VAULT_TXS or classify(s) != "btc-vault-swap":
            continue
        out.append(entry_of(a, s, "btc-vault-swap", f"spent with vault {vault} in {n} transactions; "
                            f"{s['vault_swaps']} of {s['incoming']} incoming transactions are vault swaps (OP_RETURN 0x01)",
                            vault=vault))
        print(f"    vault-swap address {a}  {s['first_seen']} → {s['last_seen']}  ({s['tx_count']} tx)", file=sys.stderr)
    return out


def entry_of(addr: str, s: Dict, kind: str, found_by: str, vault: str = "") -> Dict:
    e = {"chain": "btc", "address": addr, "kind": kind, "first_seen": s["first_seen"],
         "last_seen": s["last_seen"], "tx_count": s["tx_count"], "found_by": found_by}
    if vault:
        e["vault"] = vault
    return e


def walk_back(current: str, epochs: int) -> List[Dict]:
    out: List[Dict] = []
    addr: Optional[str] = current
    for i in range(epochs + 1):
        try:
            h = history(addr)
            if not h:
                print(f"  {addr}: no history — stop", file=sys.stderr)
                break
            if h["tx_count"] < MIN_VAULT_TXS:
                # a vault pays out for days; a short history is a deposit address swept in the
                # next vault's first transaction (seen live: 2 transactions, 24 minutes)
                print(f"  {addr}: {h['tx_count']} transactions — a deposit address, not a vault; stop", file=sys.stderr)
                break
            entry = entry_of(addr, h, "btc-vault", "change of a recent BTC payout" if i == 0 and not START[0]
                             else "main input of the next vault's first transaction")
            print(f"  {addr}  {h['first_seen']} → {h['last_seen']}  ({h['tx_count']} tx)", file=sys.stderr)
            out.append(entry)
            out.extend(vault_swap_addresses(addr, h))
        except MempoolError as e:
            print(f"  {e} — stop here; the vaults found so far are kept (run again with --resume)", file=sys.stderr)
            break
        put = h.get("first_inputs") or {}
        prev, val = max(put.items(), key=lambda kv: kv[1]) if put else ("", 0)
        if not prev.startswith("bc1p") or prev == addr or val * 2 < sum(put.values()):
            print(f"  first transaction of {addr}: no input with half its value ({put}) — not a rotation; stop",
                  file=sys.stderr)
            break
        entry["previous_by"] = f"{val / 1e8:.8f} BTC of {sum(put.values()) / 1e8:.8f} in its first transaction"
        addr = prev
    return out


def recheck(old: List[Dict], reverse: bool = False) -> List[Dict]:
    """Re-check listed Bitcoin vaults (design 3): a listed 'vault' whose incoming transactions are
    mostly vault swaps becomes a vault-swap address; each vault's vault-swap addresses are added."""
    out: List[Dict] = []
    vaults = [v for v in old if v.get("kind") == "btc-vault"]
    for v in (vaults[::-1] if reverse else vaults):
        try:
            h = history(v["address"])
        except MempoolError as e:
            print(f"  {e} — stop here; run again with --resume", file=sys.stderr)
            return old
        if classify(h) == "btc-vault-swap":
            print(f"  {v['address']}: {h['vault_swaps']} of {h['incoming']} incoming transactions are vault swaps"
                  f" — a vault-swap address, not a vault", file=sys.stderr)
            v = {**v, "kind": "btc-vault-swap",
                 "found_by": v.get("found_by", "") + f"; reclassified: {h['vault_swaps']} of {h['incoming']} incoming transactions are vault swaps"}
            v.pop("current", None)
            out.append(v)
            continue
        out.append(v)
        try:
            out.extend(vault_swap_addresses(v["address"], h))
        except MempoolError as e:
            print(f"  {e} — stop here; run again with --resume", file=sys.stderr)
            return old
    return out


def main() -> None:
    global CKPT
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--epochs", type=int, default=40, help="earlier Bitcoin vaults to walk back (default 40)")
    ap.add_argument("--hint", type=int, default=2_100_000, help="an existing swap id to start the search from")
    ap.add_argument("--tries", type=int, default=40, help="swaps sampled for a BTC payout")
    ap.add_argument("--start", default="", help="walk back from this Bitcoin vault instead of a recent payout")
    ap.add_argument("--merge", action="store_true", help="keep the Bitcoin vaults already in the file")
    ap.add_argument("--recheck", action="store_true",
                    help="no walk: re-check the listed Bitcoin vaults and add their vault-swap addresses")
    ap.add_argument("--mempool-pace", type=float, default=1.5, help="seconds between mempool.space requests (default 1.5)")
    ap.add_argument("--resume", action="store_true", help=f"reuse addresses already paged ({CKPT.name} and partial-*.json beside it)")
    ap.add_argument("--esplora", default=MEMPOOL, help="Esplora API base (default mempool.space; https://blockstream.info/api has its own limit)")
    ap.add_argument("--checkpoint", default="", help="checkpoint file of this run (a parallel run: tools/.chainflip_vaults.partial-NAME.json)")
    ap.add_argument("--reverse", action="store_true", help="--recheck from the oldest listed vault (for a second, parallel run)")
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    MEMPOOL_PACE[0] = max(0.5, a.mempool_pace)
    ESPLORA[0] = a.esplora.rstrip("/")
    if a.checkpoint:
        CKPT = Path(a.checkpoint).resolve()
    if a.resume:
        _ckpt_load()

    old = []
    if (a.merge or a.recheck) and OUT.exists():
        old = [v for v in json.loads(OUT.read_text(encoding="utf-8")).get("vaults") or [] if v.get("chain") == "btc"]
    if a.recheck:
        if not any(v.get("kind") == "btc-vault" for v in old):
            sys.exit(f"--recheck: no Bitcoin vaults in {OUT}; nothing written")
        btc = recheck(old, a.reverse)
        old = []
    elif a.start:
        START[0] = a.start
        btc = walk_back(a.start, a.epochs)
    else:
        top = latest_swap_id(a.hint)
        print(f"latest swap id: {top}", file=sys.stderr)
        btc = walk_back(vault_of_payout(recent_btc_payout(top, a.tries)), a.epochs)
        btc[0]["current"] = True
    seen = {v["address"] for v in old}
    btc = old + [v for v in btc if v["address"] not in seen]
    btc.sort(key=lambda v: (v.get("first_seen") or "", v.get("kind") == "btc-vault"), reverse=True)
    today = dt.date.today().isoformat()
    vaults = [{"chain": c, "address": addr, "kind": "vault-contract", "found_by": "docs", "current": True}
              for c, addr in CONTRACTS] + btc
    doc = {
        "source": (f"Chainflip Vaults: EVM and Tron contracts from {DOCS}; Bitcoin vaults from the change "
                   f"output of a recent BTC payout recorded by Chainflip's status API ({STATUS}), earlier ones "
                   f"walked back through each vault's first transaction (the input with at least half its value is the previous vault) on "
                   f"mempool.space, {sum(1 for v in btc if v.get('kind') == 'btc-vault')} epochs; each epoch's vault-swap addresses "
                   f"(spent with the vault at least twice, their incoming transactions mostly Bitcoin vault swaps with OP_RETURN 0x01), "
                   f"{sum(1 for v in btc if v.get('kind') == 'btc-vault-swap')} found; tools/refresh_chainflip_vaults.py"),
        "fetched": today,
        "vaults": vaults,
    }
    text = json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
    if a.write:
        OUT.write_text(text, encoding="utf-8")
        print(f"wrote {OUT} ({len(vaults)} vaults)", file=sys.stderr)
        for f in _ckpt_files():
            f.unlink()
    else:
        print(text)


if __name__ == "__main__":
    main()
