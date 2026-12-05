"""Heuristic results are marked as such and never become labels.

A label says who an address belongs to, on the word of a source (known.json, an
official list, an imported dataset). A heuristic says what an address *looks
like* from its behaviour: a wallet that forwards most of what it gets to an
exchange is probably a deposit address there; wallets that co-sign inputs or
share a first funder are probably one party. That is a lead, not an
attribution, and it is wrong often enough that it must not be stored in the
label database or shown where a label is shown (spec "Attributions and
heuristics stay apart", design.md decision 13).

Every heuristic result carries `kind = "heuristic"` and the `method` that
produced it, so the terminal, `/api/*` JSON and case files can say so.
"""
from typing import Dict

HEURISTIC = "heuristic"

# method -> what it assumes, in one line (shown next to the result)
METHODS: Dict[str, str] = {
    "offramp-forwarding": "forwards most of what it receives to one exchange's wallets, "
                          "so it is probably a deposit address there",
    "first-funder": "the first payment into a wallet came from the wallet that set it up",
    "gas-funding": "wallets whose first gas came from the same wallet were probably set up by one party",
    "common-input": "addresses that co-sign inputs of one transaction are probably one owner's",
    "bridge-timing": "a same-address arrival on another chain with a matching amount soon after "
                     "a bridge deposit is probably the same funds",
    "coinjoin": "equal outputs and many unrelated inputs in one transaction mean a CoinJoin round, "
                "so the funds' path through it cannot be followed",
    "lightning-channel": "a P2WSH output spent with a sorted 2-of-2 multisig script (BOLT 3 funding script) "
                         "is a Lightning channel, so payments inside it are off-chain",
    "mixer-cluster": "addresses that co-signed inputs with a custodial mixer's published addresses "
                     "are probably that mixer's wallets",
    "tornado-address-match": "the address that deposited into a Tornado Cash pool also received a withdrawal "
                             "from it, so the withdrawal probably pays out that deposit",
    "tornado-gas-price": "a deposit and a withdrawal (no relayer, before London) paid the same gas price and no "
                         "other transaction of the pool near them did, so one wallet probably sent both",
    "tornado-linked-addresses": "the depositor and the recipient moved funds between each other outside Tornado "
                                "Cash, so they are probably one party",
    "tornado-multi-denomination": "one address deposited a mix of Tornado Cash pools within a day and one address "
                                  "withdrew exactly the same mix within a day, so the withdrawals probably pay out "
                                  "those deposits",
    "tornado-fifo": "matched first-in, first-out in time order within the pool; it is the weakest rule and "
                    "says only which withdrawals are nearest",
    "fan-out": "one address paying many different addresses within a day is how funds are split for "
               "layering, but payroll, airdrops and own-wallet top-ups look the same",
    "fan-in": "many different addresses paying one address within a day is how split funds are swept "
              "together, but a shop or a collection wallet looks the same",
    "gather-scatter": "an address that sweeps funds from many and splits them over many again within a day "
                      "is probably a layering hop",
    "scatter-gather": "funds split over several addresses that all pay the same other address soon after "
                      "were probably moved by one party through throwaway wallets",
    "cycle": "funds that come back to their first sender through other addresses in time order may be "
             "round-tripped to blur their origin; refunds and own transfers look the same",
    "bipartite": "several addresses that each pay several of the same other addresses within a day may be "
                 "one party spreading funds over its wallets; customers of one service paying its deposit "
                 "addresses look the same",
    "stack": "funds spread from several addresses over several others and on again over a third set "
             "within a day are probably layered through throwaway wallets by one party",
    "xmr-atomic-swap": "a P2WSH output spent with the script <A> CHECKSIGVERIFY <B> CHECKSIG is the lock "
                       "of a BTC→Monero atomic swap, so the other side of the trade is on Monero",
}


def mark(result: dict, method: str) -> dict:
    """Mark a result dict as heuristic with its method (in place; returns it)."""
    if method not in METHODS:
        raise ValueError(f"unknown heuristic method {method!r}")
    result["kind"] = HEURISTIC
    result["method"] = method
    return result


# transfer rows that are not payments between two owners: a CoinJoin round (many
# owners mixing) and a coinbase (newly mined coins, no sender) — they count in
# balances but never as a counterparty (specs coinjoin-detection, mining-pools); so does
# a UTXO input or output without an address, `script:<type>` (spec script-outputs); so do
# XRPL EVM's Cosmos-side moves with a module account — staking rewards, stakes,
# governance deposits (add-xrpl-evm-staking-rows decision 3)
NOT_PAYMENTS = frozenset({"coinjoin", "coinbase", "dex", "script", "reward", "stake", "gov-deposit"})


def is_payment(row: dict) -> bool:
    """A transfer row that is a payment from one owner to another."""
    return row.get("kind") not in NOT_PAYMENTS


def is_heuristic(result) -> bool:
    return isinstance(result, dict) and result.get("kind") == HEURISTIC


def tag(method: str) -> str:
    """Short marker for text output: 'heuristic: offramp-forwarding'."""
    return f"heuristic: {method}"


def describe(method: str) -> str:
    return f"Heuristic ({method}): {METHODS[method]}. A lead, not an attribution."
