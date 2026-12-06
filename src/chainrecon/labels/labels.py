"""Local label database + risk scoring.

Labels are the single most valuable part of a forensics tool: they turn an
anonymous hex string into "Binance hot wallet" or "Tornado Cash".

Two layers:
  1. known.json  — the curated seed set shipped with the tool (rich names).
  2. imported labels — downloaded by `chainrecon update-labels` from public
     sources (OFAC sanctions on every chain ChainRecon traces, ScamSniffer's
     phishing blacklist) into the labels
     SQLite database (bulk.py), one row per (address, dataset) with provenance.
     They are fetched on the user's machine rather than shipped: ScamSniffer's
     list is GPL-licensed (and frozen upstream since February 2024), OFAC's
     changes often. GraphSense's public TagPacks
     are imported too when PyYAML is installed (`pip install -e ".[labels]"`), and
     eth-labels' EVM account labels (scraped from Etherscan-family explorers,
     stored as weak: strength 1), and wallet-attribution's rows from upstreams
     not imported directly (DefiLlama CEX, cex-list, Etherscan dumps…), each
     keeping its upstream, and Ransomwhere's crowdsourced ransomware payment
     addresses (weak, each naming its ransomware family).
The seed set takes priority on conflicts, so its richer names win. Older
versions kept imported labels in imported_labels.json; that file is migrated
into the database once and renamed to imported_labels.json.migrated.
"""
import csv
import datetime as dt
import gzip
import io
import json
import re
import zipfile
import sqlite3
from pathlib import Path
from typing import Optional, Dict, List

import requests

from chainrecon import addresses, config, untrusted
from chainrecon import risk
from chainrecon.labels import bulk, chainabuse, tonapi, tronscan

_HERE = Path(__file__).parent
_IMPORTED = config.DATA_DIR / "imported_labels.json"
_KNOWN: Dict[str, dict] = {}
_PARTIAL: List[dict] = []


# Public label sources. Each is fetched on `update-labels` and stored as its own
# dataset; where two list the same address the stronger source's label is shown
# (sanctions over phishing) and `labels why` can list both.
# "lines" format = one address per line (comments/blank lines skipped);
# "json-list" = a JSON array of addresses.
# Provenance per source: dataset id, licence, upstream (what the dataset itself
# cites; empty when it cites nothing), the upstream's confidence verbatim (empty
# when it gives none), ChainRecon's strength 0-3 and the kind.
SOURCES: List[dict] = [
    {
        "name": "ScamSniffer — phishing and drainer addresses (EVM)",
        "url": ("https://raw.githubusercontent.com/scamsniffer/scam-database/"
                "main/blacklist/address.json"),
        "format": "json-list",
        "label": "Phishing (ScamSniffer blacklist)",
        "type": "scam",
        "source": ("ScamSniffer phishing address blacklist (github.com/scamsniffer/scam-database, "
                   "blacklist/address.json; not updated upstream since February 2024)"),
        # add-scamsniffer-domains decision 7: ScamSniffer's README says address.json
        # is no longer updated; the entries were reports when made, so they stay
        "upstream_note": "not updated upstream since February 2024 (ScamSniffer now publishes domains only)",
        "source_kind": "research",
        "dataset": "scamsniffer",
        "chain": "evm",
        "category": "phishing",
        "licence": "GPL-3.0",
        "upstream": "",
        "confidence": "",
        "strength": 2,
        "kind": "attribution",
    },
    {
        "name": "OFAC SDN — sanctioned addresses (every ticker)",
        "former_names": ["OFAC SDN — sanctioned ETH addresses"],
        "url": ("https://raw.githubusercontent.com/0xB10C/"
                "ofac-sanctioned-digital-currency-addresses/lists/"),
        "format": "ofac-tickers",
        "label": "OFAC SDN (sanctioned)",
        "type": "sanctioned",
        "source": ("US Treasury OFAC SDN list, digital-currency addresses as extracted by "
                   "github.com/0xB10C/ofac-sanctioned-digital-currency-addresses"),
        "source_kind": "official-list",
        "dataset": "ofac-0xb10c",
        "chain": "eth",
        "category": "sanctioned",
        "licence": "MIT; US-Gov public record",
        "upstream": "US Treasury OFAC SDN list",
        "confidence": "authority_data",
        "strength": 3,
        "kind": "attribution",
    },
    {
        "name": "GraphSense public TagPacks (attribution tags, each citing its source)",
        "url": "https://github.com/graphsense/graphsense-tagpacks/archive/refs/heads/master.zip",
        "format": "tagpacks",
        "label": "",
        "type": "unknown",
        "source": "GraphSense public TagPacks (github.com/graphsense/graphsense-tagpacks)",
        "source_kind": "research",
        "dataset": "graphsense-tagpacks",
        "chain": "",
        "category": "",
        "licence": "MIT",
        "upstream": "",
        "confidence": "",
        "strength": 0,
        "kind": "attribution",
    },
    {
        "name": "eth-labels — EVM account labels scraped from Etherscan-family explorers (weak)",
        # the repository's default branch is v1, not master
        "url": "https://raw.githubusercontent.com/dawsbot/eth-labels/v1/data/csv/accounts.csv",
        "format": "eth-labels-csv",
        "label": "",
        "type": "unknown",
        "source": ("eth-labels (github.com/dawsbot/eth-labels, data/csv/accounts.csv): label "
                   "clouds scraped from Etherscan-family explorers; no per-label source"),
        "source_kind": "explorer-tag",
        "dataset": "eth-labels",
        "chain": "",
        "category": "",
        "licence": ("MIT (repository); Etherscan label data — Etherscan's terms forbid "
                    "reproducing its name tags"),
        "upstream": "Etherscan-family label cloud",
        "confidence": "",
        "strength": 1,
        "kind": "attribution",
        # the whole list is copied from Etherscan: only with --etherscan-derived
        "etherscan_derived": True,
    },
    {
        "name": ("wallet-attribution — aggregated labels, only rows from upstreams "
                 "not imported directly"),
        "url": ("https://raw.githubusercontent.com/prettydeath/wallet-attribution/"
                "main/data/_all.csv.gz"),
        "format": "wallet-attribution-csv",
        "label": "",
        "type": "unknown",
        "source": ("wallet-attribution (github.com/prettydeath/wallet-attribution, "
                   "data/_all.csv.gz): labels merged from public datasets, each row naming "
                   "its upstream"),
        "source_kind": "research",
        "dataset": "wallet-attribution",
        "chain": "",
        "category": "",
        "licence": "upstream licences (repository code MIT; each row keeps its upstream's licence)",
        "upstream": "",
        "confidence": "",
        "strength": 0,
        "kind": "attribution",
    },
    {
        "name": "Ransomwhere — crowdsourced ransomware payment addresses (BTC, weak)",
        # Zenodo record 13999026, version 1.1.0 (2024-10-27): the latest, and
        # the same data as api.ransomwhe.re/export, with the licence stated
        "url": "https://zenodo.org/api/records/13999026/files/ransomwhere.json/content",
        "format": "ransomwhere-json",
        "label": "",
        "type": "scam",
        "source": ("Ransomwhere: A Crowdsourced Ransomware Payment Dataset (Zenodo 13999026, "
                   "ransomwhere.json); addresses reported by victims and researchers at "
                   "ransomwhe.re, each with its ransomware family"),
        "source_kind": "community",
        "dataset": "ransomwhere",
        "chain": "btc",
        "category": "ransomware",
        "licence": "CC BY 4.0",
        "upstream": "ransomwhe.re crowdsourced reports",
        "confidence": "",
        "strength": 1,
        "kind": "attribution",
    },
    {
        "name": "mempool mining pools — pool payout addresses (BTC, weak)",
        # github.com/mempool/mining-pools: the list mempool.space names block miners by
        "url": "https://raw.githubusercontent.com/mempool/mining-pools/master/pools-v2.json",
        "format": "mempool-pools-json",
        "label": "",
        "type": "service",
        "source": ("mempool/mining-pools pools-v2.json (github.com/mempool/mining-pools): payout "
                   "addresses and coinbase tags of mining pools, as mempool.space uses them to name "
                   "a block's miner; community-maintained"),
        "source_kind": "community",
        "dataset": "mempool-mining-pools",
        "chain": "btc",
        "category": "miner",
        "licence": "MIT",
        "upstream": "mempool/mining-pools",
        "confidence": "",
        "strength": 1,
        "kind": "attribution",
    },
]

# GraphSense confidence (graphsense-lib tagpack/db/confidence.csv) → ChainRecon
# strength, per design.md §2. Anything else, a missing value included, is
# `unknown`: strength 0, kind heuristic, never shown as the label.
CONFIDENCE_STRENGTH = {
    "override": 3, "ownership": 3, "ledger_immanent": 3, "manual_transaction": 3,
    "authority_data": 3,
    "service_api": 2, "forensic_investigation": 2, "service_data": 2, "trusted_provider": 2,
    "forensic": 2,
    "untrusted_transaction": 1, "web_crawl": 1,
    "heuristic": 0, "unknown": 0,
}

# TagPack `abuse` (wins when present) or `category` → ChainRecon type. Concepts
# with no ChainRecon type yet (darknet market, terrorism financing, a person)
# keep their name with type unknown until the risk engine adds types; a
# sanctions tag never makes an address `sanctioned` (design.md decision 12).
TAGPACK_TYPES = {
    "ransomware": "scam", "sextortion": "scam", "phishing": "scam", "scam": "scam",
    "ponzi_scheme": "scam", "pyramid_scheme": "scam", "investment_fraud": "scam",
    "service_hack": "scam",
    "exchange": "exchange", "mixing_service": "mixer", "coinjoin": "mixer",
    "defi_dex": "dex", "defi": "service", "defi_lending": "service", "wallet_service": "service",
    "service": "service", "miner": "service", "gambling": "service", "organization": "service",
}
# CoinJoin participants: coins were mixed, the owner is not a mixer (design.md
# §2, decision 13). Stored as heuristic rows, never shown as the label.
TAGPACK_HEURISTIC = {"coinjoin"}
# A stablecoin freeze is a fact, not a label (design.md decision 10, task 4.11).
TAGPACK_SKIP = {"black_list"}

# TagPack currency → chains ChainRecon traces, tried in order (as for OFAC).
TAGPACK_CURRENCIES: Dict[str, tuple] = {
    "BTC": ("btc",), "ETH": ("eth",), "TRX": ("tron",), "LTC": ("ltc",), "SOL": ("sol",),
    "DOGE": ("doge",), "BSC": ("bsc",), "BEP20": ("bsc",), "MATIC": ("polygon",),
    "USDT": ("eth", "tron", "btc"), "USDC": ("eth", "tron", "sol"), "XRP": ("xrp",),
    "BCH": ("bch",),
}

# 0xB10C publishes one list per ticker (lists/sanctioned_addresses_<TICKER>.txt).
# Each ticker maps to the chains ChainRecon traces whose address format it may
# use, tried in order; a token list (USDT, USDC) mixes chains, so each address
# takes the first chain it validates for. Tickers with no chain here (XMR, ZEC,
# DASH, XVG, BTG, BSV, ETC) are downloaded only to be counted as
# skipped. Order matters: an address on two lists keeps the first ticker's chain.
OFAC_TICKERS: Dict[str, tuple] = {
    "XBT": ("btc",), "ETH": ("eth",), "TRX": ("tron",), "LTC": ("ltc",), "SOL": ("sol",),
    "ARB": ("arbitrum",), "BSC": ("bsc",),
    "USDT": ("eth", "tron", "btc"), "USDC": ("eth", "tron", "sol"),
    "XMR": (), "ZEC": (), "DASH": (), "XVG": (), "BTG": (), "BSV": (), "ETC": (),
    "BCH": ("bch",), "XRP": ("xrp",),
}
# An SDN entry is sometimes filed under the wrong ticker (a Tron "T…" address
# under XBT). For a traced ticker, an address that fits none of its chains is
# tried against every traced chain before it is skipped: a sanctions list
# should fail closed.
OFAC_ANY_CHAIN = ("eth", "tron", "btc", "ltc", "doge", "sol", "ton", "xrp", "bch")   # bch last: a legacy 1… stays btc

# eth-labels chainId → (ChainRecon chain, the explorer whose label cloud it is),
# in the order an address on several chains picks its row. Other chainIds are
# counted and skipped, named when known.
ETHLABELS_CHAINS: Dict[int, tuple] = {
    1: ("eth", "etherscan.io"), 56: ("bsc", "bscscan.com"), 137: ("polygon", "polygonscan.com"),
    42161: ("arbitrum", "arbiscan.io"), 10: ("optimism", "optimistic.etherscan.io"),
    8453: ("base", "basescan.org"), 59144: ("linea", "lineascan.build"),
    5000: ("mantle", "mantlescan.xyz"), 146: ("sonic", "sonicscan.org"),
    130: ("unichain", "uniscan.xyz"), 42220: ("celo", "celoscan.io"),
    2741: ("abstract", "abscan.org"), 80094: ("berachain", "berascan.com"),
    480: ("worldchain", "worldscan.org"), 1329: ("sei", "seiscan.io"),
    999: ("hyperevm", "hyperevmscan.io"), 143: ("monad", "monadscan.com"),
    9745: ("plasma", "plasmascan.to"), 988: ("stable", "stablescan.xyz"),
    43114: ("avalanche", "snowtrace.io"),
    1440000: ("xrplevm", "explorer.xrplevm.org"),
    100: ("gnosis", "gnosisscan.io"),
}
# eth-labels chain ids ChainRecon does not read: counted by name in the note
ETHLABELS_UNTRACED = {250: "fantom"}
# Etherscan label slug → ChainRecon type. Only slugs that name a category map;
# the hundreds of service names (bitget, deribit, 0x-protocol…) stay `unknown`
# with their name: most of their rows are deposit addresses without the
# `exchange` slug, and a scraped tag is too weak to type them. OFAC slugs never
# make an address sanctioned (design.md decision 12).
ETHLABELS_TYPES = {
    "phish-hack": "scam", "scam": "scam", "heist": "scam", "exploit": "scam",
    "tornado-cash": "mixer", "mixer": "mixer", "ethereum-mixer": "mixer",
    "exchange": "exchange", "dex": "dex", "dex-ag": "dex", "bridge": "bridge",
    "gambling": "service", "mining": "service",
}


# wallet-attribution `source` names that are datasets ChainRecon can import
# itself. A row is skipped when any of its sources (merged rows join them with
# "+") is a dataset in SOURCES: its category and source_url may come from that
# part, so it is the same evidence again, not a second source (design.md
# decision 4). Forta rows are kept until Forta is imported directly (task 4.1).
WA_DIRECT = {"graphsense": "graphsense-tagpacks", "eth-labels": "eth-labels",
             "ofac-sdn": "ofac-0xb10c", "ransomwhere": "ransomwhere", "forta": "forta"}
# Labels copied from Etherscan-family label clouds (design.md decision 15).
# Etherscan's terms (etherscan.io/terms, last updated 2026-08-13) forbid
# reproducing its public labels and name tags and scraping its pages, so these
# are imported only when the user asks for them (`update-labels
# --etherscan-derived`). Forta's rows are partly Etherscan-derived too, but
# wallet-attribution does not say which, so they are kept.
ETHERSCAN_TERMS = ("Etherscan's terms (etherscan.io/terms, last updated 13 August 2026) forbid "
                   "reproducing its public labels and name tags without its consent and "
                   "scraping its pages; these lists are copies made by third parties")
ETHERSCAN_OPT_IN = "Etherscan-derived; run update-labels --etherscan-derived to include it"
WA_ETHERSCAN = {"etherscan-labels"}
_ETHERSCAN_LABEL_PAGE = re.compile(
    r"(?:etherscan\.io|bscscan\.com|polygonscan\.com|arbiscan\.io|basescan\.org|"
    r"lineascan\.build|mantlescan\.xyz|sonicscan\.org|uniscan\.xyz|celoscan\.io|"
    r"abscan\.org|berascan\.com|worldscan\.org|seiscan\.io|hyperevmscan\.io|monadscan\.com|"
    r"plasmascan\.to|stablescan\.xyz|gnosisscan\.io|"
    r"ftmscan\.com|snowtrace\.io)/(?:accounts/label|labelcloud|tokens/label)", re.I)


def _etherscan_tag(pack_name: str, source: str) -> bool:
    """A GraphSense tag copied from an Etherscan-family label cloud: the
    `etherscan-*` packs, or a tag citing a label-cloud page as its source."""
    return pack_name.lower().startswith("etherscan") or bool(_ETHERSCAN_LABEL_PAGE.search(source))


# wallet-attribution network → ChainRecon chain; other networks are counted and skipped.
WA_NETWORKS = {"ethereum": "eth", "bsc": "bsc", "polygon": "polygon", "arbitrum": "arbitrum",
               "optimism": "optimism", "base": "base", "tron": "tron", "bitcoin": "btc",
               "litecoin": "ltc", "dogecoin": "doge", "solana": "sol", "ton": "ton", "ripple": "xrp",
               "xrp": "xrp", "linea": "linea", "mantle": "mantle", "sonic": "sonic",
               "unichain": "unichain", "celo": "celo", "abstract": "abstract",
               "berachain": "berachain", "worldchain": "worldchain", "world chain": "worldchain",
               "sei": "sei", "hyperevm": "hyperevm", "monad": "monad", "plasma": "plasma", "stable": "stable",
               "avalanche": "avalanche", "bitcoin-cash": "bch", "gnosis": "gnosis", "xdai": "gnosis"}
# wallet-attribution category → ChainRecon type. `sanctioned` never makes an
# address sanctioned (decision 12); darknet, terrorism, extremism, mev and
# entity keep their name with type unknown until the risk engine adds types.
WA_TYPES = {"scam": "scam", "hack": "scam", "ransomware": "scam", "exchange": "exchange",
            "mixer": "mixer", "bridge": "bridge", "defi": "service", "gambling": "service",
            "mining": "service", "service": "service"}
# A stablecoin freeze is a fact, not a label (decision 10, task 4.11): rows of
# category `frozen` make no label; the freeze itself is kept apart (WA_FREEZES).
WA_SKIP = {"frozen"}
# wallet-attribution `source` parts that are an issuer's current blacklist,
# rebuilt from the contract's own (un)blacklist events with unfreezes applied
# → (issuer, token). Kept as freeze facts from any row naming them, whatever its
# category or other sources (add-stablecoin-freeze-facts, design.md decision 1).
WA_FREEZES = {"tether-blacklist": ("Tether", "USDT"), "circle-blacklist": ("Circle", "USDC")}
# chains on which each issuer itself freezes its token (what wallet-attribution
# replays: USDT on Ethereum and Tron, USDC on Ethereum); others are counted and skipped
FREEZE_CHAINS = {"Tether": ("eth", "tron"), "Circle": ("eth",)}
WA_CONFIDENCE = {"high": 2, "medium": 1}


# Concepts by which another dataset says an address is sanctioned. They never
# make it `sanctioned` and never beat a typed tag (a Tornado Cash pool stays
# `mixer`); they are stored as the row's sanctions claim, which gives the SDN
# entity name and the "not on the current list" note (design.md decision 12).
SANCTION_CONCEPTS = {"sanction", "sanctioned"}


def _is_sanction(concept: str) -> bool:
    c = (concept or "").strip().lower()
    return c in SANCTION_CONCEPTS or c.startswith("ofac")     # eth-labels: ofac-sanctions-lists


def _sanction_claim(name: str, date: str, upstream: str, *concepts: str) -> str:
    """A dataset's sanctions tag, stored as JSON in the row's `sanction` column."""
    text = " ".join((name, upstream) + concepts).lower()
    return json.dumps({"name": name, "date": date, "upstream": upstream,
                       "list": "OFAC" if "ofac" in text or "treasury" in text else ""})


def _ethlabels_type(slug: str) -> str:
    if slug in ETHLABELS_TYPES:
        return ETHLABELS_TYPES[slug]
    return "scam" if slug.endswith("-exploit") else "unknown"     # bybit-exploit, wazirx-exploit…


def ofac_url(ticker: str) -> str:
    base = next(s["url"] for s in SOURCES if s["format"] == "ofac-tickers")
    return f"{base}sanctioned_addresses_{ticker}.txt"


def _valid(addr: str) -> bool:
    """Accept address shapes from every supported chain, not just EVM."""
    a = addr.strip()
    if a.startswith("0x"):
        return len(a) == 42                       # EVM
    if a.startswith(("bc1", "tb1")):
        return 26 <= len(a) <= 62                 # Bitcoin bech32
    if a.startswith(("1", "3")):
        return 26 <= len(a) <= 35                 # Bitcoin legacy / p2sh
    if a.startswith("t"):
        return len(a) == 34                       # Tron (lower-cased 'T…')
    return 32 <= len(a) <= 44                     # Solana / other base58


def _load_partials() -> List[dict]:
    """Addresses published only in truncated form (e.g. 'bc1qq85v2c9…cu9r').

    Incident reports often abbreviate. Requiring BOTH prefix and suffix to match
    is specific enough to be safe, and lets the tool flag a wallet before the
    full string is public. Exact labels always take priority.
    """
    path = _HERE / "partial.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text())
    except (ValueError, OSError):
        return []
    out = []
    for e in data.get("entries", []):
        pre, suf = e.get("prefix", ""), e.get("suffix", "")
        if len(pre) >= 8 and len(suf) >= 4:       # guard against loose patterns
            out.append(e)
    return out


def _load() -> None:
    global _KNOWN, _PARTIAL
    if _KNOWN:
        return
    try:
        migrate()
    except (sqlite3.Error, OSError):
        pass                    # the old file stays; the next run tries again
    merged: Dict[str, dict] = {}
    # Curated seed. An entry that declares its chain is checked
    # with that chain's validator on the original-case key: guessing from the
    # lower-cased prefix drops Solana addresses that happen to start with 1, 3 or T.
    seed = json.loads((_HERE / "known.json").read_text(encoding="utf-8"))
    for k, v in seed.items():
        chain = v.get("chain") if isinstance(v, dict) else None
        ok = addresses.validate(k, chain)[0] if chain else _valid(k.lower())
        if ok:
            # lookups use one spelling: TON's "UQ…" (an "EQ…" key never matched), XRP's classic
            k = addresses.canonical(k, chain) if chain else k
            merged[k.lower()] = v
    # THORChain and MAYAChain routers (specs thorchain-swaps, mayachain-swaps): curated
    # bridge labels from the shipped router list, unless known.json already says something
    # about the address. Entities are GraphSense ActorPack ids.
    from chainrecon import thorchain
    entity = {thorchain.THORCHAIN: "thorchain", thorchain.MAYACHAIN: "mayaprotocol"}
    for r in thorchain.router_entries():
        a = str(r.get("address") or "").lower()
        proto = r.get("protocol") or thorchain.THORCHAIN
        if a not in merged and _valid(a) and proto in entity:
            seen = f"seen {r['first_seen']} to {r['last_seen']}" if r.get("first_seen") else ""
            cur = "current router" if r.get("current") else ""
            merged[a] = {"name": f"{thorchain.pname(proto)}: Router", "type": "bridge", "chain": r.get("chain"),
                         "entity": entity[proto], "source_kind": "research",
                         "source": "; ".join(x for x in (thorchain.router_source(proto), seen, cur) if x),
                         "added": thorchain._router_doc.get("fetched") or ""}
    # THORChain vaults on Tron and Solana (add-thorchain-tron-solana decision 8): bridge
    # labels from the shipped vault list, checked with the chain's validator on the
    # original case (a lower-cased Solana key may not look like one)
    for v in thorchain.vault_entries():
        raw = str(v.get("address") or "")
        a = raw.lower()
        if a and a not in merged and addresses.validate(raw, v.get("chain"))[0]:
            seen = f"seen paying out {v['first_seen']} to {v['last_seen']}" if v.get("first_seen") else ""
            now = f"THORNode asgard {v['asgard']}" if v.get("asgard") else ""
            merged[a] = {"name": "THORChain: Vault", "type": "bridge", "chain": v.get("chain"),
                         "entity": "thorchain", "source_kind": "research",
                         "source": "; ".join(x for x in (thorchain.vault_source(), seen, now) if x),
                         "added": thorchain.vault_fetched()}
    # Chainflip Vaults (spec chainflip-swaps): curated bridge labels from the shipped list,
    # entity "chainflip" of GraphSense's ActorPack
    from chainrecon import chainflip
    for v in chainflip.vault_entries():
        a = str(v.get("address") or "").lower()
        if a and a not in merged and _valid(a):
            seen = f"seen {v['first_seen']} to {v['last_seen']}" if v.get("first_seen") else ""
            how = chainflip.vault_how(v)
            merged[a] = {"name": "Chainflip: Vault", "type": "bridge", "chain": v.get("chain"),
                         "entity": "chainflip", "source_kind": "research",
                         "source": "; ".join(x for x in (chainflip.vault_source(), how, seen) if x),
                         "added": chainflip._doc.get("fetched") or ""}
    # Axelar (add-xrpl-evm-axelar decision 6): Gateway, ITS and Gas Service on every
    # chain Axelar's own deployment list names, and its XRP Ledger multisig account. One
    # address is often the same contract on many chains, so the chains go in the source.
    from chainrecon import axelar
    for e in axelar.entries():
        raw = str(e.get("address") or "")
        chains = e.get("chains") or []
        one = chains[0] if len(chains) == 1 else None
        a = raw.lower()
        ok = addresses.validate(raw, one)[0] if one in ("xrp", "sol") else _valid(a)
        if a and a not in merged and ok:
            merged[a] = {"name": e.get("name") or "Axelar", "type": "bridge", "chain": one,
                         "entity": "cr:axelar", "source_kind": "self-published",
                         "source": f"{axelar.source()}; {', '.join(e.get('contracts', []))} on "
                                   f"{', '.join(chains)}; fetched {axelar.fetched()}",
                         "added": axelar.fetched()}
    # IBC escrow accounts on XRPL EVM (add-xrpl-evm-cosmos-side decision 5): derived from
    # each channel's name as ICS-20 defines it, named by the counterparty chain id
    from chainrecon import ibc
    for e in ibc.escrow_labels("xrplevm"):
        a = e["address"]
        if a not in merged:
            merged[a] = {"name": e["label"], "type": "bridge", "chain": "xrplevm",
                         "source_kind": "research",
                         "source": f"derived from the channel name (ICS-20): escrow of {e['channel']}; "
                                   f"counterparty chain {e['chain_id']} read from the channel's client "
                                   f"state on cosmos-api.xrplevm.org, {ibc.CHANNELS_READ}",
                         "added": ibc.CHANNELS_READ}
    # Cosmos SDK module accounts on XRPL EVM (add-xrpl-evm-staking-rows decision 4):
    # derived from the module name; rows with them are fees, rewards, stakes, deposits
    for e in ibc.module_labels("xrplevm"):
        a = e["address"]
        if a not in merged:
            merged[a] = {"name": e["label"], "type": "service", "chain": "xrplevm",
                         "source_kind": "research",
                         "source": "derived from the module name (Cosmos SDK module account: "
                                   "first 20 bytes of SHA-256 of the name)",
                         "added": "2026-12-04"}
    _KNOWN = merged
    _PARTIAL = _load_partials()


def _match_partial(address: str) -> Optional[dict]:
    a = address.strip().lower()
    for e in _PARTIAL:
        if a.startswith(e["prefix"].lower()) and a.endswith(e["suffix"].lower()):
            return {"name": e["name"], "type": e["type"], "partial": True,
                    "source": e.get("source", "")}
    return None


def _list_of(entry: dict) -> str:
    """Which source an imported entry came from."""
    if entry.get("list"):
        return entry["list"]
    return next((s["name"] for s in SOURCES if s["label"] == entry.get("name")), "")


def _source_named(name: str) -> Optional[dict]:
    """A source by its current name or one it had in an older version."""
    return next((s for s in SOURCES if name == s["name"] or name in s.get("former_names", ())),
                None)


def _dataset_meta(src: dict, imported_at: str) -> dict:
    return {"dataset": src["dataset"], "title": src["name"], "source": src["source"],
            "source_kind": src["source_kind"], "url": src["url"], "licence": src["licence"],
            "imported_at": imported_at}


def _row(src: dict, addr: str, imported_at: str, chain: str = "") -> dict:
    return {"key": addr, "chain": chain or src["chain"], "name": src["label"], "type": src["type"],
            "category": src["category"], "upstream": src["upstream"], "licence": src["licence"],
            "imported_at": imported_at, "lastmod": "", "confidence": src["confidence"],
            "strength": src["strength"], "kind": src["kind"], "actor": ""}


LEGACY_DATASET = "imported-json"


def migrate() -> int:
    """Move an older version's imported_labels.json into the labels database, once.

    Entries are assigned to their source's dataset (by list name, or by label for
    files that predate list names); an entry from no known source keeps its own
    source text as upstream under the `imported-json` dataset. A dataset already
    in the database is not overwritten by the old file. The file is then renamed
    to imported_labels.json.migrated. Returns the number of addresses moved.
    """
    if not _IMPORTED.exists():
        return 0
    try:
        raw = json.loads(_IMPORTED.read_text())
    except (ValueError, OSError):
        raw = None
    if not isinstance(raw, dict):
        return 0                                   # unreadable: leave it for the user
    from chainrecon.labels import audit
    fallback = dt.date.fromtimestamp(_IMPORTED.stat().st_mtime).isoformat()
    have = bulk.datasets()
    groups: Dict[str, tuple] = {}
    for addr, v in raw.items():
        addr = addr.strip().lower()
        if not isinstance(v, dict) or not _valid(addr):
            continue
        when = re.search(r"downloaded (\d{4}-\d{2}-\d{2})", v.get("source", ""))
        when = when[1] if when else fallback
        src = _source_named(_list_of(v))
        if src:
            meta = _dataset_meta(src, when)
            row = _row(src, addr, when)
        else:
            meta = {"dataset": LEGACY_DATASET, "title": "labels imported by an earlier version",
                    "source": "", "source_kind": "", "url": "", "licence": "",
                    "imported_at": when}
            row = {"key": addr, "chain": "", "name": v.get("name", ""),
                   "type": v.get("type", "unknown"), "category": "",
                   "upstream": v.get("source", ""), "licence": "", "imported_at": when,
                   "lastmod": "", "confidence": "",
                   "strength": audit.SOURCE_RANK.get(v.get("source_kind", ""), 0),
                   "kind": "attribution", "actor": ""}
        if meta["dataset"] in have:
            continue
        groups.setdefault(meta["dataset"], (meta, []))[1].append(row)
    moved = 0
    for meta, rows in groups.values():
        meta["imported_at"] = max(r["imported_at"] for r in rows)
        moved += bulk.replace_dataset(meta, rows)
    _IMPORTED.replace(_IMPORTED.with_name(_IMPORTED.name + ".migrated"))
    return moved


def _fetch_ofac(src: dict, today: str, timeout: int) -> tuple:
    """Every 0xB10C ticker list → (rows, note, error).

    An address is kept when it validates for one of its ticker's chains, or,
    filed under the wrong ticker, for another chain ChainRecon traces; the rest
    are counted as skipped. A ticker ChainRecon traces that cannot be
    fetched fails the whole import, so the previous copy stays: a partial
    sanctions list would silently drop labels. A skipped ticker that cannot be
    fetched is only mentioned.
    """
    rows: Dict[str, dict] = {}
    skipped: Dict[str, int] = {}
    invalid, misfiled, unreachable = 0, 0, []
    for ticker, chains in OFAC_TICKERS.items():
        try:
            resp = requests.get(ofac_url(ticker), timeout=timeout)
            resp.raise_for_status()
            lines = resp.text.splitlines()
        except requests.RequestException as e:
            if chains:
                return [], "", f"{ticker} list: {e}"
            unreachable.append(ticker)
            continue
        for line in lines:
            a = line.strip()
            if not a or a.startswith("#"):
                continue
            if not chains:
                skipped[ticker] = skipped.get(ticker, 0) + 1
                continue
            chain = next((c for c in chains if addresses.validate(a, c)[0]), None)
            if chain is None:
                chain = next((c for c in OFAC_ANY_CHAIN if addresses.validate(a, c)[0]), None)
                misfiled += chain is not None
            if chain is None:
                invalid += 1
            else:
                a = addresses.canonical(a, chain)
                if a.lower() not in rows:
                    rows[a.lower()] = _row(src, a.lower(), today, chain)
    parts = []
    if skipped:
        parts.append(f"skipped {sum(skipped.values())} on chains ChainRecon does not trace ("
                     + ", ".join(f"{t} {n}" for t, n in skipped.items()) + ")")
    if invalid:
        parts.append(f"skipped {invalid} that are not valid addresses")
    if misfiled:
        parts.append(f"kept {misfiled} listed under another ticker's name")
    if unreachable:
        parts.append("could not count " + ", ".join(unreachable))
    return list(rows.values()), "; ".join(parts), None


def _yaml():
    """PyYAML when installed (the optional `[labels]` extra), else None."""
    try:
        import yaml
    except ImportError:
        return None
    return yaml


def _tag_rank(row: dict) -> tuple:
    """Which TagPack tag an address keeps: a typed tag over a sanctions tag,
    then an attribution over a heuristic, then the stronger."""
    return (not _is_sanction(row["category"]), row["kind"] == "attribution", row["strength"])


def _tagpack_rows(packs: Dict[str, str], src: dict, today: str, yaml,
                  etherscan: bool = False) -> tuple:
    """TagPack files (name → YAML text) → (rows, note).

    Each tag inherits the pack header's fields it does not set itself. Only the
    safe loader is used (libyaml's when available: same rules, faster). One row
    per address: when several tags name it, the strongest attribution is kept.
    """
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    rows: Dict[str, dict] = {}
    claims: Dict[str, str] = {}
    skipped: Dict[str, int] = {}
    invalid, frozen, copied, unreadable = 0, 0, 0, []
    for name, text in sorted(packs.items()):
        try:
            pack = yaml.load(text, Loader=loader)
            tags = pack.get("tags") or []
            if not isinstance(tags, list):
                raise ValueError("tags is not a list")
        except (yaml.YAMLError, AttributeError, ValueError):
            unreadable.append(name)
            continue
        header = {k: v for k, v in pack.items() if k != "tags"}
        for tag in tags:
            if not isinstance(tag, dict):
                invalid += 1
                continue
            t = {**header, **tag}
            if not etherscan and _etherscan_tag(name, str(t.get("source") or "")):
                copied += 1
                continue
            addr = str(t.get("address") or "").strip()
            concept = str(t.get("abuse") or t.get("category") or "")
            if concept in TAGPACK_SKIP or str(t.get("category") or "") in TAGPACK_SKIP:
                frozen += 1
                continue
            currency = str(t.get("currency") or "").upper()
            chains = TAGPACK_CURRENCIES.get(currency) if currency else OFAC_ANY_CHAIN
            if chains is None:
                skipped[currency] = skipped.get(currency, 0) + 1
                continue
            chain = next((c for c in chains if addr and addresses.validate(addr, c)[0]), None)
            if chain is None:
                invalid += 1
                continue
            addr = addresses.canonical(addr, chain)
            confidence = str(t.get("confidence") or "")
            strength = CONFIDENCE_STRENGTH.get(confidence, 0)
            kind = "attribution" if confidence in CONFIDENCE_STRENGTH and strength > 0 \
                else "heuristic"
            if concept in TAGPACK_HEURISTIC or str(t.get("category") or "") in TAGPACK_HEURISTIC:
                strength, kind = 0, "heuristic"
            row = {"key": addr.lower(), "chain": chain,
                   "name": str(t.get("label") or t.get("actor") or t.get("title") or ""),
                   "type": TAGPACK_TYPES.get(concept, "unknown"), "category": concept,
                   "upstream": str(t.get("source") or ""), "licence": src["licence"],
                   "imported_at": today, "lastmod": str(t.get("lastmod") or ""),
                   "confidence": confidence, "strength": strength, "kind": kind,
                   "actor": str(t.get("actor") or "")}
            if _is_sanction(concept) or _is_sanction(str(t.get("category") or "")):
                # aidecisions_ofac: who was listed, not what the address is
                claims.setdefault(row["key"], _sanction_claim(
                    row["name"], row["lastmod"], row["upstream"], concept))
            old = rows.get(row["key"])
            if old is None or _tag_rank(row) > _tag_rank(old):
                rows[row["key"]] = row
    for key, claim in claims.items():
        rows[key]["sanction"] = claim
    parts = []
    if skipped:
        top = sorted(skipped.items(), key=lambda kv: -kv[1])
        parts.append(f"skipped {sum(skipped.values())} on chains ChainRecon does not trace ("
                     + ", ".join(f"{c} {n}" for c, n in top[:8])
                     + (", …" if len(top) > 8 else "") + ")")
    if frozen:
        parts.append(f"skipped {frozen} stablecoin-blacklist tags (historical, unfreezes not "
                     "applied; current blacklists come from wallet-attribution)")
    if copied:
        parts.append(f"skipped {copied} tags copied from Etherscan label clouds "
                     "(run update-labels --etherscan-derived to include them)")
    if invalid:
        parts.append(f"skipped {invalid} that are not valid addresses")
    heuristic = sum(r["kind"] == "heuristic" for r in rows.values())
    if heuristic:
        parts.append(f"{heuristic} stored as heuristic, never shown as a label")
    if unreadable:
        parts.append(f"could not read {len(unreadable)} packs ({', '.join(unreadable[:5])})")
    return list(rows.values()), "; ".join(parts)


ACTORPACK_PATH = "actors/graphsense.actorpack.yaml"


def _actor_entities(text: str, yaml) -> Optional[List[dict]]:
    """The GraphSense ActorPack → entity dicts for bulk.replace_dataset, or None
    when it cannot be read (add-entity-model decision 2). Kept: id, label,
    categories, jurisdictions, uri, top-level aliases, context.uris and
    context.legal_name; images, refs, handles and market ids are not."""
    loader = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    try:
        pack = yaml.load(text, Loader=loader)
        actors = pack.get("actors")
        if not isinstance(actors, list):
            return None
    except (yaml.YAMLError, AttributeError):
        return None

    def strs(v) -> List[str]:
        return [str(x) for x in v if isinstance(x, (str, int))] if isinstance(v, list) else []
    lastmod = str(pack.get("lastmod") or "")
    out, seen = [], set()
    for a in actors:
        if not isinstance(a, dict) or not isinstance(a.get("id"), (str, int)):
            continue
        aid = str(a["id"]).strip()
        if not aid or aid in seen or aid.startswith("cr:"):
            continue
        seen.add(aid)
        ctx = a.get("context") if isinstance(a.get("context"), dict) else {}
        website = bulk.host(str(a.get("uri") or ""))
        hosts = [h for h in (bulk.host(u) for u in strs(ctx.get("uris"))) if h and h != website]
        legal = str(ctx.get("legal_name") or "").strip()
        out.append({"id": aid, "name": str(a.get("label") or aid).strip() or aid,
                    "categories": strs(a.get("categories")),
                    "jurisdictions": strs(a.get("jurisdictions")),
                    "website": website, "hosts": hosts,
                    "aliases": strs(a.get("aliases")) + ([legal] if legal else []),
                    "lastmod": lastmod, "source": f"GraphSense ActorPack ({ACTORPACK_PATH})"})
    return out


def _fetch_tagpacks(src: dict, today: str, timeout: int, etherscan: bool = False) -> tuple:
    """GraphSense's TagPack repository as one zip → (rows, note, error, None, entities).

    The archive is one consistent snapshot of every pack. Without PyYAML nothing
    is downloaded and the previous copy stays. The ActorPack in the same archive
    gives the entities (add-entity-model decision 2); when it is missing or
    unreadable `entities` is None and the stored entities stay.
    """
    yaml = _yaml()
    if yaml is None:
        return [], "", ("PyYAML is not installed; to import GraphSense TagPacks run "
                        "pip install -e \".[labels]\" (or pip install pyyaml)")
    try:
        resp = requests.get(src["url"], timeout=timeout)
        resp.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
            packs = {n.split("/packs/", 1)[1]: z.read(n).decode("utf-8")
                     for n in z.namelist()
                     if "/packs/" in n and n.endswith((".yaml", ".yml"))}
            actor_files = [n for n in z.namelist() if n.endswith("/" + ACTORPACK_PATH)]
            actor_text = z.read(actor_files[0]).decode("utf-8", "replace") if actor_files else None
    except (requests.RequestException, zipfile.BadZipFile, UnicodeDecodeError, OSError) as e:
        return [], "", f"{e}"
    rows, note = _tagpack_rows(packs, src, today, yaml, etherscan)
    entities = _actor_entities(actor_text, yaml) if actor_text is not None else None
    if actor_text is None:
        enote = "no ActorPack in the archive; kept the stored entities"
    elif entities is None:
        enote = "could not read the ActorPack; kept the stored entities"
    elif not entities:
        entities, enote = None, "the ActorPack lists no actors; kept the stored entities"
    else:
        enote = f"{len(entities)} entities from the ActorPack"
    note = f"{len(packs)} packs" + (f"; {note}" if note else "") + f"; {enote}"
    return rows, note, None, None, entities


def _ethlabels_rows(text: str, src: dict, today: str) -> tuple:
    """eth-labels accounts.csv (address,chainId,label,nameTag) → (rows, note).

    One address can carry several label slugs and appear on several chains. Its
    slugs are grouped per chain; the chain whose slugs give the riskiest type
    wins (a phishing tag on BSC is not hidden by a token tag on Ethereum), ties
    in ETHLABELS_CHAINS order. That chain's slugs are kept in `category`.
    """
    reader = csv.DictReader(io.StringIO(text))
    if not {"address", "chainId", "label"} <= set(reader.fieldnames or ()):
        raise ValueError(f"unexpected columns {reader.fieldnames}")
    order = {cid: i for i, cid in enumerate(ETHLABELS_CHAINS)}
    groups: Dict[str, Dict[int, dict]] = {}
    skipped: Dict[str, int] = {}
    invalid = 0
    for r in reader:
        addr = (r.get("address") or "").strip()
        try:
            cid = int(r.get("chainId") or "")
        except ValueError:
            cid = -1
        if cid not in ETHLABELS_CHAINS:
            name = ETHLABELS_UNTRACED.get(cid, f"chainId {r.get('chainId') or '?'}")
            skipped[name] = skipped.get(name, 0) + 1
            continue
        chain = ETHLABELS_CHAINS[cid][0]
        if not addresses.validate(addr, chain)[0]:
            invalid += 1                      # e.g. truncated "0x1985EA6E...2Fdb25c87"
            continue
        slug = (r.get("label") or "").strip()
        tag = (r.get("nameTag") or "").strip()
        g = groups.setdefault(addr.lower(), {}).setdefault(cid, {"slugs": {}, "tags": []})
        if slug:
            g["slugs"].setdefault(slug, tag if tag.lower() != "null" else "")
            if tag and tag.lower() != "null" and not g["slugs"][slug]:
                g["slugs"][slug] = tag
        if tag and tag.lower() != "null":
            g["tags"].append(tag)
    rows = []
    for addr, by_chain in groups.items():
        def rank(item):
            cid, g = item
            return (-max((RISK.get(_ethlabels_type(s), 0) for s in g["slugs"]), default=0),
                    order[cid])
        cid, g = min(by_chain.items(), key=rank)
        slug = max(sorted(g["slugs"]), key=lambda s: RISK.get(_ethlabels_type(s), 0), default="")
        name = g["slugs"].get(slug) or next(iter(g["tags"]), "") or slug
        if not name:
            invalid += 1
            continue
        chain, host = ETHLABELS_CHAINS[cid]
        ofac = sorted({s for gg in by_chain.values() for s in gg["slugs"] if _is_sanction(s)})
        claim = _sanction_claim(next((gg["slugs"][s] for gg in by_chain.values()
                                      for s in ofac if gg["slugs"].get(s)), ""),
                                "", f"{src['upstream']} ({host})", *ofac) if ofac else ""
        rows.append({"key": addr, "chain": chain, "name": name, "type": _ethlabels_type(slug),
                     "category": ", ".join(sorted(g["slugs"])),
                     "upstream": f"{src['upstream']} ({host})", "licence": src["licence"],
                     "imported_at": today, "lastmod": "", "confidence": src["confidence"],
                     "strength": src["strength"], "kind": src["kind"], "actor": "",
                     "sanction": claim})
    parts = []
    if skipped:
        top = sorted(skipped.items(), key=lambda kv: -kv[1])
        parts.append(f"skipped {sum(skipped.values())} rows on chains ChainRecon does not trace ("
                     + ", ".join(f"{c} {n}" for c, n in top) + ")")
    if invalid:
        parts.append(f"skipped {invalid} that are not valid addresses")
    return rows, "; ".join(parts)


def _fetch_ethlabels(src: dict, today: str, timeout: int) -> tuple:
    """eth-labels' accounts.csv → (rows, note, error); a failure keeps the previous copy."""
    try:
        resp = requests.get(src["url"], timeout=timeout)
        resp.raise_for_status()
        rows, note = _ethlabels_rows(resp.text, src, today)
    except (requests.RequestException, ValueError, csv.Error) as e:
        return [], "", f"{e}"
    return rows, note, None


def _wa_freezes(r: dict, parts: List[str], today: str, facts: Dict[tuple, dict],
                off_chain: Dict[str, int]) -> int:
    """The issuer-blacklist facts one wallet-attribution row carries, added to
    `facts` keyed by (address, chain, issuer); returns how many were invalid."""
    issuers = [WA_FREEZES[p] for p in parts if p in WA_FREEZES]
    if not issuers:
        return 0
    network = (r.get("network") or "").strip()
    chain = WA_NETWORKS.get(network)
    addr = (r.get("address") or "").strip()
    bad = 0
    for issuer, token in issuers:
        if chain not in FREEZE_CHAINS[issuer]:
            off_chain[network or "?"] = off_chain.get(network or "?", 0) + 1
            continue
        if not addresses.validate(addr, chain)[0]:
            bad += 1
            continue
        part = next(p for p, v in WA_FREEZES.items() if v[0] == issuer)
        facts.setdefault((addr.lower(), chain, issuer), {
            "key": addr.lower(), "chain": chain, "issuer": issuer, "token": token,
            "as_of": (r.get("last_updated") or "").strip(), "imported_at": today,
            "upstream": f"{part} (rebuilt from the issuer's contract events by wallet-attribution)"})
    return bad


# wallet-attribution `entity` values that name no organisation (add-entity-model decision 4)
WA_ENTITY_JUNK = {"genesis-address", "token-contract", "contract-deployer", "take-action"}
# types whose wallet-attribution `entity` names an organisation; for scam, hack and
# ransomware rows it names a campaign or family
ENTITY_TYPES = {"exchange", "mixer", "bridge", "service"}


def _wa_entity_name(value, typ: str) -> str:
    name = str(value or "").strip()
    if typ not in ENTITY_TYPES or name.lower() in WA_ENTITY_JUNK or not re.search(r"[^\W\d_]", name):
        return ""
    return name


def _wa_rows(text: str, src: dict, today: str, etherscan: bool = False) -> tuple:
    """wallet-attribution's CSV (address,network,entity,label,category,source,
    source_url,confidence,last_updated) → (rows, note, freezes).

    Rows with a source ChainRecon imports directly are skipped (WA_DIRECT), and
    so are stablecoin freezes and networks ChainRecon does not trace. The row's
    `source` and `source_url` become the upstream. One row per address: when it
    is listed on several networks, the riskiest type wins, then the higher
    confidence, then WA_NETWORKS order.

    Issuer blacklists (WA_FREEZES) are read from every row before any of those
    skips and returned apart as freeze facts, never as labels.
    """
    reader = csv.DictReader(io.StringIO(text))
    need = {"address", "network", "label", "category", "source", "source_url", "confidence"}
    if not need <= set(reader.fieldnames or ()):
        raise ValueError(f"unexpected columns {reader.fieldnames}")
    direct = {s["dataset"] for s in SOURCES}
    order = {n: i for i, n in enumerate(WA_NETWORKS)}
    rows: Dict[str, tuple] = {}
    claims: Dict[str, str] = {}
    untraced: Dict[str, int] = {}
    dup: Dict[str, int] = {}
    frozen = invalid = repeated = copied = 0
    facts: Dict[tuple, dict] = {}
    off_chain: Dict[str, int] = {}
    bad_facts = 0
    for r in reader:
        parts = [p.strip() for p in (r.get("source") or "").split("+") if p.strip()]
        bad_facts += _wa_freezes(r, parts, today, facts, off_chain)
        if not etherscan and WA_ETHERSCAN & set(parts):
            copied += 1
            continue
        again = sorted({p for p in parts if WA_DIRECT.get(p) in direct})
        if again:
            repeated += 1
            for p in again:
                dup[p] = dup.get(p, 0) + 1
            continue
        category = (r.get("category") or "").strip()
        if category in WA_SKIP:
            frozen += 1
            continue
        network = (r.get("network") or "").strip()
        chain = WA_NETWORKS.get(network)
        if chain is None:
            untraced[network or "?"] = untraced.get(network or "?", 0) + 1
            continue
        addr = (r.get("address") or "").strip()
        if not addresses.validate(addr, chain)[0]:
            invalid += 1
            continue
        addr = addresses.canonical(addr, chain)
        name = (r.get("label") or "").strip() or (r.get("entity") or "").strip()
        if not name:
            invalid += 1
            continue
        confidence = (r.get("confidence") or "").strip()
        strength = WA_CONFIDENCE.get(confidence, 0)
        typ = WA_TYPES.get(category, "unknown")
        url = (r.get("source_url") or "").strip()
        upstream = "+".join(parts) + (f" ({url})" if url else "")
        row = {"key": addr.lower(), "chain": chain, "name": name, "type": typ,
               "category": category, "upstream": upstream, "licence": src["licence"],
               "imported_at": today, "lastmod": (r.get("last_updated") or "").strip(),
               "confidence": confidence, "strength": strength,
               "kind": "attribution" if strength > 0 else "heuristic", "actor": "",
               "entity_name": _wa_entity_name(r.get("entity"), typ)}
        if _is_sanction(category):
            claims.setdefault(row["key"], _sanction_claim(name, row["lastmod"], upstream, category))
        rank = (_is_sanction(category), -RISK.get(typ, 0), -strength,
                order[network])
        old = rows.get(row["key"])
        if old is None or rank < old[0]:
            rows[row["key"]] = (rank, row)
    parts_note = []
    if dup:
        parts_note.append(f"skipped {repeated} rows citing a source imported directly ("
                          + ", ".join(f"{p} {n}" for p, n in sorted(dup.items(), key=lambda kv: -kv[1]))
                          + ")")
    if copied:
        parts_note.append(f"skipped {copied} rows copied from Etherscan label pages "
                          "(run update-labels --etherscan-derived to include them)")
    if facts or frozen:
        by_issuer = {}
        for f in facts.values():
            by_issuer[f["issuer"]] = by_issuer.get(f["issuer"], 0) + 1
        kept = " and ".join(f"{by_issuer.get(i, 0)} {i}" for i in ("Tether", "Circle"))
        parts_note.append(f"kept {kept} blacklist entries as facts (not labels)")
    if off_chain or bad_facts:
        why = []
        if off_chain:
            why.append("on chains where the issuer does not freeze ("
                       + ", ".join(f"{c} {n}" for c, n in sorted(off_chain.items(), key=lambda kv: -kv[1]))
                       + ")")
        if bad_facts:
            why.append(f"{bad_facts} not valid addresses")
        parts_note.append(f"skipped {sum(off_chain.values()) + bad_facts} blacklist entries: "
                          + "; ".join(why))
    if untraced:
        top = sorted(untraced.items(), key=lambda kv: -kv[1])
        parts_note.append(f"skipped {sum(untraced.values())} on chains ChainRecon does not trace ("
                          + ", ".join(f"{c} {n}" for c, n in top[:8])
                          + (", …" if len(top) > 8 else "") + ")")
    if invalid:
        parts_note.append(f"skipped {invalid} that are not valid addresses")
    for key, claim in claims.items():
        rows[key][1]["sanction"] = claim
    return [row for _, row in rows.values()], "; ".join(parts_note), list(facts.values())


def _fetch_wa(src: dict, today: str, timeout: int, etherscan: bool = False) -> tuple:
    """wallet-attribution's gzipped CSV → (rows, note, error); a failure keeps the previous copy."""
    try:
        resp = requests.get(src["url"], timeout=timeout)
        resp.raise_for_status()
        body = resp.content
        text = (gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body).decode("utf-8")
        rows, note, facts = _wa_rows(text, src, today, etherscan)
    except (requests.RequestException, OSError, EOFError, UnicodeDecodeError, ValueError,
            csv.Error) as e:
        return [], "", f"{e}"
    return rows, note, None, facts


# Ransomwhere `blockchain` → ChainRecon chain; every record is Bitcoin today.
RW_CHAINS = {"bitcoin": "btc"}


def _ransomwhere_rows(text: str, src: dict, today: str) -> tuple:
    """Ransomwhere's JSON (a list of {address, blockchain, family, updatedAt,
    transactions…}) → (rows, note).

    The family is kept verbatim as `ransomware: <family>` (design.md decision
    11), `Unlabeled` included: it is not guessed. The type is `scam` until the
    risk engine adds a ransomware type (task 4.8). Payment amounts and
    transactions are not stored: they are on-chain facts ChainRecon reads itself.
    """
    data = json.loads(text)
    if isinstance(data, dict):                     # api.ransomwhe.re/export wraps it
        data = data.get("result")
    if not isinstance(data, list):
        raise ValueError("expected a JSON list of addresses")
    families: Dict[str, dict] = {}
    untraced: Dict[str, int] = {}
    invalid = 0
    for r in data:
        if not isinstance(r, dict):
            invalid += 1
            continue
        network = str(r.get("blockchain") or "").strip().lower()
        chain = RW_CHAINS.get(network)
        if chain is None:
            untraced[network or "?"] = untraced.get(network or "?", 0) + 1
            continue
        addr = str(r.get("address") or "").strip()
        if not addresses.validate(addr, chain)[0]:
            invalid += 1
            continue
        family = str(r.get("family") or "").strip() or "Unlabeled"
        g = families.setdefault(addr.lower(), {"chain": chain, "families": set(), "lastmod": ""})
        g["families"].add(family)
        g["lastmod"] = max(g["lastmod"], str(r.get("updatedAt") or "")[:10])
    rows = []
    for addr, g in families.items():
        # a labelled family says more than `Unlabeled` about the same address
        fams = sorted(g["families"] - {"Unlabeled"}) or ["Unlabeled"]
        fam = ", ".join(fams)
        rows.append({"key": addr, "chain": g["chain"], "name": f"Ransomware: {fam}",
                     "type": src["type"], "category": f"ransomware: {fam}",
                     "upstream": src["upstream"], "licence": src["licence"],
                     "imported_at": today, "lastmod": g["lastmod"],
                     "confidence": src["confidence"], "strength": src["strength"],
                     "kind": src["kind"], "actor": ""})
    parts = []
    unlabeled = sum(r["category"] == "ransomware: Unlabeled" for r in rows)
    if unlabeled:
        parts.append(f"{unlabeled} with family Unlabeled")
    if untraced:
        parts.append(f"skipped {sum(untraced.values())} on chains ChainRecon does not trace ("
                     + ", ".join(f"{c} {n}" for c, n in sorted(untraced.items(),
                                                                key=lambda kv: -kv[1])) + ")")
    if invalid:
        parts.append(f"skipped {invalid} that are not valid addresses")
    return rows, "; ".join(parts)


def _fetch_ransomwhere(src: dict, today: str, timeout: int) -> tuple:
    """Ransomwhere's JSON from Zenodo → (rows, note, error); a failure keeps the previous copy."""
    try:
        resp = requests.get(src["url"], timeout=timeout)
        resp.raise_for_status()
        rows, note = _ransomwhere_rows(resp.text, src, today)
    except (requests.RequestException, ValueError) as e:
        return [], "", f"{e}"
    return rows, note, None


def _pools_rows(text: str, src: dict, today: str) -> tuple:
    """mempool's pools-v2.json → (label rows, note, pools) (design decision 3).
    A payout address listed under two pools gets no label: it is not known
    whose it is. Names, links and tags are untrusted text."""
    data = json.loads(text)
    if not isinstance(data, list) or not data:
        raise ValueError("expected a JSON list of pools")
    pools, owners = [], {}
    invalid = 0
    for p in data:
        if not isinstance(p, dict) or not isinstance(p.get("id"), int) or not str(p.get("name") or "").strip():
            raise ValueError("a pool without an id or a name")
        name = untrusted.plain(str(p["name"])).strip()[:100]
        tags = [str(x) for x in p.get("tags") or [] if isinstance(x, str) and x.strip()][:50]
        addrs = []
        for a in p.get("addresses") or []:
            a = str(a).strip()
            if not addresses.validate(a, "btc")[0]:
                invalid += 1
                continue
            addrs.append(a)
            owners.setdefault(a.lower(), set()).add(name)
        pools.append({"id": p["id"], "name": name, "link": str(p.get("link") or "")[:300],
                      "tags": tags, "addresses": addrs})
    shared = {a for a, names in owners.items() if len(names) > 1}
    rows = [{**_row(src, a, today), "name": f"{p['name']} mining pool"}
            for p in pools for a in p["addresses"] if a.lower() not in shared]
    parts = [f"{len(pools)} pools"]
    if shared:
        parts.append(f"skipped {len(shared)} addresses listed under two pools")
    if invalid:
        parts.append(f"skipped {invalid} that are not valid Bitcoin addresses")
    return rows, "; ".join(parts), pools


def _fetch_pools(src: dict, today: str, timeout: int) -> tuple:
    """mempool's pool list → (rows, note, error, None, None, pools); a failure keeps the previous copy."""
    try:
        resp = requests.get(src["url"], timeout=timeout)
        resp.raise_for_status()
        rows, note, pools = _pools_rows(resp.text, src, today)
    except (requests.RequestException, ValueError) as e:
        return [], "", f"{e}"
    return rows, note, None, None, None, pools


FETCHERS = {"ofac-tickers": _fetch_ofac, "tagpacks": _fetch_tagpacks,
            "eth-labels-csv": _fetch_ethlabels, "wallet-attribution-csv": _fetch_wa,
            "ransomwhere-json": _fetch_ransomwhere, "mempool-pools-json": _fetch_pools}
# fetchers whose sources mix Etherscan-derived rows with others
ETHERSCAN_MIXED = {"tagpacks", "wallet-attribution-csv"}


def _kept(src: dict) -> str:
    """What a failed or empty download leaves in place for this source."""
    return _kept_dataset(src["dataset"])


def _kept_dataset(dataset: str) -> str:
    """What a failed or empty download leaves in place for this dataset."""
    try:
        prev = bulk.datasets().get(dataset)
    except sqlite3.Error:
        prev = None
    if prev and prev.get("count"):
        return (f"kept the previous copy ({prev['count']} addresses, "
                f"imported {prev.get('imported_at') or 'on an unknown date'})")
    return "no previous copy to keep"


def update(timeout: int = 30, etherscan_derived: bool = False) -> List[tuple]:
    """Fetch every source and store each as its own dataset in the labels database.

    Returns a list of (source_name, count, error, note) tuples for reporting.
    On success the note gives the licence, then what was skipped and why. A
    failed or empty download stores nothing: the error says so and what
    previous copy stays in use.

    Etherscan-derived lists and rows (decision 15) are left out unless
    `etherscan_derived` is set; a list left out has count None, and a copy
    stored earlier is removed so it no longer answers lookups.
    """
    migrate()
    today = dt.date.today().isoformat()
    results = []
    rematch = False
    for src in SOURCES:
        note, facts, ents, pools = "", None, None, None
        if src.get("etherscan_derived") and not etherscan_derived:
            try:
                gone = bulk.drop_dataset(src["dataset"])
            except sqlite3.Error:
                gone = 0
            results.append((src["name"], None, None, f"not downloaded: {ETHERSCAN_OPT_IN}"
                            + (f"; removed the copy stored earlier ({gone} addresses)"
                               if gone else "")))
            continue
        if src["format"] in FETCHERS:
            extra = {"etherscan": etherscan_derived} if src["format"] in ETHERSCAN_MIXED else {}
            got = FETCHERS[src["format"]](src, today, timeout, **extra)
            # a fetcher may return a 4th item: the dataset's stablecoin freeze facts,
            # and a 5th: its entities (add-entity-model decision 2)
            fresh, note, err = got[:3]
            facts = got[3] if len(got) > 3 else None
            ents = got[4] if len(got) > 4 else None
            pools = got[5] if len(got) > 5 else None
            if err:
                results.append((src["name"], 0, f"{err}; {_kept(src)}", ""))
                continue
        else:
            try:
                resp = requests.get(src["url"], timeout=timeout)
                resp.raise_for_status()
                if src["format"] == "json-list":
                    raw = [str(a) for a in resp.json()]
                else:
                    raw = resp.text.splitlines()
            except (requests.RequestException, ValueError) as e:
                results.append((src["name"], 0, f"{e}; {_kept(src)}", ""))
                continue
            listed = [a for a in dict.fromkeys(line.strip().lower() for line in raw) if a]
            fresh = [_row(src, a, today) for a in listed if _valid(a)]
            if len(listed) > len(fresh):
                note = f"skipped {len(listed) - len(fresh)} that are not valid addresses"
        if not fresh:
            results.append((src["name"], 0, f"the list came back empty; {_kept(src)}", note))
            continue
        # the list replaces its previous copy: an address taken off it (a false
        # positive corrected) loses the label here too
        try:
            n = bulk.replace_dataset(_dataset_meta(src, today), fresh, facts, ents, pools=pools)
        except sqlite3.Error as e:
            results.append((src["name"], 0, f"could not store the list: {e}; {_kept(src)}", note))
            continue
        results.append((src["name"], n, None,
                        f"licence: {src['licence']}" + (f"; {note}" if note else "")
                        + (f"; {src['upstream_note']}" if src.get("upstream_note") else "")))
        if src["dataset"] in ("graphsense-tagpacks", WA_DATASET):
            rematch = True
    global LAST_MATCH
    LAST_MATCH = None
    if rematch:
        try:
            LAST_MATCH = rematch_entity_names()
        except sqlite3.Error:
            pass
    return results


# ---------------------------------------------------------------- entities
# add-entity-model: GraphSense actors stored by update-labels, plus curated
# records shipped in entities.json (ids `cr:…`), which may be the same as a
# GraphSense actor under an older id (`same_as`).
_ENTITIES: Dict[str, dict] = {}


def curated_entities() -> Dict[str, dict]:
    """The shipped entity records, id → record; loaded once."""
    if not _ENTITIES:
        try:
            data = json.loads((_HERE / "entities.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        for k, v in data.items():
            if isinstance(v, dict) and str(k).startswith("cr:"):
                _ENTITIES[k] = {"id": k, "name": str(v.get("name") or k),
                                "categories": [str(x) for x in v.get("categories") or []],
                                "jurisdictions": [str(x) for x in v.get("jurisdictions") or []],
                                "website": str(v.get("website") or ""), "aliases": [],
                                "same_as": [str(x) for x in v.get("same_as") or []],
                                "source": str(v.get("source") or ""),
                                "risk": str(v.get("risk") or ""),
                                "risk_source": str(v.get("risk_source") or ""),
                                # add-custodial-mixers: the catalogue block of a custodial mixer
                                "mixer": dict(v["mixer"]) if isinstance(v.get("mixer"), dict) else None,
                                "lastmod": str(v.get("added") or ""), "dataset": "curated",
                                "schema": "Organization", "topics": [], "sanctions": []}
    return _ENTITIES


def _curated_for(entity_id: str) -> Optional[dict]:
    cur = curated_entities()
    if entity_id in cur:
        return cur[entity_id]
    return next((e for e in cur.values() if entity_id in e["same_as"]), None)


def entity(entity_id: str) -> Optional[dict]:
    """The entity record for an id: a curated record (also when the id is one of
    its `same_as` GraphSense ids), else the stored GraphSense actor, found by id
    or by one of its alias ids. None when no record exists."""
    entity_id = (entity_id or "").strip()
    if not entity_id:
        return None
    hit = _curated_for(entity_id)
    if hit:
        return dict(hit)
    rec = bulk.stored_entity(entity_id)
    if rec is None:
        ids = bulk.entity_ids_for(bulk.normalise(entity_id))
        if len(ids) == 1:
            hit = _curated_for(ids[0])
            if hit:
                return dict(hit)
            rec = bulk.stored_entity(ids[0])
    if rec is None:
        return None
    rec["same_as"] = []
    return rec


def _curated_forms() -> Dict[str, set]:
    """Normalised forms each curated entity is matched by (decision 4)."""
    out = {}
    for e in curated_entities().values():
        forms = {bulk.normalise(e["id"].split(":", 1)[1]), bulk.normalise(e["name"])}
        forms |= {bulk.normalise(x) for x in e["same_as"]}
        if e["website"]:
            forms |= {bulk.host(e["website"]) or e["website"], bulk.normalise(e["website"])}
        out[e["id"]] = {f for f in forms if f}
    return out


def match_entity_name(name: str) -> Optional[str]:
    """The one entity a free-text name names (decision 4): equal, after
    normalisation, to an entity's name, id, alias or website host; a host-like
    name also by its host. A name with a parenthesis ("OKX (OKEx)") is also
    matched part by part: the text outside and each part inside. None when no
    entity or several do."""
    parts = [name] + ([re.sub(r"\(.*?\)", " ", name)] + re.findall(r"\((.*?)\)", name)
                      if "(" in name else [])
    forms = set()
    for p in parts:
        forms.add(bulk.normalise(p))
        h = bulk.host(p) if "." in p else ""
        if h:
            forms |= {h, bulk.normalise(h)}
    forms.discard("")
    ids = set()
    for f in forms:
        ids.update(bulk.entity_ids_for(f))
    ids.update(k for k, fs in _curated_forms().items() if fs & forms)
    found = {rec["id"] for rec in (entity(i) for i in ids) if rec}
    return found.pop() if len(found) == 1 else None


# what the last `update()` matched: (matched rows, unmatched rows, top unmatched names)
LAST_MATCH: Optional[tuple] = None
WA_DATASET = "wallet-attribution"


def rematch_entity_names() -> tuple:
    """Match every stored wallet-attribution entity name again (decision 4) and
    record the result on the rows. Returns (matched rows, unmatched rows,
    [(name, rows)] of the most common unmatched names)."""
    counts = bulk.entity_names(WA_DATASET)
    found = {n: match_entity_name(n) for n in counts}
    bulk.set_entity_matches(WA_DATASET, found)
    matched = sum(counts[n] for n, i in found.items() if i)
    missed = sorted(((n, counts[n]) for n, i in found.items() if not i), key=lambda kv: (-kv[1], kv[0]))
    return matched, sum(n for _, n in missed), missed[:5]


def entities_summary() -> str:
    """The `update-labels` line about entities and wallet-attribution names."""
    n_cur = len(curated_entities())
    if _yaml() is None and not bulk.entity_count():
        text = (f"entities: GraphSense actors not read (install the [labels] extra: "
                f"pip install -e \".[labels]\"); {n_cur} curated")
    else:
        n_os = bulk.entity_count(bulk.OS_ENTITY_DATASET)
        text = (f"entities: {bulk.entity_count() - n_os} from GraphSense, "
                + (f"{n_os} sanctions-list holders from OpenSanctions, " if n_os else "")
                + f"{n_cur} curated")
    if LAST_MATCH is not None and (LAST_MATCH[0] or LAST_MATCH[1]):
        matched, missed, top = LAST_MATCH
        text += f"; wallet-attribution names: {matched} matched, {missed} not matched"
        if top:
            text += " (top unmatched: " + ", ".join(f"{n} {c}" for n, c in top) + ")"
    return text


def count() -> int:
    """Total number of labelled addresses: curated plus imported."""
    _load()
    return len(_KNOWN) + bulk.imported_count()


# Risk weight per label type (0-100)
RISK = {
    "sanctioned": 100,
    "mixer": 90,
    "scam": 85,
    "bridge": 40,
    "exchange": 20,
    "dex": 0,
    "service": 0,
    "unknown": 0,
}

TYPE_ICON = {
    "sanctioned": "\U0001F534",  # red
    "mixer": "\U0001F7E3",       # purple
    "scam": "\U0001F534",
    "bridge": "\U0001F309",      # bridge
    "exchange": "\U0001F7E2",    # green
    "dex": "\U0001F504",         # swap arrows
    "service": "\U0001F537",     # blue diamond
    "unknown": "⚪",         # white
}


DISPUTED = "disputed"


def disputed_info(entry) -> Optional[dict]:
    """A curated entry's `disputed` mark (design.md decision 14), normalised to
    {reason, issue, since}; None when the entry is not disputed. known.json may
    say `"disputed": true`, a reason string, or an object with those keys."""
    d = entry.get("disputed") if isinstance(entry, dict) else None
    if not d:
        return None
    if isinstance(d, str):
        d = {"reason": d}
    elif not isinstance(d, dict):
        d = {}
    return {k: str(d.get(k) or "").strip() for k in ("reason", "issue", "since")}


def as_disputed(hit: Optional[dict]) -> Optional[dict]:
    """A disputed label as shown until it is reviewed: the name says so, the type
    is `unknown` (so it sets no risk and no trace decision) and the recorded type
    is kept as `claimed_type`. Undisputed entries come back unchanged."""
    info = disputed_info(hit)
    if not info:
        return hit
    out = dict(hit)
    out.update(disputed=info, claimed_type=hit.get("type") or "unknown", type="unknown",
               name=f"{hit.get('name', '')} ({DISPUTED})")
    return out


def describe_dispute(info: dict) -> str:
    """'disputed since 2026-11-19 (issue #12): reason' — plain text; the caller escapes."""
    text = DISPUTED
    if info.get("since"):
        text += f" since {info['since']}"
    if info.get("issue"):
        text += f" (issue {info['issue']})"
    if info.get("reason"):
        text += f": {info['reason']}"
    return text


def known_entry(address: str) -> Optional[dict]:
    """The curated known.json entry for an address, as recorded (not disputed-adjusted)."""
    _load()
    address = addresses.label_key(address)          # TON spellings, XRP X-addresses
    return _KNOWN.get(address.lower())


def attribution(address: str) -> Optional[dict]:
    """The label for an exact address match, in the order of design.md decision 2:
    known.json → official lists → self-published sets (imported, then OKX's
    signed addresses) → other imported attribution by strength. Heuristic rows
    and imported labels the user hid locally are never chosen; partial matches
    and explorer tags are not considered. A disputed curated entry is still
    shown, marked, with type `unknown` (decision 14)."""
    _load()
    address = addresses.label_key(address)          # TON spellings, XRP X-addresses
    hit = _KNOWN.get(address.lower())
    if hit:
        out = dict(as_disputed(hit))
        # a disputed claim names no entity until it is reviewed (add-entity-model decision 3)
        out["entity"] = None if out.get("disputed") else entity_ref(hit.get("entity"), "curated")
        return out
    imported = bulk.lookup_imported(address)
    if imported:
        imported["entity"] = entity_ref(imported.get("actor"), imported.get("entity_how"))
    if imported and bulk.tier(imported) < bulk.OTHER_TIER:
        return imported
    found = bulk.lookup(address)
    if found:
        found["entity"] = entity_ref(found.get("set_entity"), "set")
        return found
    return imported


def entity_ref(entity_id, how) -> Optional[dict]:
    """{id, name, how} for an id named by a label's source (add-entity-model
    decision 3), or None. A curated `same_as` or a GraphSense alias id gives the
    record's own id; an id with no record keeps itself as the name, `missing`."""
    entity_id = str(entity_id or "").strip()
    if not entity_id or not how:
        return None
    rec = entity(entity_id)
    if rec is None:
        return {"id": entity_id, "name": entity_id, "how": how, "missing": True}
    return {"id": rec["id"], "name": rec["name"], "how": how}


def with_sanctions(address: str, hit: Optional[dict]) -> Optional[dict]:
    """The label with `sanctioned_by` (every current official list that has the
    address) and `sanctioned_as` (the listed party), or [] and "" when the label
    is not `sanctioned` (add-opensanctions decision 6)."""
    if not hit:
        return hit
    # a current official row names its lists whatever label is shown: a curated
    # entry of another type does not hide a sanctions listing (add-risk-engine decision 4)
    by = bulk.sanctioned_by(address)
    if by or hit.get("type") == "sanctioned":
        as_ = bulk.sanctioned_holder(address) or hit.get("sanctioned_as") or ""
    else:
        as_ = ""
    out = dict(hit, sanctioned_by=by, sanctioned_as=as_)
    ent = out.get("entity")
    rec = (_curated_for(ent["id"]) if isinstance(ent, dict) and ent.get("id") and not ent.get("missing")
           else None)
    out["risk_categories"] = risk.categories(address, out, rec)
    return out


def sanctions_line(hit: Optional[dict]) -> str:
    """'Sanctioned: OFAC SDN, UK FCDO — Garantex', or '' (plain text; the caller escapes)."""
    if not hit or (hit.get("type") != "sanctioned" and not hit.get("sanctioned_by")):
        return ""
    lists = ", ".join(s["list"] for s in hit.get("sanctioned_by") or [])
    if not lists and not hit.get("sanctioned_as"):
        return ""
    return "Sanctioned: " + (lists or "listed") + (f" — {hit['sanctioned_as']}"
                                                   if hit.get("sanctioned_as") else "")


def lookup(address: str) -> Optional[dict]:
    """The one label shown for an address: an exact attribution, else a partial
    (truncated) match from partial.json, else a cached explorer tag."""
    _load()
    address = addresses.label_key(address)          # TON spellings, XRP X-addresses
    if len(chainabuse.SEEN) < 100_000:               # trace text lists stored reports of shown addresses
        chainabuse.SEEN.add(address)
    found = attribution(address)
    if found:
        return with_sanctions(address, found)
    found = _match_partial(address)
    if not found and (len(address) == 48 or ":" in address):
        found = tonapi.lookup(address)              # cached explorer tag, no network here
    elif not found and len(address) == 34 and address.startswith("T"):
        found = tronscan.lookup(address)
    if not found:
        # stored Chainabuse reports from a trusted contributor, only when no other
        # source labels the address (add-chainabuse-reports decision 5); no network
        found = chainabuse.label(address)
    # partial matches and explorer tags name no entity (add-entity-model decision 3)
    return with_sanctions(address, dict(found, entity=None)) if found else found


def enrich(addrs, chain: str) -> None:
    """Fetch explorer tags the curated set lacks (TON: tonapi, Tron: Tronscan). Network, cached."""
    _load()

    def labelled(a: str) -> bool:
        return attribution(a) is not None

    if chain == "ton":
        tonapi.enrich(a for a in addrs if a and not labelled(addresses.ton_friendly(a) or a))
    elif chain == "tron":
        tronscan.enrich(a for a in addrs if a and not labelled(a))


def is_deposit(address: str) -> bool:
    """A per-customer deposit address rather than one of the service's own wallets."""
    hit = lookup(address)
    return bool(hit and hit.get("role") == "deposit")


def company(label: str, address: Optional[str] = None) -> str:
    """The company to contact about an address: its entity's name when the shown
    label's source names one with a record (add-entity-model decision 6), else
    the name read from the label text — 'Binance 14 (hot wallet)' -> 'Binance'.
    Victims need the company, not our label."""
    if address:
        hit = lookup(address)
        ent = (hit or {}).get("entity")
        if ent and not ent.get("missing") and ent.get("name"):
            return ent["name"]
    name = re.sub(r"\(.*?\)", "", label)          # drop parentheticals
    name = name.split(" deposit")[0].split(":")[0]
    name = re.split(r"\s+(?:reserve|hot|cold)\s+wallet\b", name)[0]   # 'OKX reserve wallet'
    name = re.sub(r"\s+\d+\s*$", "", name.strip())  # drop trailing wallet numbers
    return name.strip() or label


def sanctioned_by_of(address: str) -> List[dict]:
    """The lists that sanction an address's shown label; [] when it is not sanctioned."""
    return (lookup(address) or {}).get("sanctioned_by") or [] if address else []


def entity_of(address: str) -> Optional[dict]:
    """{id, name} of the entity named by an address's shown label, or None
    (add-entity-model decision 8: graph nodes and counterparty groups)."""
    ent = (lookup(address) or {}).get("entity") if address else None
    return {"id": ent["id"], "name": ent["name"]} if ent else None


def label_of(address: str) -> str:
    hit = lookup(address)
    return hit["name"] if hit else ""


def type_of(address: str) -> str:
    hit = lookup(address)
    return hit["type"] if hit else "unknown"


def risk_categories(address: str, hit: Optional[dict] = None) -> List[dict]:
    """The address's risk categories (spec risk-scoring): official rows, whatever
    label is shown, and the shown label `hit` (looked up when not given)."""
    if not address:
        return []
    if hit is None:
        hit = lookup(address)
    # a looked-up label already carries its categories, computed with its curated
    # entity record (high-risk-exchange, mixer); recomputing without it lost them
    if hit and hit.get("risk_categories") is not None:
        return hit["risk_categories"]
    return risk.categories(address, hit)


def risk_score(address: str) -> int:
    """The maximum of the shown type's weight and the address's risk categories
    (spec risk-scoring): an official sanctions row counts even with no label shown."""
    hit = lookup(address)
    cats = (hit or {}).get("risk_categories")
    if cats is None:
        cats = risk.categories(address, hit)
    return risk.score(RISK.get(hit["type"] if hit else "unknown", 0), cats)


def icon(address: str) -> str:
    return TYPE_ICON.get(type_of(address), TYPE_ICON["unknown"])
