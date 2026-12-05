"""Self-verification: check the tool's own arithmetic against the chain.

A forensics tool that quietly miscounts is worse than no tool — its output
looks authoritative and gets pasted into reports. This module re-derives the
totals from what we parsed and compares them with the figures the chain index
reports independently, then says plainly whether the numbers agree.

It catches the two failure modes that matter:

  * **wrong maths** — e.g. crediting one wallet with funds a hundred others
    supplied, which is a real bug this tool once had;
  * **incomplete history** — when an address has more transactions than were
    fetched, so a conclusion is drawn from a slice rather than the whole
    record. That one is dangerous precisely because nothing looks broken.
"""
from typing import Dict, List, Optional

from chainrecon import chains, config
from chainrecon.fetchers import bitcoin

# how far computed and reported totals may drift before we complain
REL_TOLERANCE = 0.005     # 0.5%
ABS_TOLERANCE = 1e-6
# fee an account-based chain may charge per outgoing transaction, which never
# shows up as a transfer: the net-vs-balance check allows this much per tx
GAS_PER_TX = {"ton": 0.02}


def _within(a: float, b: float) -> bool:
    if a is None or b is None:
        return True
    diff = abs(a - b)
    return diff <= ABS_TOLERANCE or diff <= max(abs(a), abs(b)) * REL_TOLERANCE


def reconcile(address: str, chain: str = "btc", asset: Optional[dict] = None,
              limit: int = 1000) -> Dict:
    """Compare our parsed totals with the chain's own aggregates."""
    me = chains.norm_addr(address, chain)
    notes: List[str] = []
    if chain == "xrp" and asset is None:
        return _reconcile_xrp(address, me)

    try:
        rows = chains.transfers(address, chain, limit, asset=asset)
    except chains.ChainError as e:
        return {"status": "unavailable", "notes": [str(e)], "address": address,
                "chain": chain, "analysed": 0}

    got_in = sum(r["value"] for r in rows if r.get("to") == me)
    got_out = sum(r["value"] for r in rows if r.get("from") == me)

    # Miner fees are spent from the address but never arrive anywhere, so the
    # chain's "sent" figure exceeds what recipients received by exactly the fees.
    # Count each transaction's fee once, no matter how many outputs it had.
    fees_by_tx = {}
    for r in rows:
        if r.get("from") == me and "fee_share" in r:
            fees_by_tx[r.get("hash", "")] = r["fee_share"]
    fees = sum(fees_by_tx.values())

    ref_in = ref_out = ref_balance = None
    ref_tx = None

    change = {"received": 0.0, "sent": 0.0}
    read_txs = limit
    if chains.is_utxo(chain) and asset is None:
        read_txs = bitcoin._depth(limit, chain)
        try:
            s = bitcoin.stats(address, chain)
            ref_in, ref_out = s["received"], s["sent"]
            ref_balance, ref_tx = s["balance"], s["tx_count"]
        except bitcoin.BitcoinError as e:
            notes.append(f"chain totals unavailable: {e}")
        if ref_in is not None:
            # change back to itself is in both of the chain's totals and in neither of ours
            try:
                change = bitcoin.change(address, limit, chain)
            except bitcoin.BitcoinError as e:
                notes.append(f"change outputs unavailable: {e}")
            if change["received"] > 0:
                notes.append(f"{change['received']:.8f} came back to this address as change — the "
                             "chain counts it as received and as spent; it is added to both computed "
                             "totals (to the spent side in this address's share of the inputs)")
    else:
        try:
            ref_balance = chains.balance(address, chain)
        except chains.ChainError as e:
            notes.append(f"balance unavailable: {e}")

    # --- completeness -------------------------------------------------
    complete = True
    if ref_tx is not None:
        # rows are per-transfer, a tx can produce several — compare loosely
        if ref_tx > read_txs:
            complete = False
            notes.append(f"address has {ref_tx} transactions on chain but only "
                         f"{read_txs} were fetched — this is a partial view")
    elif len(rows) >= limit:
        complete = False
        notes.append(f"hit the {limit}-transfer fetch limit — history may be truncated")

    # --- arithmetic ---------------------------------------------------
    checks = []
    if ref_in is not None:
        ok = _within(got_in + change["received"], ref_in) or not complete
        checks.append(("received", got_in + change["received"], ref_in, ok))
    if ref_out is not None:
        # compare like with like: what recipients got, plus the fees we paid
        sent_incl_fees = got_out + fees + change["sent"]
        ok = _within(sent_incl_fees, ref_out) or not complete
        checks.append(("sent (incl. fees)", sent_incl_fees, ref_out, ok))
        if fees > 0:
            notes.append(f"of which {fees:.8f} went to miner fees across "
                         f"{len(fees_by_tx)} transaction(s) — recipients received "
                         f"{got_out:.8f}")
    if ref_in is None and ref_balance is not None and asset is None and complete:
        # no aggregate feed: fall back to net vs balance (fees make it inexact)
        net = got_in - got_out
        n_out = len({r.get("hash") for r in rows if r.get("from") == me})
        ok = abs(net - ref_balance) <= max(0.01, abs(ref_balance) * 0.02,
                                           GAS_PER_TX.get(chain, 0) * n_out)
        checks.append(("net vs balance", net, ref_balance, ok))
        if not ok:
            notes.append("net flow differs from the current balance; on account-based "
                         "chains gas costs explain small gaps, large ones do not")
            cosmos = (config.KEYLESS_EVM_APIS.get(chain) or {}).get("cosmos")
            from chainrecon import ibc as _ibc
            st = _ibc.status(me, chain) if cosmos else None
            if cosmos and (st is None or st.get("state") not in ("read",) or _ibc.open_pending(st)
                           or (st.get("blocks") or {}).get("state") in ("cut", "failed")):
                # the Cosmos side is read with the history (spec xrplevm-cosmos-side); the note
                # stays only when that read was cut, failed, not made, or left moves that settle
                # outside transactions unread (block events cut or failed; add-xrpl-evm-block-payouts)
                from chainrecon import addresses as _addrs
                alt = _addrs.cosmos_address(me, cosmos["hrp"])
                why = _ibc.status_note(me, chain) or "the Cosmos side was not read"
                notes.append(f"on {chain} the same account also moves coins on the chain's Cosmos side "
                             f"(IBC transfers, bank sends, staking) — {why}; look up "
                             f"{alt} at {cosmos['explorer'].format(alt)}")

    failed = [c for c in checks if not c[3]]
    strong = ref_in is not None or ref_out is not None   # gross totals from the chain
    if failed:
        status = "mismatch"
        for name, got, ref, _ in failed:
            notes.append(f"{name}: computed {got:.8f}, chain reports {ref:.8f} "
                         f"(off by {abs(got-ref):.8f})")
    elif not complete:
        status = "partial"
    elif checks and strong:
        status = "verified"
    elif checks:
        # only the balance reconciled: weaker evidence, so don't claim more
        status = "consistent"
        notes.append("this chain publishes no independent gross totals, so only the "
                     "net balance could be checked — per-counterparty attribution "
                     "is not cross-verified")
    else:
        status = "unchecked"
        notes.append("no independent totals available for this chain — "
                     "figures could not be cross-checked")

    return {
        "address": address, "chain": chain, "status": status,
        "analysed": len(rows), "chain_tx_count": ref_tx, "complete": complete,
        "computed_received": got_in, "chain_received": ref_in,
        "computed_sent": got_out, "chain_sent": ref_out, "fees": fees,
        "chain_balance": ref_balance,
        "checks": [{"name": n, "computed": g, "chain": r, "ok": o} for n, g, r, o in checks],
        "notes": notes,
    }


def _reconcile_xrp(address: str, me: str) -> Dict:
    """XRP Ledger: the balance of the validated ledger against what the history read
    explains — XRP received and sent in transfer rows, fees, and the other balance
    moves the metadata records (escrows, offers, AMM). The ledger publishes no gross
    totals, so a match is `consistent`, never `verified`. The reserve is locked in
    the balance, not missing (add-xrp-chain decision 9)."""
    from chainrecon.fetchers import xrpl
    base = {"address": address, "chain": "xrp", "chain_tx_count": None, "chain_received": None,
            "chain_sent": None}
    if chains.OFFLINE:
        return {**base, "status": "unchecked", "analysed": 0, "complete": False, "checks": [],
                "notes": ["the XRP Ledger check reads the history's metadata online; run without --offline"]}
    try:
        txs, more = xrpl.account_tx(me, pages=chains.history_pages())
        info = xrpl.account_info(me)
    except xrpl.XrplError as e:
        return {**base, "status": "unavailable", "notes": [str(e)], "analysed": 0}
    rows = xrpl.transfers(me, txs)
    native = [r for r in rows if not r.get("contract") and r.get("kind") != "dex"]
    got_in = sum(r["value"] for r in native if r.get("to") == me)
    got_out = sum(r["value"] for r in native if r.get("from") == me)
    moves = xrpl.balance_moves(me, txs)
    other = round(moves["total"] - (got_in - got_out - moves["fees"]), 6)
    bal = int(info["account_data"].get("Balance") or 0) / xrpl.DROPS
    owner = int(info["account_data"].get("OwnerCount") or 0)
    r_base, r_inc = xrpl.reserve()
    locked = r_base + owner * r_inc
    notes = [f"{locked:g} XRP of the balance is the reserve ({r_base:g} XRP base + {owner} ledger "
             f"object(s) × {r_inc:g} XRP) — locked, not missing",
             f"fees paid: {moves['fees']:.6f} XRP; other balance moves (escrows, offers, AMM): {other + 0.0:.6f} XRP"]
    checks = []
    if more:
        status = "partial"
        notes.insert(0, f"history cut after {xrpl.LAST_PAGES} page(s) — raise --history-pages to check the balance")
    else:
        ok = abs(moves["total"] - bal) <= ABS_TOLERANCE
        checks.append(("net vs balance", moves["total"], bal, ok))
        status = "consistent" if ok else "mismatch"
        if ok:
            notes.append("the XRP Ledger publishes no independent gross totals, so only the balance "
                         "could be checked")
        else:
            notes.append(f"net vs balance: computed {moves['total']:.6f}, ledger reports {bal:.6f}")
    return {**base, "status": status, "analysed": len(txs), "complete": not more,
            "computed_received": got_in, "computed_sent": got_out, "fees": moves["fees"],
            "chain_balance": bal, "reserve": locked, "other_moves": other,
            "checks": [{"name": n, "computed": g, "chain": r, "ok": o} for n, g, r, o in checks],
            "notes": notes}


def headline(v: Dict) -> str:
    """One line a human can act on."""
    return {
        "verified": "Verified — gross totals match the chain independently.",
        "consistent": "Consistent — the balance reconciles, but this chain offers no "
                      "independent gross totals, so attribution is only partly checked.",
        "partial": "Partial view — only some of this address's history was read, "
                   "so totals are a floor, not the whole picture.",
        "mismatch": "MISMATCH — the computed totals disagree with the chain. "
                    "Do not rely on this output until it is explained.",
        "unchecked": "Not cross-checked — no independent totals for this chain.",
        "unavailable": "Could not reach the chain to verify.",
    }.get(v.get("status"), "Unknown verification state.")
