"""Which Bitcoin and Bitcoin Cash transactions are CoinJoin rounds (spec coinjoin-detection).

A CoinJoin is many owners spending into one transaction whose outputs are
deliberately alike, so nobody can tell which output belongs to which input.
Following value through such a transaction splits a traced wallet's money over
dozens of strangers, and common-input clustering would call all of them one
owner. So ChainRecon recognises rounds and stops there, as a heuristic
(`heuristics.METHODS["coinjoin"]`), never as a label or a risk score.

`detect(tx)` is a pure function over one transaction in Esplora's shape
(mempool.space): `vin[].prevout.{scriptpubkey, scriptpubkey_type,
scriptpubkey_address, value}`, `vin[].is_coinbase`, `vout[].{...}`,
`status.block_height`. Values are in satoshis.

The rules are the ones published with the Dumplings scanner and used by the
papers below, described and re-implemented here in our own words (Dumplings
has no licence; no code is copied):

  * Dumplings `Dumplings/Scanning/Scanner.cs` (nopara73/Dumplings, last change
    0addd31, 2023-05-18) — the four rules;
  * Dumplings `Dumplings/Constants.cs` (fcf00a0, 2022-08-24) — the constants;
  * Stütz et al., "Adoption and Actual Privacy of Decentralized CoinJoin
    Implementations in Bitcoin", arXiv 2109.10229 — Samourai CoinJoin
    Detection Heuristic (five equal outputs of a pool size, inputs between the
    pool size and pool size + 0.0011 BTC) and Wasabi detection;
  * Schnoering & Vazirgiannis, arXiv 2311.12491 — the generic equal-output
    rule and its false positives.

Constants, with where they come from (Constants.cs cites each start height to
the project's own announcement):

  * FIRST_WASABI1_BLOCK 530500 — Wasabi 1.0 release, July 2018;
  * FIRST_WASABI1_NO_COORD_ADDRESS_BLOCK 610000 — from here on the Wasabi 1
    coordinator no longer received its fee at a fixed address;
  * WASABI1_COORDINATOR_ADDRESSES — the two fixed coordinator addresses used
    before that height (internal constants; never shown as labels);
  * WASABI1_BASE_DENOMINATION 0.1 BTC, precision ± 0.02 BTC;
  * FIRST_WASABI2_BLOCK 741213 — Wasabi 2.0 release, June 2022; 50 inputs was
    the minimum round size at its start;
  * Wasabi 2 standard denominations — 5,000 sats … 1,343.75 BTC: powers of 2,
    powers of 3, 2·3ⁱ, and 1/2/5·10ⁱ sats;
  * FIRST_WHIRLPOOL_BLOCK 570000 — Whirlpool launch, June 2019;
  * WHIRLPOOL_POOLS 0.001 / 0.01 / 0.05 / 0.5 BTC.

Deviations from Dumplings, on purpose (design.md decision 1): the generic rule
needs at least three equal outputs, not two, and allows fewer other outputs
than equal ones, not exactly as many.

Known false positives (design.md decision 8): the single-transaction rules
also match look-alikes — most of all the Wasabi 1 rule after the coordinator
address went away. crocs-muni/coinjoin-analysis (MIT) lists such transactions
per protocol in `false_cjtxs.json`; `coinjoin_false.json` carries their ids
(first 16 hex digits), and a listed transaction is never called a round of the
protocol it is listed for. Unlisted look-alikes still match.

Bitcoin Cash (add-cashfusion-detection): CashFusion marks every round it builds.
Electron Cash (MIT, `electroncash_plugins/fusion/util.py` `tx_from_components`,
`protocol.py` `FUSE_ID`) puts an output of value 0 first whose script is
OP_RETURN, a 4-byte push of `FUZ\\0` and a 32-byte push of the session hash. That
byte format is the rule (re-implemented, no code copied); fusion amounts are
random, so the round has no denomination and `equal-output` would miss it. After
it the generic `equal-output` rule runs (CashShuffle and other equal-amount
joins). The Wasabi and Whirlpool rules are Bitcoin's own and are not tried there.
"""
import json
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Dict, FrozenSet, List, Optional

COIN = 100_000_000

# --- constants (see docstring for sources)
FIRST_WASABI1_BLOCK = 530_500
FIRST_WASABI1_NO_COORD_ADDRESS_BLOCK = 610_000
WASABI1_COORDINATOR_ADDRESSES = frozenset({
    "bc1qs604c7jv6amk4cxqlnvuxv26hv3e48cds4m0ew",
    "bc1qa24tsgchvuxsaccp8vrnkfd85hrcpafg20kmjw",
})
WASABI1_BASE_DENOMINATION = COIN // 10          # 0.1 BTC
WASABI1_PRECISION = COIN // 50                  # ± 0.02 BTC
WASABI1_MIN_EQUAL = 10

FIRST_WASABI2_BLOCK = 741_213
WASABI2_MIN_INPUTS = 50
WASABI2_MIN_DENOM, WASABI2_MAX_DENOM = 5_000, 134_375_000_000
WASABI2_SHARE = 0.8

FIRST_WHIRLPOOL_BLOCK = 570_000
WHIRLPOOL_POOLS = frozenset({COIN // 1000, COIN // 100, COIN // 20, COIN // 2})
WHIRLPOOL_MIN, WHIRLPOOL_MAX = 5, 10
WHIRLPOOL_FEE_ROOM = 110_000                    # 0.0011 BTC above the pool size

GENERIC_MIN_EQUAL = 3
GENERIC_MARGIN = 10_000                         # 0.0001 BTC

PROTOCOLS = {
    "whirlpool": "Whirlpool",
    "wasabi1": "Wasabi 1.x",
    "wasabi2": "Wasabi 2.x",
    "equal-output": "equal-output (JoinMarket-like)",
    "cashfusion": "CashFusion",
}

# CashFusion: OP_RETURN, push 4 bytes `FUZ\0`, push 32 bytes (session hash)
CASHFUSION_PREFIX = "6a04" + b"FUZ\x00".hex() + "20"
CASHFUSION_SCRIPT_LEN = 39                      # bytes: 1 + (1 + 4) + (1 + 32)

P2WPKH = "v0_p2wpkh"
P2TR = "v1_p2tr"


def _wasabi2_denominations() -> frozenset:
    out = set()

    def add(series):
        for v in series:
            if WASABI2_MIN_DENOM <= v <= WASABI2_MAX_DENOM:
                out.add(v)

    add(2 ** i for i in range(64))
    add(3 ** i for i in range(40))
    add(2 * 3 ** i for i in range(40))
    for m in (1, 2, 5):
        add(m * 10 ** i for i in range(20))
    return frozenset(out)


WASABI2_DENOMINATIONS = _wasabi2_denominations()


FALSE_PATH = Path(__file__).with_name("coinjoin_false.json")


@lru_cache(maxsize=1)
def known_false() -> Dict[str, FrozenSet[str]]:
    """protocol -> txid prefixes crocs-muni lists as misdetected for it."""
    try:
        d = json.loads(FALSE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {p: frozenset(d.get(p) or ()) for p in PROTOCOLS}


FALSE_PREFIX = 16                               # hex digits kept per txid


def _listed_false(txid: str, protocol: str) -> bool:
    return bool(txid) and txid[:FALSE_PREFIX].lower() in known_false().get(protocol, frozenset())


def name(protocol: str) -> str:
    return PROTOCOLS.get(protocol, protocol)


def _script(o: dict) -> str:
    return o.get("scriptpubkey") or o.get("scriptpubkey_address") or ""


def _is_cashfusion(vin: List[dict], vout: List[dict]) -> bool:
    """At least two inputs and an output of value 0 carrying the CashFusion marker."""
    if len(vin) < 2:
        return False
    for o in vout:
        script = (o.get("scriptpubkey") or "").lower()
        if (int(o.get("value") or 0) == 0 and len(script) == 2 * CASHFUSION_SCRIPT_LEN
                and script.startswith(CASHFUSION_PREFIX)):
            return True
    return False


def _is_descending(values: List[int]) -> bool:
    return all(a >= b for a, b in zip(values, values[1:]))


def detect(tx: dict, chain: str = "btc") -> Optional[Dict]:
    """The CoinJoin protocol this transaction matches, or None.

    Returns {"protocol", "confidence", "denomination" (sats or None),
    "equal_outputs", "inputs", "outputs"}. On Bitcoin the rules are tried in
    the order wasabi2, wasabi1, whirlpool, equal-output; on Bitcoin Cash
    cashfusion, then equal-output; the first match wins. Other chains: None.
    """
    if chain not in ("btc", "bch"):
        return None
    vin = tx.get("vin") or []
    vout = tx.get("vout") or []
    if not vin or not vout or any(v.get("is_coinbase") for v in vin):
        return None
    if chain == "bch" and _is_cashfusion(vin, vout):
        return {"protocol": "cashfusion", "confidence": "high", "denomination": None,
                "equal_outputs": 0, "inputs": len(vin), "outputs": len(vout)}
    ins = [v.get("prevout") or {} for v in vin]
    if any(not p for p in ins):
        return None                     # no prevout: cannot judge (e.g. BlockCypher shape)
    in_vals = [int(p.get("value") or 0) for p in ins]
    out_vals = [int(o.get("value") or 0) for o in vout]
    groups = {v: c for v, c in Counter(out_vals).items() if c >= 2}
    if not groups:
        return None
    eq_val, eq_count = max(groups.items(), key=lambda kv: (kv[1], kv[0]))
    height = (tx.get("status") or {}).get("block_height")
    # an unconfirmed transaction is newer than every start height
    h = float("inf") if not height else int(height)
    in_types = [p.get("scriptpubkey_type") for p in ins]
    out_types = [o.get("scriptpubkey_type") for o in vout]
    segwit_only = all(t == P2WPKH for t in in_types) and all(t == P2WPKH for t in out_types)
    n_in, n_out = len(ins), len(vout)

    txid = tx.get("txid") or ""

    def allowed(protocol):
        return not _listed_false(txid, protocol)

    def result(protocol, confidence, denomination, equal):
        return {"protocol": protocol, "confidence": confidence, "denomination": denomination,
                "equal_outputs": equal, "inputs": n_in, "outputs": n_out}

    bitcoin_rules = chain == "btc"

    # Wasabi 2.x (WabiSabi): big rounds, standard denominations, sorted in and out
    if (bitcoin_rules and h >= FIRST_WASABI2_BLOCK and allowed("wasabi2")
            and all(t in (P2WPKH, P2TR) for t in in_types)
            and n_in >= WASABI2_MIN_INPUTS
            and _is_descending(in_vals) and _is_descending(out_vals)
            and sum(1 for v in out_vals if v in WASABI2_DENOMINATIONS) > n_out * WASABI2_SHARE):
        return result("wasabi2", "high", None, eq_count)

    # Wasabi 1.x (ZeroLink): ~0.1 BTC base denomination
    if bitcoin_rules and h >= FIRST_WASABI1_BLOCK and allowed("wasabi1"):
        if h < FIRST_WASABI1_NO_COORD_ADDRESS_BLOCK:
            w1 = (any(o.get("scriptpubkey_address") in WASABI1_COORDINATOR_ADDRESSES for o in vout)
                  and eq_count > 2)
        else:
            unique = sum(1 for c in Counter(out_vals).values() if c == 1)
            w1 = (segwit_only and eq_count >= WASABI1_MIN_EQUAL and n_in >= eq_count
                  and abs(eq_val - WASABI1_BASE_DENOMINATION) <= WASABI1_PRECISION
                  and unique >= 2)
        if w1:
            return result("wasabi1", "high", eq_val, eq_count)

    # Whirlpool (Samourai): 5–10 in = out, every output the pool size
    if bitcoin_rules and h >= FIRST_WHIRLPOOL_BLOCK and allowed("whirlpool") and segwit_only and WHIRLPOOL_MIN <= n_in <= WHIRLPOOL_MAX \
            and n_in == n_out and len(set(out_vals)) == 1:
        pool = out_vals[0]
        if (pool in WHIRLPOOL_POOLS and any(v == pool for v in in_vals)
                and all(pool <= v <= pool + WHIRLPOOL_FEE_ROOM for v in in_vals)):
            return result("whirlpool", "high", pool, n_out)

    # equal-output (JoinMarket and others)
    if len(groups) == 1 and eq_count >= GENERIC_MIN_EQUAL and allowed("equal-output"):
        others = [v for v in out_vals if v != eq_val]
        if (len(others) <= eq_count
                and len({_script(o) for o in vout}) >= eq_count
                and len({_script(p) for p in ins}) >= eq_count
                and max(in_vals) <= eq_val + max(others, default=0) - GENERIC_MARGIN):
            return result("equal-output", "medium", eq_val, eq_count)
    return None
