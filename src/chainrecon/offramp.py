"""Off-ramp detection — spotting exchange deposit addresses.

When laundered funds reach a centralised exchange, they almost never land on the
exchange's labelled hot wallet directly. They land on a per-user *deposit
address* the exchange generated, which then forwards the funds inward to the hot
wallet. There are millions of these, so they're not in any label list — but they
give themselves away by behaviour: a deposit address receives money and sends
almost all of it onward to one known exchange wallet.

Detecting them turns a plain "⚪ unknown wallet" into "→ Binance deposit address",
i.e. the cash-out point — the exact place an investigation hands off to a legal
request (the exchange holds the depositor's KYC).
"""
from typing import List, Optional

from chainrecon import assets, chains, heuristics
from chainrecon.labels import labels

# Where thefts mostly move as stablecoins, a deposit address sweeps those rather
# than the native coin (on Tron it may never send TRX at all).
STABLECOIN_CHAINS = {"tron": ("usdt", "usdc"), "sol": ("usdc", "usdt"), "ton": ("usdt",)}


def _one(address: str, chain: str, threshold: float, asset: Optional[dict]) -> Optional[dict]:
    me = chains.norm_addr(address, chain)
    rows = chains.transfers(address, chain, 1000, asset=asset)   # stored; shared with trace
    out_total = 0.0
    to_exchange = {}  # exchange_addr -> value
    for r in rows:
        to = r.get("to") or ""
        if r.get("from") != me or not to or not heuristics.is_payment(r):   # mixing, not a payment
            continue
        # a deposit with a memo (TON) is a customer paying into their own exchange
        # account — the memo is the lead (chains.exchange_deposits), not this address
        if r.get("memo") and labels.type_of(to) == "exchange":
            continue
        # on the XRP Ledger a tagged payment is the same: the tag names the customer at
        # the receiving service, so the sender is not a deposit address (add-xrp-chain)
        if chain == "xrp" and r.get("dest_tag") is not None:
            continue
        val = r.get("value", 0) or 0
        out_total += val
        # sending *into* another customer's deposit address is a cash-out by
        # this wallet, not evidence that this wallet is itself a deposit address
        if labels.type_of(to) == "exchange" and not labels.is_deposit(to):
            to_exchange[to] = to_exchange.get(to, 0.0) + val

    if out_total <= 0 or not to_exchange:
        return None

    forwarded = sum(to_exchange.values())
    fraction = forwarded / out_total
    if fraction < threshold:
        return None

    best = max(to_exchange, key=to_exchange.get)
    # a lead about this address, never a label for it (heuristics.py)
    return heuristics.mark({
        "exchange": labels.label_of(best),
        "company": labels.company(labels.label_of(best), best),
        "entity": (labels.lookup(best) or {}).get("entity"),
        "exchange_address": best,
        "forwarded": forwarded,
        "out_total": out_total,
        "fraction": fraction,
        "symbol": asset["symbol"] if asset else chains.symbol(chain),
    }, "offramp-forwarding")


def detect(address: str, chain: str = "eth", threshold: float = 0.6,
           asset: Optional[dict] = None, stablecoins: bool = True) -> Optional[dict]:
    """Is `address` acting as a deposit/forwarding address for a known exchange?

    Returns {exchange, exchange_address, forwarded, out_total, fraction, symbol,
    kind='heuristic', method='offramp-forwarding'}
    when at least `threshold` of outgoing value (in one asset) goes to labelled
    exchange wallets, otherwise None. Checks `asset` if given; otherwise the
    native coin and, on Tron and Solana, their stablecoins.
    """
    # an exchange's own labelled wallet moving funds between its wallets is not
    # a customer's deposit address
    if labels.type_of(address) == "exchange" and not labels.is_deposit(address):
        return None
    tries: List[Optional[dict]] = [asset]
    if asset is None and stablecoins:
        tries += [assets.resolve_asset(s, chain) for s in STABLECOIN_CHAINS.get(chain, ())]
    for a in tries:
        hit = _one(address, chain, threshold, a)
        if hit:
            return hit
    return None
