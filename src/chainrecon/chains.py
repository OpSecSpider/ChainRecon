"""Unified multi-chain adapter.

Every supported network — EVM (Etherscan v2), Bitcoin (UTXO, mempool.space),
Tron (TronGrid) and Solana (JSON-RPC) — is normalized to the same transfer row:

    {"from", "to", "value", "timestamp", "hash", "symbol", "contract"?}

so the tracing engine, profiles and the web graph work identically everywhere.

Native coins and tokens are kept strictly separate: summing 5 TRX with 250 USDT
would be meaningless, so a caller always asks for one asset at a time.
"""
import contextlib
import math
import contextvars
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from typing import List, Dict, Optional, Tuple

from chainrecon import config
from chainrecon import addresses as _addresses
from chainrecon import assets
from chainrecon import spam as _spam
from chainrecon import axelar as _axelar
from chainrecon import ibc as _ibc
from chainrecon.labels import labels as _labels
from chainrecon.fetchers import etherscan, bitcoin, http as _http, tron, solana, ton, xrpl

EVM_CHAINS = set(config.CHAINS)
NON_EVM = {"btc", "ltc", "doge", "bch", "tron", "sol", "ton", "xrp"}
ALL_CHAINS = sorted(EVM_CHAINS | NON_EVM)

SYMBOL = {"eth": "ETH", "bsc": "BNB", "polygon": "MATIC", "arbitrum": "ETH",
          "optimism": "ETH", "base": "ETH", "btc": "BTC", "ltc": "LTC", "doge": "DOGE", "bch": "BCH", "tron": "TRX", "sol": "SOL",
          "ton": "TON", "xrp": "XRP",
          "linea": "ETH", "mantle": "MNT", "sonic": "S", "unichain": "ETH", "celo": "CELO",
          "abstract": "ETH", "berachain": "BERA", "worldchain": "ETH", "sei": "SEI", "hyperevm": "HYPE",
          "monad": "MON", "plasma": "XPL", "stable": "USDT0",
          "avalanche": "AVAX", "xrplevm": "XRP", "gnosis": "XDAI"}

EXPLORER = {
    "eth": "https://etherscan.io/address/{}", "bsc": "https://bscscan.com/address/{}",
    "polygon": "https://polygonscan.com/address/{}", "arbitrum": "https://arbiscan.io/address/{}",
    "optimism": "https://optimistic.etherscan.io/address/{}", "base": "https://basescan.org/address/{}",
    "btc": "https://mempool.space/address/{}", "ltc": "https://litecoinspace.org/address/{}",
    "doge": "https://blockchair.com/dogecoin/address/{}",
    "bch": "https://blockchair.com/bitcoin-cash/address/{}", "tron": "https://tronscan.org/#/address/{}",
    "sol": "https://solscan.io/account/{}", "ton": "https://tonviewer.com/{}",
    "xrp": "https://xrpscan.com/account/{}",
    "linea": "https://lineascan.build/address/{}", "mantle": "https://mantlescan.xyz/address/{}",
    "sonic": "https://sonicscan.org/address/{}", "unichain": "https://uniscan.xyz/address/{}",
    "celo": "https://celoscan.io/address/{}",
    "abstract": "https://abscan.org/address/{}",
    "berachain": "https://berascan.com/address/{}",
    "worldchain": "https://worldscan.org/address/{}",
    "sei": "https://seiscan.io/address/{}",
    "hyperevm": "https://hyperevmscan.io/address/{}",
    "monad": "https://monadscan.com/address/{}",
    "plasma": "https://plasmascan.to/address/{}",
    "stable": "https://stablescan.xyz/address/{}",
    "avalanche": "https://snowtrace.io/address/{}",
    "xrplevm": "https://explorer.xrplevm.org/address/{}",
    "gnosis": "https://gnosisscan.io/address/{}",
}

TX_EXPLORER = {
    "eth": "https://etherscan.io/tx/{}", "bsc": "https://bscscan.com/tx/{}",
    "polygon": "https://polygonscan.com/tx/{}", "arbitrum": "https://arbiscan.io/tx/{}",
    "optimism": "https://optimistic.etherscan.io/tx/{}", "base": "https://basescan.org/tx/{}",
    "btc": "https://mempool.space/tx/{}", "ltc": "https://litecoinspace.org/tx/{}",
    "doge": "https://blockchair.com/dogecoin/transaction/{}",
    "bch": "https://blockchair.com/bitcoin-cash/transaction/{}", "tron": "https://tronscan.org/#/transaction/{}",
    "sol": "https://solscan.io/tx/{}", "ton": "https://tonviewer.com/transaction/{}",
    "xrp": "https://xrpscan.com/tx/{}",
    "linea": "https://lineascan.build/tx/{}", "mantle": "https://mantlescan.xyz/tx/{}",
    "sonic": "https://sonicscan.org/tx/{}", "unichain": "https://uniscan.xyz/tx/{}",
    "celo": "https://celoscan.io/tx/{}",
    "abstract": "https://abscan.org/tx/{}",
    "berachain": "https://berascan.com/tx/{}",
    "worldchain": "https://worldscan.org/tx/{}",
    "sei": "https://seiscan.io/tx/{}",
    "hyperevm": "https://hyperevmscan.io/tx/{}",
    "monad": "https://monadscan.com/tx/{}",
    "plasma": "https://plasmascan.to/tx/{}",
    "stable": "https://stablescan.xyz/tx/{}",
    "avalanche": "https://snowtrace.io/tx/{}",
    "xrplevm": "https://explorer.xrplevm.org/tx/{}",
    "gnosis": "https://gnosisscan.io/tx/{}",
}

_UPSTREAM_ERRORS = (etherscan.EtherscanError, bitcoin.BitcoinError,
                    tron.TronError, solana.SolanaError, ton.TonError, xrpl.XrplError)


class ChainError(RuntimeError):
    pass


def is_evm(chain: str) -> bool:
    return chain in EVM_CHAINS


def is_utxo(chain: str) -> bool:
    """Bitcoin, Litecoin, Dogecoin, Bitcoin Cash: outputs and inputs, no tokens read."""
    return chain in bitcoin.UTXO_CHAINS


def case_sensitive(chain: str) -> bool:
    """Bitcoin/Tron/Solana use base58 — address case is significant."""
    return chain in NON_EVM


def norm_addr(address: str, chain: str) -> str:
    if chain == "ton":        # one account, several spellings: compare the one wallets show
        return _addresses.ton_friendly(address) or address
    if chain == "xrp":        # an X-address is the classic address plus a tag
        return _addresses.xrp_split(address)[0]
    if chain == "bch":        # legacy, bare and prefixed spellings: the prefixed CashAddr
        return _addresses.bch_cashaddr(address) or address
    return address if case_sensitive(chain) else address.lower()


def symbol(chain: str) -> str:
    return SYMBOL.get(chain, "?")


def explorer_url(address: str, chain: str) -> str:
    return EXPLORER.get(chain, EXPLORER["eth"]).format(address)


def tx_url(tx_hash: str, chain: str) -> str:
    base = TX_EXPLORER.get(chain, TX_EXPLORER["eth"])
    if isinstance(tx_hash, str) and tx_hash.startswith("block:") and base.endswith("/tx/{}"):
        # paid in a block's end events, no transaction (add-xrpl-evm-block-payouts decision 3)
        return base[:-len("tx/{}")] + "block/" + tx_hash[len("block:"):].split("#")[0]
    return base.format(tx_hash)


def check(chain: str) -> None:
    if chain not in ALL_CHAINS:
        raise ChainError(f"unsupported chain '{chain}'. Options: {ALL_CHAINS}")


def balance(address: str, chain: str = "eth") -> float:
    check(chain)
    try:
        if is_evm(chain):
            return etherscan.get_balance(address, chain)
        if is_utxo(chain):
            return bitcoin.balance(address, chain)
        if chain == "tron":
            return tron.balance(address)
        if chain == "sol":
            return solana.balance(address)
        if chain == "ton":
            return ton.balance(address)
        if chain == "xrp":
            return xrpl.balance(norm_addr(address, chain))
    except _UPSTREAM_ERRORS as e:
        raise ChainError(str(e))
    return 0.0


# ---------- normalized row builders ----------

# How many pages of each EVM native list one read may take (--history-pages, 1–20).
HISTORY_PAGES = 5
HISTORY_PAGES_MIN, HISTORY_PAGES_MAX = 1, 20
# A web request's own `pages` (design.md decision 4). The Flask server answers each
# request on its own thread, so a context variable keeps one request's cap from
# leaking into another; the CLI sets HISTORY_PAGES once per process.
_PAGES_OVERRIDE: "contextvars.ContextVar[Optional[int]]" = contextvars.ContextVar(
    "history_pages", default=None)


def history_pages() -> int:
    """The page cap in force: this request's `pages` if set, else HISTORY_PAGES."""
    n = _PAGES_OVERRIDE.get()
    return max(HISTORY_PAGES_MIN, int(HISTORY_PAGES if n is None else n))


@contextlib.contextmanager
def pages_cap(n: Optional[int]):
    """Run a block with its own page cap (None keeps the process default)."""
    token = _PAGES_OVERRIDE.set(n)
    try:
        yield
    finally:
        _PAGES_OVERRIDE.reset(token)


@dataclass
class History:
    """What one EVM native read covered, both lists (normal and internal) together.

    `pages`: the most pages either list took. `rows`: normalised rows read. `dust`:
    rows that do not count toward --limit (not sent by the address, below the dust
    threshold). `cut`: a list stopped after a full page — at the page cap, or where
    the block cursor could not go further — so older transfers were not read.
    `complete`: both lists ended on a short page, the whole history is in the rows."""
    pages: int = 0
    rows: int = 0
    dust: int = 0
    oldest_ts: Optional[int] = None
    oldest_block: Optional[int] = None
    newest_block: Optional[int] = None
    cut: bool = False
    complete: bool = False
    calls: int = 0          # native Tron: transactions read that moved no TRX (in rows and dust)
    newest_ts: Optional[int] = None   # Tron: the newest item read (seconds), where an increment starts
    indexing: bool = False  # the explorer had not finished indexing a list (Blockscout status 2): cut, not stored

    def as_dict(self) -> Dict:
        return asdict(self)


def _evm_row(tx: dict, chain: str, internal: bool) -> Optional[Dict]:
    """One normalised native row, or None for what moved nothing (a failed call,
    a zero-value internal row)."""
    if str(tx.get("isError", "0")) == "1":
        return None
    try:
        val = int(tx.get("value", 0)) / config.WEI
    except (TypeError, ValueError):
        val = 0.0
    if internal and val <= 0:
        return None
    row = {"from": tx.get("from", "").lower(), "to": (tx.get("to") or "").lower(),
           "value": val, "timestamp": int(tx.get("timeStamp", "0") or 0),
           "hash": tx.get("hash", ""), "symbol": symbol(chain)}
    if internal:
        row["internal"] = True
    return row


def _block(tx: dict) -> Optional[int]:
    try:
        return int(tx.get("blockNumber"))
    except (TypeError, ValueError):
        return None


def _tx_key(tx: dict, internal: bool):
    """What makes a list entry the same entry when a boundary block is read twice.
    One transaction can hold several internal transfers, so those need more than the hash."""
    h = tx.get("hash", "")
    if internal:
        return (h, (tx.get("from") or "").lower(), (tx.get("to") or "").lower(),
                str(tx.get("value", "")), str(tx.get("traceId", "")))
    return h or (str(tx.get("blockNumber", "")), (tx.get("from") or "").lower(),
                 (tx.get("to") or "").lower(), str(tx.get("value", "")))


# A chain whose native coin is also an ERC-20 contract. On Celo, CELO sent through
# the token interface (a contract call with value 0) is only an ERC-20 Transfer event:
# txlist shows value 0 and no internal row. Plain CELO sends make no event. So the
# native history there is txlist + txlistinternal + this contract's tokentx rows not
# already in the first two, and the all-token history leaves the contract out
# (add-free-evm-chains decision 6, checked on chain 2026-11-30). Stable's gas coin
# USDT0 is the same kind of double, except that a plain send there does emit the
# token's Transfer too, so the dedup below does most of the work
# (add-more-free-evm-chains decision 4). Polygon's POL system contract emits a token
# event only for a transfer() call on it with the POL as transaction value; txlist and
# txlistinternal show that move as two halves through the contract (sender → 0x…1010,
# 0x…1010 → receiver), which the token row replaces (fix-native-token-double-row
# decisions 1, 2, checked on chain 2026-12-01). XRPL EVM's XRP 0xEeee…EEeE is
# listed only for moves its bank makes (bridged XRP minted from 0x0, burned to 0x0);
# a plain send makes no token row there (add-xrpl-evm-axelar decision 4, checked on
# chain 2026-12-03), and axelar.mark_coin_rows shows those rows from or to Axelar's ITS.
NATIVE_TOKEN = {"celo": "0x471ece3750da237f93b8e339c536989b8978a438",
                "stable": "0x779ded0c9e1022225f8e0630b35a9b54be713736",
                "polygon": "0x0000000000000000000000000000000000001010",
                "xrplevm": "0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"}

# Contracts the all-token history leaves out because they are the chain's coin: every
# NATIVE_TOKEN entry, plus Abstract's ETH L2BaseToken, whose events only mirror moves
# the native lists already hold (and fee refunds from the bootloader), so it is not
# read as native either (fix-native-token-double-row decision 3).
COIN_CONTRACT = {**NATIVE_TOKEN, "abstract": "0x000000000000000000000000000000000000800a"}


def _native_token_row(tx: dict, chain: str) -> Optional[Dict]:
    """A tokentx row of the chain's native-coin contract as a native row."""
    r = _token_row(tx, chain, NATIVE_TOKEN[chain])
    if r is None or not r["value"] > 0:
        return None
    return {"from": r["from"], "to": r["to"], "value": r["value"],
            "timestamp": r["timestamp"], "hash": r["hash"], "symbol": symbol(chain)}


# decimals of each NATIVE_TOKEN contract: Stable's USDT0 event carries 6 while the
# native value carries 18 (56.141036979 native is a 56.141036 event, seen live
# 2026-11-30), so a move is compared at the token's precision, cut down, not rounded
NATIVE_TOKEN_DECIMALS = {"celo": 18, "stable": 6, "polygon": 18, "xrplevm": 18}


def _same_move(row: Dict, decimals: int = 18):
    units = math.floor(row.get("value", 0.0) * 10 ** decimals + 1e-3)
    return (row.get("hash", ""), row.get("from", ""), row.get("to", ""), units)


def _add_native_token(rows: List[Dict], extra: List[Dict], chain: str = "") -> List[Dict]:
    """`extra` rows (native-coin contract events) not already a native or internal row.
    A normal or internal row that is half of an extra row's move through the coin
    contract (sender → contract or contract → receiver, same hash and amount) is
    replaced by it, so the address sees its real counterpart (Polygon's transfer() on
    0x…1010)."""
    dec = NATIVE_TOKEN_DECIMALS.get(chain, 18)
    con = NATIVE_TOKEN.get(chain, "")
    halves = set()
    for r in extra:
        h, f, t, units = _same_move(r, dec)
        halves.add((h, f, con, units))
        halves.add((h, con, t, units))
    if con:
        rows = [r for r in rows if _same_move(r, dec) not in halves]
    have = {_same_move(r, dec) for r in rows}
    return rows + [r for r in extra if _same_move(r, dec) not in have]


def _counts(row: Dict, me: str, threshold: float) -> bool:
    """Whether a native row counts toward --limit: the address's own sends whatever
    the value, anything else at or above the dust threshold."""
    return row["from"] == me or (row["value"] > 0 and row["value"] >= threshold)


def _evm_list(fetch, address: str, chain: str, limit: int, max_pages: int,
              since: Optional[int] = None, *, build, key, counts,
              contract: Optional[str] = None) -> Tuple[List[Dict], Dict]:
    """One Etherscan list (txlist, txlistinternal or tokentx), newest first, page by page.

    `build(tx)` makes the normalised row (None: nothing moved, not kept); `key(tx)`
    says when two list entries are the same entry; `counts(row)` whether a row
    counts toward --limit (native: `_counts`; token: `_token_counts`). `contract`
    is passed to the fetcher (Etherscan's contractaddress) only when set.

    Another page is read only while the last one was full and fewer than `limit`
    rows count — for native lists the address's own sends, whatever the value, or
    anything at or above the dust threshold — up to `max_pages`. Page 1 is exactly the call
    ChainRecon always made; page k+1 passes `endblock` = the lowest block of page
    k. That boundary block comes back again, so entries are de-duplicated; a page
    with nothing new ends the list as cut (it is also what a fetcher that ignores
    `endblock` gives). A page a few rows short of full counts as full
    (`etherscan.maybe_full`): Etherscan can leave rows out of a page.

    `since` (a stored newest block) reads only blocks from there on, every page
    passing `startblock`: the list then goes on until a page is short — the stored
    part is reached — whatever counts, and is cut (a gap) only at the page cap."""
    page_size = max(1, min(int(limit), etherscan.MAX_OFFSET))
    seen = set()
    rows: List[Dict] = []
    info = {"pages": 0, "dust": 0, "cut": False, "complete": False,
            "oldest_block": None, "newest_block": None, "indexing": False}
    counting = 0
    endblock = None
    while True:
        # only the keywords in use: page 1 of a plain read is the call old fetchers take
        kw = {} if endblock is None else {"endblock": endblock}
        if since is not None:
            kw["startblock"] = since
        if contract:
            kw["contract"] = contract
        raw = fetch(address, chain, limit=page_size, **kw)     # what one request asks
        info["pages"] += 1
        info["indexing"] = info["indexing"] or bool(getattr(raw, "incomplete", False))
        full = etherscan.maybe_full(len(raw), page_size)     # a few rows short may go on
        new = 0
        lowest = None
        unpageable = False
        for tx in raw:
            blk = _block(tx)
            if blk is None:
                unpageable = True
            else:
                lowest = blk if lowest is None else min(lowest, blk)
                if info["newest_block"] is None or blk > info["newest_block"]:
                    info["newest_block"] = blk
                if info["oldest_block"] is None or blk < info["oldest_block"]:
                    info["oldest_block"] = blk
            k = key(tx)
            if k in seen:
                continue
            seen.add(k)
            new += 1
            row = build(tx)
            if row is None:
                continue
            rows.append(row)
            if counts(row):
                counting += 1
            else:
                info["dust"] += 1
        raw = None                      # only normalised rows are kept (design decision 9)
        if not full:
            info["complete"] = True
            break
        if new == 0 or unpageable or lowest is None:
            info["cut"] = True          # a full page, and the cursor cannot get below it
            break
        if counting >= limit and since is None:
            break                       # enough that matters: not cut, just not all of it
        if info["pages"] >= max_pages:
            info["cut"] = True
            break
        endblock = lowest
    if info["indexing"]:                # rows may be missing: never a complete list
        info["cut"], info["complete"] = True, False
    return rows, info


def _evm_forward(fetch, address: str, chain: str, limit: int, max_pages: int, *,
                 build, key) -> Tuple[List[Dict], Dict]:
    """The first `limit` entries of one Etherscan list, oldest first, page by page
    (fix-etherscan-page-size decision 2).

    Each page asks `sort=asc` from `startblock` = the highest block of the last page.
    A full page's highest block is dropped and read again whole from the next page,
    so no block is split. The read ends when `limit` entries are in, on a short page
    (the list's end), or at `max_pages` — then it is cut, as it is when a full page
    sits in one block (or has no block numbers) and the cursor cannot move. A page a
    few rows short of full counts as full (`etherscan.maybe_full`)."""
    page_size = max(1, min(int(limit), etherscan.MAX_OFFSET))
    seen = set()
    entries: List[dict] = []
    info = {"pages": 0, "cut": False, "indexing": False}
    startblock = None
    while True:
        kw = {} if startblock is None else {"startblock": startblock}
        raw = fetch(address, chain, limit=page_size, sort="asc", **kw)
        info["pages"] += 1
        info["indexing"] = info["indexing"] or bool(getattr(raw, "incomplete", False))
        full = etherscan.maybe_full(len(raw), page_size)
        fresh = [tx for tx in raw if key(tx) not in seen]
        blocks = [_block(tx) for tx in fresh]
        top = max((b for b in blocks if b is not None), default=None)
        stop = (not full or len(entries) + len(fresh) >= limit or info["pages"] >= max_pages
                or top is None or None in blocks or min(blocks) == top)
        if not stop:
            fresh = [tx for tx, b in zip(fresh, blocks) if b < top]     # read again from `top`
        for tx in fresh:
            seen.add(key(tx))
        entries += fresh
        raw = fresh = None
        if stop:
            info["cut"] = full and len(entries) < limit
            break
        startblock = top
    info["cut"] = info["cut"] or info["indexing"]
    rows = [r for r in (build(tx) for tx in entries[:limit]) if r]
    return rows, info


def _evm_native(address: str, chain: str, limit: int, oldest: bool = False,
                since: Optional[int] = None) -> Tuple[List[Dict], History]:
    """The native coin moved: normal transactions plus internal ones (sent by contracts —
    withdrawals from mixers and exchanges, ETH back from swaps). Failed calls moved nothing.

    Newest first, each list pages back past dust up to HISTORY_PAGES (see `_evm_list`);
    the History says how far the read got. `oldest` reads the first `limit` entries of
    each list from the start of the history instead, paging forward (`_evm_forward`).
    `since` reads only from that block on (see `_evm_list`); the History then covers
    that increment, `complete` meaning it reached `since`."""
    hist = History()
    if oldest:
        rows = []
        pages = history_pages()
        for fetch, internal in ((etherscan.get_txs, False), (etherscan.get_internal_txs, True)):
            got, info = _evm_forward(fetch, address, chain, limit, pages,
                                     build=lambda tx, i=internal: _evm_row(tx, chain, i),
                                     key=lambda tx, i=internal: _tx_key(tx, i))
            rows += got
            hist.pages = max(hist.pages, info["pages"])
            hist.cut = hist.cut or info["cut"]
            hist.indexing = hist.indexing or info["indexing"]
        if chain in NATIVE_TOKEN:
            con = NATIVE_TOKEN[chain]
            got, info = _evm_forward(lambda a, c, limit, **kw: etherscan.get_token_txs(
                                         a, c, limit=limit, contract=con, **kw),
                                     address, chain, limit, pages,
                                     build=lambda tx: _native_token_row(tx, chain), key=_token_key)
            rows = _axelar.mark_coin_rows(_add_native_token(rows, got, chain), chain)
            hist.pages = max(hist.pages, info["pages"])
            hist.cut = hist.cut or info["cut"]
            hist.indexing = hist.indexing or info["indexing"]
        hist.complete = False           # a start-of-history slice, never the whole of it
    else:
        pages = history_pages()
        me, threshold = address.lower(), _spam.dust_threshold(chain)

        def counts(row):
            return _counts(row, me, threshold)
        normal, a = _evm_list(etherscan.get_txs, address, chain, limit, pages, since,
                              build=lambda tx: _evm_row(tx, chain, False),
                              key=lambda tx: _tx_key(tx, False), counts=counts)
        inner, b = _evm_list(etherscan.get_internal_txs, address, chain, limit, pages, since,
                             build=lambda tx: _evm_row(tx, chain, True),
                             key=lambda tx: _tx_key(tx, True), counts=counts)
        rows = normal + inner
        infos = [a, b]
        if chain in NATIVE_TOKEN:
            extra, c = _evm_list(etherscan.get_token_txs, address, chain, limit, pages, since,
                                 build=lambda tx: _native_token_row(tx, chain), key=_token_key,
                                 counts=counts, contract=NATIVE_TOKEN[chain])
            rows = _axelar.mark_coin_rows(_add_native_token(rows, extra, chain), chain)
            infos.append(c)
        hist.pages = max(i["pages"] for i in infos)
        hist.dust = sum(i["dust"] for i in infos)
        hist.cut = any(i["cut"] for i in infos)
        hist.complete = all(i["complete"] for i in infos)
        hist.indexing = any(i["indexing"] for i in infos)
        blocks = [i["oldest_block"] for i in infos if i["oldest_block"] is not None]
        hist.oldest_block = min(blocks) if blocks else None
        blocks = [i["newest_block"] for i in infos if i["newest_block"] is not None]
        hist.newest_block = max(blocks) if blocks else None
    # XRPL EVM's Cosmos side: bank sends, IBC transfers, fees (spec xrplevm-cosmos-side)
    if _ibc.has_cosmos_side(chain):
        have = {(r.get("hash"), r.get("from"), r.get("to")) for r in rows}
        rows = rows + [r for r in _ibc.history_rows(address, chain)
                       if (r.get("hash"), r.get("from"), r.get("to")) not in have]
    hist.rows = len(rows)
    stamps = [r["timestamp"] for r in rows if r.get("timestamp")]
    hist.oldest_ts = min(stamps) if stamps else None
    return rows, hist


def _token_row(tx: dict, chain: str, want: str = "") -> Optional[Dict]:
    """One normalised ERC-20 row, or None for another token than `want` (a fetcher
    that ignores contractaddress) or an amount that cannot be read."""
    c = (tx.get("contractAddress") or "").lower()
    if want and c != want:
        return None
    try:
        dec = int(tx.get("tokenDecimal") or 18)
        val = int(tx.get("value", 0)) / (10 ** dec)
    except (TypeError, ValueError):
        return None
    return {"from": (tx.get("from") or "").lower(), "to": (tx.get("to") or "").lower(),
            "value": val, "timestamp": int(tx.get("timeStamp", "0") or 0),
            "hash": tx.get("hash", ""), "symbol": tx.get("tokenSymbol", "?"),
            "name": tx.get("tokenName", ""), "contract": c}


def _token_key(tx: dict):
    """tokentx rows carry no log index: one transaction moving the same amount of the
    same token between the same addresses twice is one row (as in the store)."""
    return (tx.get("hash", ""), (tx.get("contractAddress") or "").lower(),
            (tx.get("from") or "").lower(), (tx.get("to") or "").lower(), str(tx.get("value", "")))


def _token_counter(address: str, chain: str):
    """`counts(row)` for token rows (design decision 3): only a positive amount of a token
    `spam.verdict` does not mark as junk; then the address's own sends at any amount,
    anything else at or above that token's dust threshold (1 unit for a known stablecoin,
    0 for an unknown token). Zero-value transfers and fake tokens never count, not even
    "from" the address — poisoning `transferFrom(victim, lookalike, 0)` calls and
    fake-token events name the victim as sender. Verdicts are kept per token."""
    me = norm_addr(address, chain)       # Tron rows keep their base58 case
    known = {t["contract"].lower(): t for t in assets.tokens_for(chain).values()}
    junk: Dict[Tuple[str, str, str], bool] = {}

    def counts(row: Dict) -> bool:
        if not row["value"] > 0:
            return False
        c = row.get("contract") or ""
        k = (c, row.get("symbol") or "", row.get("name") or "")
        if k not in junk:
            junk[k] = _spam.verdict(chain, c, k[1], k[2]) is not None
        if junk[k]:
            return False
        if row["from"] == me:
            return True
        a = known.get(c)
        return row["value"] >= (_spam.dust_threshold(chain, a) if a else 0.0)
    return counts


def _evm_token(address: str, chain: str, contract: Optional[str], limit: int,
               since: Optional[int] = None) -> Tuple[List[Dict], History]:
    """ERC-20 transfers, newest first: of one token (`contract`, filtered by Etherscan
    and checked again here) or of every token (None). Pages back past zero-value and
    fake-token rows like the native lists (see `_evm_list`), up to HISTORY_PAGES;
    every row is returned, the History says how far the read got."""
    want = (contract or "").lower()
    native = "" if want else COIN_CONTRACT.get(chain, "")   # the coin itself, not a token

    def build(tx):
        row = _token_row(tx, chain, want)
        return None if row is None or (native and row["contract"] == native) else row
    rows, info = _evm_list(etherscan.get_token_txs, address, chain, limit, history_pages(), since,
                           build=build, key=_token_key,
                           counts=_token_counter(address, chain), contract=want or None)
    if not want and _ibc.has_cosmos_side(chain):
        rows = rows + _ibc.history_rows(address, chain, tokens=True)     # IBC denoms (unpriced)
    stamps = [r["timestamp"] for r in rows if r.get("timestamp")]
    hist = History(pages=info["pages"], rows=len(rows), dust=info["dust"],
                   oldest_ts=min(stamps) if stamps else None,
                   oldest_block=info["oldest_block"], newest_block=info["newest_block"],
                   cut=info["cut"], complete=info["complete"], indexing=info["indexing"])
    return rows, hist


def _tron_key(t: dict):
    """TRC-20 items carry no log index: like ERC-20 rows, one transaction moving the
    same amount of the same token between the same addresses twice is one row."""
    info = t.get("token_info") or {}
    return (t.get("transaction_id", ""), (info.get("address") or "").lower(),
            t.get("from", ""), t.get("to", ""), str(t.get("value", "")))


def _tron_read(fetch, limit: int, *, key, build, counts,
               since: Optional[int] = None) -> Tuple[List[Dict], Dict]:
    """One TronGrid list, newest first, request by request (TRC-20 and native).

    `fetch(cursor)` makes one request and returns (items, next cursor); `key(item)`
    says when two items are the same item; `build(item)` makes the row (None: no row
    — an Approval, another token, a transaction that moved no TRX); `counts(row)`
    whether a row counts toward `limit`. TronGrid gives at most 200 items a request,
    so one history page is ceil(limit / 200) requests. Requests follow the cursor
    while the last one was full and fewer than `limit` rows count, up to
    history_pages() pages; stopping there with a full last request — or on a full
    request with nothing new (a cursor that does not move) — cuts the history.
    `since` (seconds) marks an increment of a stale stored record — `fetch` then asks
    only for items after it: the read goes on until a request is short (the stored
    part is reached), whatever counts, and is cut only at the cap or a stuck cursor.
    Returns every row and what the read covered: requests, per, items, none (items
    without a row), dust (rows that do not count), cut, complete, oldest_item_ts,
    newest_item_ts (seconds)."""
    per = max(1, -(-int(limit) // tron.PAGE))
    budget = history_pages() * per
    seen = set()
    rows: List[Dict] = []
    counting = dust = none = requests = 0
    oldest_item = None       # block_timestamp (ms) of the oldest item read, row or not
    newest_item = None       # ... and of the newest: where the next increment starts
    cursor = None
    cut = complete = False
    while True:
        items, nxt = fetch(cursor)
        requests += 1
        new = 0
        for t in items:
            k = key(t)
            if k in seen:
                continue
            seen.add(k)
            new += 1
            ts = t.get("block_timestamp") if isinstance(t, dict) else None
            if isinstance(ts, (int, float)) and ts > 0:
                if oldest_item is None or ts < oldest_item:
                    oldest_item = ts
                if newest_item is None or ts > newest_item:
                    newest_item = ts
            row = build(t)
            if row is None:
                none += 1
                continue
            rows.append(row)
            if counts(row):
                counting += 1
            else:
                dust += 1
        full = len(items) >= tron.PAGE
        if not full or not nxt:
            complete = not full          # a full request without a cursor cannot go on
            cut = full
            break
        if new == 0:
            cut = True
            break
        if counting >= limit and since is None:
            break                        # enough that matters: not cut, just not all of it
        if requests >= budget:
            cut = True
            break
        cursor = nxt
    return rows, {"requests": requests, "per": per, "items": len(seen), "none": none,
                  "dust": dust, "cut": cut, "complete": complete,
                  "oldest_item_ts": int(oldest_item / 1000) if oldest_item else None,
                  "newest_item_ts": int(newest_item / 1000) if newest_item else None}


def _min_ms(since: Optional[int]) -> Optional[int]:
    """TronGrid's min_timestamp for an increment after `since` (seconds): the next
    second on. Every item of the newest stored block is in that second and the next
    block is 3 s later, so nothing is read twice and nothing is skipped."""
    return None if since is None else (int(since) + 1) * 1000


def _since_kw(since: Optional[int]) -> Dict:
    """The fetcher keyword of an increment; none for a plain read (its requests unchanged)."""
    return {} if since is None else {"min_timestamp": _min_ms(since)}


def _oldest_ts(rows: List[Dict]) -> Optional[int]:
    stamps = [r["timestamp"] for r in rows if r.get("timestamp")]
    return min(stamps) if stamps else None


def _tron_token(address: str, contract: Optional[str], limit: int,
                since: Optional[int] = None) -> Tuple[List[Dict], History]:
    """TRC-20 transfers, newest first: of one token (`contract`, filtered by TronGrid
    and checked again here) or of every token (None), paged by `_tron_read` with the
    token counting rule (`_token_counter`). Every row is returned, the History says
    how far the read got (no blocks: TRC-20 items carry none). `since` reads only
    items after that time (see `_tron_read`)."""
    want = (contract or "").lower()

    def build(t):
        row = tron.trc20_row(t)
        return None if row is None or (want and row["contract"] != want) else row

    rows, info = _tron_read(
        lambda cur: tron.token_page(address, contract=contract or None, fingerprint=cur,
                                    **_since_kw(since)),
        limit, key=_tron_key, build=build, counts=_token_counter(address, "tron"), since=since)
    hist = History(pages=-(-info["requests"] // info["per"]), rows=len(rows), dust=info["dust"],
                   oldest_ts=_oldest_ts(rows), cut=info["cut"], complete=info["complete"],
                   newest_ts=info["newest_item_ts"])
    return rows, hist


def _trx_key(tx: dict):
    """A native item is one transaction; without a txID, what it moved and when."""
    if tx.get("txID"):
        return tx["txID"]
    try:
        v = tx["raw_data"]["contract"][0]["parameter"]["value"]
    except (KeyError, IndexError, TypeError):
        v = {}
    return (str(tx.get("block_timestamp", "")), str(v.get("owner_address", "")),
            str(v.get("to_address", "")), str(v.get("amount", "")))


def _tron_native(address: str, limit: int, since: Optional[int] = None) -> Tuple[List[Dict], History]:
    """Native TRX transfers, newest first, paged by `_tron_read` past dust and
    transactions that moved no TRX (TronGrid's /transactions lists every type).

    A TRX row counts when the address sent it or it moves at least the Tron dust
    threshold (`_counts`). The History counts TronGrid transactions: `rows` every
    transaction read, `dust` those that did not count (small TRX rows and
    transactions without a TRX transfer), `calls` the latter, `oldest_ts` the date
    of the oldest transaction read — how far back the read got, `newest_ts` of the
    newest. `since` reads only transactions after that time (see `_tron_read`)."""
    threshold = _spam.dust_threshold("tron")

    def build(tx):
        row = tron.trx_row(tx)
        if row is None:
            # a THORChain memo on a USDT call: the TRC-20 row of that hash is a deposit
            # or payout (add-thorchain-tron-solana decision 2)
            mark = tron.item_mark(tx)
            if mark:
                from chainrecon import thorchain
                thorchain.note_mark("tron", *mark)
        return row

    rows, info = _tron_read(
        lambda cur: tron.native_page(address, fingerprint=cur, **_since_kw(since)), limit,
        key=_trx_key, build=build, counts=lambda r: _counts(r, address, threshold),
        since=since)
    hist = History(pages=-(-info["requests"] // info["per"]), rows=info["items"],
                   dust=info["dust"] + info["none"], calls=info["none"],
                   oldest_ts=info["oldest_item_ts"], cut=info["cut"], complete=info["complete"],
                   newest_ts=info["newest_item_ts"])
    return rows, hist


def _xrp_filter(rows: List[Dict], asset_key: str) -> List[Dict]:
    """XRP rows of one asset key: "" XRP, "*" every issued token, else one token."""
    if not asset_key:
        return [r for r in rows if not r.get("contract")]
    if asset_key == "*":
        return [r for r in rows if r.get("contract")]
    return [r for r in rows if (r.get("contract") or "").lower() == asset_key]


def _xrp_rows(address: str, asset_key: str, since: Optional[int] = None) -> Tuple[List[Dict], History]:
    """XRP Ledger rows of one asset key, newest first, up to `history_pages()` pages of
    1,000 transactions (add-xrp-chain decision 7). `since`: the first ledger to read
    (the stored newest + 1). The History counts transactions: `rows` read, `dust` those
    that gave no row of this asset or a row under the dust threshold; `newest_block`
    and `oldest_block` are ledger indexes."""
    txs, more = xrpl.account_tx(address, pages=history_pages(), ledger_min=since)
    ledgers = [t.get("ledger_index") for t in txs if isinstance(t.get("ledger_index"), int)]
    rows = _xrp_filter(xrpl.transfers(address, txs), asset_key)
    counts = _token_counter(address, "xrp") if asset_key else (
        lambda r, t=_spam.dust_threshold("xrp"): _counts(r, address, t))
    counted = {r["hash"] for r in rows if not r.get("kind") and counts(r)}
    stamps = [r["timestamp"] for r in rows if r.get("timestamp")]
    pages = xrpl.LAST_PAGES or 1
    hist = History(pages=pages, rows=len(txs), dust=len(txs) - len(counted),
                   oldest_ts=min(stamps) if stamps else None,
                   oldest_block=min(ledgers) if ledgers else None,
                   newest_block=max(ledgers) if ledgers else None,
                   cut=more, complete=not more)
    return rows, hist


def _sol_rows(address: str, limit: int, token: bool, contract: Optional[str]) -> List[Dict]:
    rows = solana.transfers(address, limit)
    if token:
        rows = [r for r in rows if r.get("symbol") != "SOL"]
        if contract:                      # SPL rows carry their mint as the contract
            rows = [r for r in rows if (r.get("contract") or "") == contract]
    else:
        rows = [r for r in rows if r.get("symbol") == "SOL"]
    return rows


def _extend(address: str, chain: str, new: List[Dict], inc: History,
            prior: Dict, asset_key: str = "") -> Tuple[List[Dict], History]:
    """Join an incremental read (EVM: blocks from the stored newest block on; Tron:
    items after the stored newest time) with the stored rows of the same asset key
    ("" native, a contract, "*" every token). Stored rows are kept — confirmed
    transfers are final. When the increment reached the stored part, the stored
    record's start (oldest block, pages, cut, complete) still holds and only the
    newest block or time moves up. Native Tron counts transactions, not rows
    (contract calls give none), so its transactions, dust and calls add up. When the
    increment was itself cut there is a gap below it: the record then describes the
    increment (its pages, rows, dust, oldest block and date) and is cut there."""
    from chainrecon import store
    stored = store.load(chain=chain, address=address, contract=asset_key,
                        native_symbol=symbol(chain))
    seen = {store._row_id(chain, r) for r in new}
    rows = list(new) + [r for r in stored if store._row_id(chain, r) not in seen]
    newest = [b for b in (inc.newest_block, prior.get("newest_block")) if b is not None]
    if inc.cut:
        hist = History(**inc.as_dict())
        hist.complete = False
    elif chain == "tron" and not asset_key:
        hist = History(pages=prior.get("pages") or inc.pages,
                       rows=int(prior.get("rows") or 0) + inc.rows,
                       dust=int(prior.get("dust") or 0) + inc.dust,
                       calls=int(prior.get("calls") or 0) + inc.calls,
                       oldest_ts=prior.get("oldest_ts") or inc.oldest_ts,
                       cut=bool(prior.get("cut")), complete=bool(prior.get("complete")))
    else:
        if asset_key:
            counts = _token_counter(address, chain)
        else:
            me, threshold = norm_addr(address, chain), _spam.dust_threshold(chain)

            def counts(r):
                return _counts(r, me, threshold)
        stamps = [r["timestamp"] for r in rows if r.get("timestamp")]
        hist = History(pages=prior.get("pages") or inc.pages, rows=len(rows),
                       dust=sum(1 for r in rows if not counts(r)),
                       oldest_ts=min(stamps) if stamps else None,
                       oldest_block=prior.get("oldest_block"),
                       cut=bool(prior.get("cut")), complete=bool(prior.get("complete")))
    hist.newest_block = max(newest) if newest else None
    newest_ts = [t for t in (inc.newest_ts, prior.get("newest_ts")) if t is not None]
    hist.newest_ts = max(newest_ts) if newest_ts else None
    return rows, hist


# What this process's own EVM, Tron and XRP reads covered, by (chain, address, asset key — ""
# native, a contract, "*" every token): the record of every read, cut or not. Asked before
# the store, so a run without the store (USE_STORE off) still reports its cuts and limit
# stops and never reads someone else's record.
_READS: Dict[Tuple[str, str, str], Optional[Dict]] = {}


def _remember_read(chain: str, address: str, hist: "History", asset_key: str = "") -> None:
    _READS[(chain, address.lower(), asset_key)] = hist.as_dict()


def history_record(address: str, chain: str = "eth", asset_key: str = "") -> Optional[Dict]:
    """The record of the last read of a history, cut or not (pages, rows, dust, oldest
    block and date, cut, complete), or None — never read, or a chain without records.
    A read made by this process answers first; otherwise the store, so it works offline."""
    if not (is_evm(chain) or chain in ("tron", "xrp")):
        return None        # EVM histories, native and TRC-20 ones on Tron, XRP Ledger histories
    asset_key = (asset_key or "").lower()
    key = (chain, address.lower(), asset_key)
    if key in _READS:
        return _READS[key]
    if not USE_STORE:
        return None
    from chainrecon import store
    try:
        # EVM addresses are filed lower case (as transfers() files them), others as given
        return store.history(chain, address.lower() if is_evm(chain) else address, asset_key)
    except Exception:
        return None


def history_cut(address: str, chain: str = "eth", asset_key: str = "") -> Optional[Dict]:
    """The record of a history that was cut (pages, rows, dust, oldest block and
    date), or None — not cut, never read, or read before records said so."""
    rec = history_record(address, chain, asset_key)
    return rec if rec and rec.get("cut") else None


def history_stopped(address: str, chain: str = "eth", asset_key: str = "") -> Optional[Dict]:
    """The record of a read that stopped at its limit — neither cut nor at the history's
    end, so older transfers were not read — or None."""
    rec = history_record(address, chain, asset_key)
    return rec if rec and not rec.get("cut") and not rec.get("complete") else None


def asset_key(asset: Optional[dict]) -> str:
    """What a history is filed under: "" native, a contract (lower case), "*" every token."""
    if not asset:
        return ""
    return (asset.get("contract") or "*").lower()


def cut_summary(rec: Dict, token: bool = False) -> Dict:
    """The numbers of a cut, for a graph node, an export or a case file: pages, rows,
    dust, oldest block and date (UTC), whether it is a token history, and the note.
    Formatted by ChainRecon only — no token name or symbol from the chain."""
    ts = rec.get("oldest_ts")
    date = datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d") if ts else None
    out = {"pages": int(rec.get("pages") or 0), "rows": int(rec.get("rows") or 0),
           "dust": int(rec.get("dust") or 0), "oldest_block": rec.get("oldest_block"),
           "oldest_date": date, "token": bool(token), "calls": int(rec.get("calls") or 0),
           "indexing": bool(rec.get("indexing"))}
    out["note"] = cut_note(out)
    return out


def cut_words(c: Dict) -> Tuple[str, str]:
    """What the rows and the dust of a cut are called: native or token history."""
    if c.get("token"):
        return "token transfers", "dust or fake tokens"
    if c.get("calls"):      # native Tron: transactions that moved no TRX
        return "transactions", "dust or contract calls"
    return "transactions", "dust"


def cut_note(c: Dict) -> str:
    """'history cut: read 5 pages (5000 transactions, 4982 of them dust) back to
    2025-02-22 — older transfers not read; raise --history-pages'; for a token
    history '(5000 token transfers, 4990 of them dust or fake tokens)'."""
    if c.get("indexing"):
        return ("history incomplete: the explorer has not finished indexing internal "
                "transactions for recent blocks — recent transfers may be missing; read again later")
    back = f" back to {c['oldest_date']}" if c.get("oldest_date") else ""
    rows, dust = cut_words(c)
    return (f"history cut: read {c['pages']} pages ({c['rows']} {rows}, "
            f"{c['dust']} of them {dust}){back} — older transfers not read; raise --history-pages")



def limit_note(rec: Dict, token: bool = True) -> str:
    """'read the latest 1,000 token transfers, back to 2025-10-02 — older ones not read
    (the read stops at --limit)' for a read that stopped at its limit (`history_stopped`).
    Formatted by ChainRecon only — no token name or symbol from the chain."""
    ts = rec.get("oldest_ts")
    back = (", back to " + datetime.fromtimestamp(int(ts), tz=timezone.utc).strftime("%Y-%m-%d")) if ts else ""
    rows = int(rec.get("rows") or 0)
    what = "token transfer" if token else "transaction"
    return (f"read the latest {rows:,} {what}{'s' if rows != 1 else ''}{back} — older ones not read "
            "(the read stops at --limit)")

_ALL_TOKENS = {"contract": None, "symbol": "*"}   # every token: rows filed under "*"


def _without_coin(rows: List[Dict], chain: str, asset_key: str) -> List[Dict]:
    """The all-token history ("*") without the chain's coin contract: rows stored before
    fix-native-token-double-row may still hold it (decision 4)."""
    con = COIN_CONTRACT.get(chain) if asset_key == "*" else None
    return [r for r in rows if (r.get("contract") or "").lower() != con] if con else rows

USE_STORE = True      # keep a local copy of what we fetch
FORCE_FRESH = False   # ignore what's stored, but still store the new pull
OFFLINE = False       # answer only from what is already stored


def transfers(address: str, chain: str = "eth", limit: int = 1000,
              oldest_first: bool = False, asset: Optional[dict] = None,
              fresh: bool = False) -> List[Dict]:
    """Normalized transfers for one asset (native by default), newest first.

    Served from the local store when it holds recent data for this address, so
    repeat analysis costs nothing and works offline.

    `oldest_first` returns the *first* `limit` transfers of the address, oldest
    first — what "who funded this wallet" needs. On EVM chains, Tron and TON the
    explorers can list a history from its start, so a busy wallet's first
    funding is found however long ago it was; on Bitcoin and Solana (newest
    first only) it is the oldest of the latest `limit`.
    """
    check(chain)
    if chain in ("ton", "xrp", "bch") or is_evm(chain):
        # one spelling for store keys and matching: stored EVM rows are lowercase, so a
        # checksummed address would find none of them (widen-bybit-case-window)
        address = norm_addr(address, chain)
    contract = asset.get("contract") if asset else None

    from chainrecon import store
    # What the stored rows are filed under: "" native, a contract, "*" every
    # token (Solana token rows carry their mint as the contract).
    asset_key = (contract or "*").lower() if asset else ""      # as asset_key(asset)
    skip_read = fresh or FORCE_FRESH
    if oldest_first and not asset and not OFFLINE and (is_evm(chain) or chain in ("tron", "ton", "xrp")):
        # the store keeps the latest part of a history; only a complete one holds its start
        if not (USE_STORE and not skip_read and store.is_fresh(chain, address, asset_key)
                and store.is_complete(chain, address, asset_key)):
            return _oldest(address, chain, limit, fresh or FORCE_FRESH)
    if USE_STORE and not skip_read:
        if OFFLINE or store.is_fresh(chain, address, asset_key):
            rows = store.load(address=address, chain=chain, contract=asset_key,
                              native_symbol=symbol(chain))
            if rows or OFFLINE:
                rows = _without_coin(rows, chain, asset_key)
                rows.sort(key=lambda r: r.get("timestamp", 0), reverse=not oldest_first)
                return rows

    if OFFLINE:
        # nothing stored for this address and we're not allowed to fetch
        return []

    # asked for fresh data: skip the HTTP-level caches too, not just the store
    was_fresh = _http.FRESH
    _http.FRESH = was_fresh or fresh or FORCE_FRESH
    hist = None          # what a paged EVM or Tron read covered (blocks, pages, cut)
    prior = None         # a stale stored record with its newest block (EVM) or time (Tron)
    if USE_STORE and not skip_read and (is_evm(chain) or chain in ("tron", "xrp")):
        try:
            prior = store.history(chain, address, asset_key)
        except Exception:
            prior = None
        if not prior or prior.get("newest_ts" if chain == "tron" else "newest_block") is None:
            prior = None        # older records, or never read: from the top
    try:
        if is_evm(chain):
            if asset and prior:
                rows, hist = _evm_token(address, chain, contract, limit,
                                        since=prior["newest_block"])
                rows, hist = _extend(address, chain, rows, hist, prior, asset_key)
            elif asset:
                rows, hist = _evm_token(address, chain, contract, limit)
            elif prior:
                rows, hist = _evm_native(address, chain, limit, since=prior["newest_block"])
                rows, hist = _extend(address, chain, rows, hist, prior)
            else:
                rows, hist = _evm_native(address, chain, limit)
        elif is_utxo(chain):
            if asset:
                raise ChainError(f"{bitcoin.NETWORKS[chain]['name']} tokens are not read."
                                 if chain == "bch" else f"{bitcoin.NETWORKS[chain]['name']} has no tokens.")
            rows = bitcoin.transfers(address, limit, chain=chain)
        elif chain == "tron":
            # keep TRX and TRC20 strictly separate
            # a stale record with its newest time: read only what is newer (add-tron-incremental-reads)
            since = prior["newest_ts"] if prior else None
            if asset:      # TRC-20: paged past spam, its History kept (add-trc20-history-paging)
                rows, hist = _tron_token(address, contract, limit, since=since)
            else:          # TRX: paged past dust and contract calls (add-trx-history-paging)
                rows, hist = _tron_native(address, limit, since=since)
            if prior:
                rows, hist = _extend(address, chain, rows, hist, prior, asset_key)
        elif chain == "sol":
            rows = _sol_rows(address, limit, bool(asset), contract)
        elif chain == "xrp":
            # one account_tx read holds every asset; the rows are filed per asset key
            # newer ledgers only when a stored record says where the last read stopped
            rows, hist = _xrp_rows(address, asset_key,
                                   since=prior["newest_block"] + 1 if prior else None)
            if prior:
                rows, hist = _extend(address, chain, rows, hist, prior, asset_key)
        elif chain == "ton":
            rows = ton.transfers(address, limit) if not asset else [
                r for r in ton.jetton_transfers(address, limit)
                if not contract or r["contract"] == contract.lower()]
        else:
            rows = []
    except _UPSTREAM_ERRORS as e:
        raise ChainError(str(e))
    finally:
        _http.FRESH = was_fresh

    rows = _without_coin(rows, chain, asset_key)      # stored rows joined by _extend
    if hist is not None:
        _remember_read(chain, address, hist, asset_key)
    if USE_STORE and not (hist is not None and hist.indexing):
        # a list the explorer had not finished indexing is not stored: the next read asks again
        try:
            store.save(chain, address, rows, asset_key, complete=len(rows) < limit, history=hist)
        except Exception:
            pass          # a store problem must never break an investigation

    rows.sort(key=lambda r: r.get("timestamp", 0), reverse=not oldest_first)
    return rows


def _oldest(address: str, chain: str, limit: int, fresh: bool) -> List[Dict]:
    """The first `limit` native transfers of an address, oldest first.

    Not written to the store: it keeps the latest part of each history, and a
    start-of-history slice filed there would pass for it."""
    was_fresh = _http.FRESH
    _http.FRESH = was_fresh or fresh
    try:
        if is_evm(chain):
            rows, _ = _evm_native(address, chain, limit, oldest=True)
        elif chain == "tron":
            rows = tron.transfers(address, limit, oldest=True)
        elif chain == "xrp":
            txs, _ = xrpl.account_tx(address, pages=1, forward=True, limit=max(1, min(limit, xrpl.TX_PAGE)))
            rows = [r for r in xrpl.transfers(address, txs) if not r.get("contract")]
        else:
            rows = ton.transfers(address, limit, oldest=True)
    except _UPSTREAM_ERRORS as e:
        raise ChainError(str(e))
    finally:
        _http.FRESH = was_fresh
    rows.sort(key=lambda r: r.get("timestamp", 0))
    return rows


_FLOW_ROWS: "contextvars.ContextVar[Optional[Dict]]" = contextvars.ContextVar("flow_rows", default=None)


@contextlib.contextmanager
def recording():
    """While open, `flows` keeps the rows it read per address ({norm address: (address,
    rows)}), so a trace can look for flow patterns without reading again (add-flow-patterns)."""
    rec: Dict = {}
    token = _FLOW_ROWS.set(rec)
    try:
        yield rec
    finally:
        _FLOW_ROWS.reset(token)


def flows(address: str, chain: str, top: int, direction: str = "out",
          limit: int = 1000, asset: Optional[dict] = None, rest: bool = False,
          rows: Optional[List[Dict]] = None):
    """Aggregated value per counterparty: [(other, total, tx_count)].

    direction='out' — where this address SENT funds (follow the money forward).
    direction='in'  — where its funds CAME FROM (trace the source backward).
    rest=True returns (top list, others): others = {count, value, tx} over the ranked
    counterparties after the first `top` — what --branching leaves out (spec step-trace).
    `rows` are the address's transfers when the caller has read them already.
    """
    me = norm_addr(address, chain)
    near, far = ("from", "to") if direction == "out" else ("to", "from")
    agg: Dict[str, list] = {}
    if rows is None:
        rows = transfers(address, chain, limit, asset=asset)
    rec = _FLOW_ROWS.get()
    if rec is not None:
        rec.setdefault(me, (address, rows))
    for r in rows:
        if r.get(near) != me:
            continue
        other = r.get(far)
        if not other or r.get("value", 0) <= 0 or r.get("kind"):
            continue
        rec = agg.setdefault(other, [0.0, 0])
        rec[0] += r["value"]
        rec[1] += 1
    # equal totals are ordered by address: the order rows were read in differs between a
    # live read and the store, and --branching must pick the same ones (spec reference-cases)
    ranked = sorted(agg.items(), key=lambda kv: (-kv[1][0], kv[0]))
    head = [(a, v, c) for a, (v, c) in ranked][:top]
    if not rest:
        return head
    tail = ranked[len(head):]
    others = {"count": len(tail), "value": sum(v for _, (v, _) in tail), "tx": sum(c for _, (_, c) in tail)}
    return head, others


def shared_deposit(address: str, chain: str) -> Optional[bool]:
    """Is this a shared deposit account of a service? On the XRP Ledger an account
    that requires destination tags takes many customers' deposits and tells them
    apart by the tag (add-xrp-chain decision 5). None when unknown: another chain,
    --offline with nothing cached, the account does not exist, or the server failed."""
    if chain != "xrp" or not address:
        return None
    a = norm_addr(address, chain)
    if not _addresses.check_xrp_classic(a)[0]:
        return None
    if OFFLINE:
        hit = _http.cache_get(xrpl.info_cache_key(a), 10 ** 9)
        return bool(((hit or {}).get("account_flags") or {}).get("requireDestinationTag")) if hit else None
    try:
        return xrpl.requires_tag(a)
    except xrpl.XrplError:
        return None


def heuristics_ok(r: Dict) -> bool:
    """A payment row (not a CoinJoin round, block reward, DEX trade or script output)."""
    from chainrecon import heuristics
    return heuristics.is_payment(r)


def tag_text(tag) -> str:
    return f"tag {int(tag)}"


def exchange_deposits(address: str, chain: str, limit: int = 1000,
                      asset: Optional[dict] = None, only_to: Optional[str] = None) -> List[Dict]:
    """Deposits this address made to exchanges with a memo, per (exchange wallet, memo).

    On TON an exchange's hot wallet takes every customer's deposits and tells
    them apart by the memo (the transfer comment). The memo is therefore the
    lead: it names one account at the exchange, which holds that customer's KYC.
    Returns [{exchange_address, exchange, memo, value, txs, symbol, last_ts, hash}].
    """
    me = norm_addr(address, chain)
    xrp = chain == "xrp"       # the destination tag names the customer there, not a memo
    rows = [r for r in transfers(address, chain, limit, asset=asset)
            if r.get("from") == me and heuristics_ok(r)
            and (r.get("dest_tag") is not None if xrp else (r.get("memo") or "").strip())
            and (not only_to or r.get("to") == only_to)]
    _labels.enrich({r.get("to") for r in rows}, chain)
    agg: Dict[tuple, dict] = {}
    shared: Dict[str, Optional[bool]] = {}
    for r in rows:
        to = r.get("to") or ""
        memo = tag_text(r["dest_tag"]) if xrp else r["memo"].strip()
        if _labels.type_of(to) != "exchange":
            if not xrp:
                continue
            if to not in shared:
                shared[to] = shared_deposit(to, chain)
            if not shared[to]:
                continue
        rec = agg.setdefault((to, memo), {"exchange_address": to, "exchange": _labels.label_of(to),
                                          "memo": memo, "value": 0.0, "txs": 0,
                                          "symbol": r.get("symbol", ""), "last_ts": 0, "hash": ""})
        if xrp:
            rec["dest_tag"] = int(r["dest_tag"])
        rec["value"] += r.get("value", 0) or 0
        rec["txs"] += 1
        if (r.get("timestamp") or 0) >= rec["last_ts"]:
            rec["last_ts"], rec["hash"] = r.get("timestamp") or 0, r.get("hash", "")
    return sorted(agg.values(), key=lambda d: -d["value"])


def outflows(address: str, chain: str, top: int, limit: int = 1000, asset=None):
    return flows(address, chain, top, "out", limit, asset)


def inflows(address: str, chain: str, top: int, limit: int = 1000, asset=None):
    return flows(address, chain, top, "in", limit, asset)


def token_holdings(address: str, chain: str = "eth", limit: int = 1000) -> List[Dict]:
    """Approximate token holdings from transfer history (net in − out per token).

    Read like every other all-token history (`transfers(asset=*)`): served from the
    store when fresh, paged on EVM chains; `history_cut(address, chain, "*")` then
    says whether that history was cut."""
    return token_summary(address, chain, limit)["holdings"]


def token_summary(address: str, chain: str = "eth", limit: int = 1000) -> Dict:
    """Token holdings plus what they were computed from, in one read.

    `holdings` as `token_holdings`; `transfers` = token transfers read, `tokens` =
    distinct tokens they touched (spam included: it was read). Lets `tokens` tell
    "nothing read" from "read, but nothing left in the part read"."""
    check(chain)
    if is_utxo(chain):
        return {"holdings": [], "transfers": 0, "tokens": 0}
    me = norm_addr(address, chain)
    rows = transfers(address, chain, limit, asset=_ALL_TOKENS)

    agg: Dict[str, dict] = {}
    for r in rows:
        key = r.get("contract") or r.get("symbol", "?")
        rec = agg.setdefault(key, {"symbol": r.get("symbol", "?"), "name": r.get("name", ""),
                                   "contract": key, "net": 0.0, "txs": 0,
                                   "spam": _spam.verdict(chain, r.get("contract") or "",
                                                         r.get("symbol", ""), r.get("name", ""),
                                                         bool(r.get("flagged")))})
        if r.get("to") == me:
            rec["net"] += r.get("value", 0.0)
        if r.get("from") == me:
            rec["net"] -= r.get("value", 0.0)
        rec["txs"] += 1
    held = sorted([h for h in agg.values() if h["net"] > 1e-9],
                  key=lambda h: h["net"], reverse=True)
    return {"holdings": held, "transfers": len(rows), "tokens": len(agg)}
