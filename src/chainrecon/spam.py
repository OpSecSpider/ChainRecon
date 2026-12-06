"""Spam and counterfeit tokens — what `tokens` hides by default.

Anyone can mint a token and send it to any address, so a wallet's token list
fills up with two kinds of junk:

- counterfeits: a token called "USDT" or "TON" that is not the real contract,
  sent so the balance looks bigger or to bait a victim into a fake swap;
- link bait: the name *is* the advert — "GRAM AT GRAMEVENT.ORG",
  "USDT - usdtunlock.com" — pointing at a phishing site.

Neither is worth money, and pricing them as the real thing would put a fake
million dollars into a case file. A token is judged by its contract against the
registry in assets.py, and by its name after undoing look-alike letters
(Cyrillic "с" for Latin "c" is how "usdtunloсk.соm" dodges a naive filter).
"""
import re
from typing import Optional

from chainrecon import assets

# Amounts below these are treated as dust: spam sent to well-known addresses to
# pollute their history (and sometimes to deanonymise the owner). Left in, dust
# drowns out the transfers an investigation is actually about.
DUST = {"btc": 0.0005, "ltc": 0.001, "doge": 5.0, "bch": 0.01, "eth": 0.002, "bsc": 0.005, "polygon": 5.0,
        "arbitrum": 0.002, "optimism": 0.002, "base": 0.002,
        # about USD 3 at 2026-11-29 prices (add-free-evm-chains decision 4)
        "linea": 0.002, "unichain": 0.002, "mantle": 10.0, "sonic": 100.0, "celo": 50.0,
        # about USD 3 at 2026-11-30 prices (add-more-free-evm-chains decision 3)
        "abstract": 0.002, "worldchain": 0.002, "berachain": 40.0, "sei": 80.0, "hyperevm": 0.05,
        "monad": 300.0, "plasma": 70.0, "stable": 1.0,
        # about USD 3.3 at 6.56 USD on 2026-12-01 (add-avalanche-chain decision 5)
        "avalanche": 0.5,
        # about USD 2.8 at 0.93 USD on 2026-12-02 (add-xrpl-evm-axelar decision 5)
        "xrplevm": 3.0,
        # xDAI is a dollar stablecoin as gas (add-blockscout-fallback decision 11)
        "gnosis": 3.0,
        "tron": 5.0, "sol": 0.01, "ton": 0.01, "xrp": 1.0}


def dust_threshold(chain: str, asset: Optional[dict] = None) -> float:
    if asset:                      # stablecoins: anything under a dollar is noise
        return 1.0 if asset.get("stable") else 0.0
    return DUST.get(chain, 0.0)


# Cyrillic and Greek letters that look like Latin ones, and ₮ for T
_LOOKALIKE = str.maketrans({
    "а": "a", "в": "b", "е": "e", "к": "k", "м": "m", "н": "h", "о": "o", "р": "p",
    "с": "c", "т": "t", "у": "y", "х": "x", "і": "i", "ј": "j", "ѕ": "s",
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H", "О": "O", "Р": "P",
    "С": "C", "Т": "T", "У": "Y", "Х": "X", "І": "I", "Ј": "J", "Ѕ": "S",
    "ο": "o", "Ο": "O", "α": "a", "Α": "A", "ε": "e", "Ε": "E", "ν": "v", "Τ": "T",
    "₮": "T",
})

_URL = re.compile(
    r"(https?://|www\.|t\.me/|\b[a-z0-9-]{2,}\.(com|org|net|io|xyz|click|app|site|top|info|"
    r"cc|me|gg|pro|live|vip|fun|online|link|claim|finance|exchange|network|tech|store|"
    r"shop|club|world|space|website|biz|us|co)\b)", re.I)
_HANDLE = re.compile(r"(^|\s)@[a-z0-9_]{4,}", re.I)
_BAIT = re.compile(r"\b(claim|unlock|airdrop|reward|voucher|visit|bonus|giveaway)\b", re.I)

# a token named after the chain's own coin is never that coin
# The chain's own coin, by ticker: a token with this symbol is a counterfeit of the coin
# (fix-okx-linea-native-spam decision 3; tickers checked 2026-12-01, HANDOFF 2.1). Every
# chain in config.CHAINS has an entry (the selftest fails otherwise). Polygon's coin was
# renamed MATIC -> POL; both count. AVAX: seen live 2026-12-01, "AṾAX" with symbol AVAX
# airdropped to a Binance reserve wallet (add-avalanche-chain 3.1). Solana is left out:
# Wrapped SOL's mint is itself named SOL.
_NATIVE = {"eth": ("ETH",), "arbitrum": ("ETH",), "optimism": ("ETH",), "base": ("ETH",),
           "linea": ("ETH",), "unichain": ("ETH",), "abstract": ("ETH",), "worldchain": ("ETH",),
           "bsc": ("BNB",), "polygon": ("POL", "MATIC"), "mantle": ("MNT",), "sonic": ("S",),
           "celo": ("CELO",), "berachain": ("BERA",), "sei": ("SEI",), "hyperevm": ("HYPE",),
           "monad": ("MON",), "plasma": ("XPL",), "stable": ("USDT0",), "avalanche": ("AVAX",), "xrplevm": ("XRP",),
           "gnosis": ("XDAI", "xDAI"),
           "tron": ("TRX",), "ton": ("TON",), "xrp": ("XRP",)}

# Contracts that are the coin itself on their own chain, so they carry its ticker by
# right (decision 4, checked on chain 2026-12-01). Celo's and Stable's are also
# chains.NATIVE_TOKEN (chains imports this module, so they are listed here too; the
# selftest keeps the two in step).
_NATIVE_CONTRACTS = {
    "celo": {"0x471ece3750da237f93b8e339c536989b8978a438"},
    "stable": {"0x779ded0c9e1022225f8e0630b35a9b54be713736"},
    "polygon": {"0x0000000000000000000000000000000000001010"},    # system contract, symbol POL
    "optimism": {"0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000"},   # LegacyERC20ETH
    "mantle": {"0xdeaddeaddeaddeaddeaddeaddeaddeaddead0000"},     # legacy MNT
    "abstract": {"0x000000000000000000000000000000000000800a"},   # ZK-stack L2BaseToken
    "xrplevm": {"0xeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"},    # bank XRP (add-xrpl-evm-axelar)
}


def plain(text: str) -> str:
    """Text with look-alike letters replaced by the Latin ones they imitate."""
    return (text or "").translate(_LOOKALIKE)


def _ticker(symbol: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", plain(symbol).upper())


def verdict(chain: str, contract: str, symbol: str, name: str = "",
            flagged: bool = False) -> Optional[str]:
    """Why this token is junk, or None if nothing marks it as such."""
    contract = (contract or "").lower()
    known = {t["contract"].lower(): t for t in assets.tokens_for(chain).values()}
    if contract and contract in known:
        return None
    if flagged:
        return "flagged as scam by the indexer"
    text = plain(f"{symbol} {name}")
    hit = _phishing(text)
    link = _URL.search(text) or _HANDLE.search(text)
    if link:
        found = link.group(0).strip()
        if hit and (hit["host"] in found.lower() or hit["verdict"] != "lookalike"):
            shown = hit["host"] + (f"/{hit['path']}" if hit["path"] else "")
            where = "" if hit["host"] in found.lower() else f"; {shown}"
            return f"link in its name ({found}) — {_domains().short(hit)}{where}"
        return f"link in its name ({found})"
    if hit and hit["verdict"] in ("blocked", "blocked-page"):
        # a TLD the link pattern does not know (.dev, .sbs …), but the site is on
        # a downloaded phishing domain list (add-phishing-domains decision 7,
        # add-scamsniffer-domains decision 5)
        shown = hit["host"] + (f"/{hit['path']}" if hit["path"] else "")
        return f"link to a known phishing domain in its name ({shown}, {_domains().lists_named(hit)})"
    if _BAIT.search(text):
        return f"bait word in its name ({_BAIT.search(text).group(0)})"
    tick = _ticker(symbol)
    for t in known.values():
        if tick and tick == _ticker(t["symbol"]):
            return f"counterfeit {t['symbol']} (not the real contract)"
    if tick and tick in _NATIVE.get(chain, ()) and contract not in _NATIVE_CONTRACTS.get(chain, ()):
        return f"counterfeit {tick} (the coin itself is not a token)"
    return None


def _domains():
    from chainrecon.labels import domains
    return domains


def _phishing(text: str) -> Optional[dict]:
    """A blocked (or look-alike) domain named in a token's text, from the local
    phishing domain lists; None without a list. A disputed domain is not returned."""
    import sqlite3
    try:
        return _domains().flagged_in(text, lookalikes=True)
    except (sqlite3.Error, OSError):   # a broken local list never breaks token listing
        return None
