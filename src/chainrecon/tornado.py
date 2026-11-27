"""Tornado Cash deposit↔withdrawal linking (add-tornado-linking, phase-4 item 4.13).

Tornado Cash pools break the on-chain link between a deposit and a withdrawal.
Users often leak it anyway; the methods here name such leaks (Tutela, arXiv
2201.06811v1 §6; UZH, arXiv 2510.09433v1 §IV). A link is a probability about a
person's privacy, so every result is a `heuristic` lead with its method and
confidence, never a label (design.md decisions 4 and 9).

Pool events come from Etherscan `getLogs` into a local table (`tornado sync`);
everything else reads that table only.
"""
from typing import Dict, List, Optional

# keccak256 of the event signatures, as the pools emit them (checked 2026-11-25)
DEPOSIT_TOPIC = "0xa945e51eec50ab98c161376f0db4cf2aeba3ec92755fe2fcd388bdbbb80ff196"      # Deposit(bytes32,uint32,uint256)
WITHDRAWAL_TOPIC = "0xe9e508bad6d4c3227e881ca19068f099da81b5164dd6d62b2eaf1e8bc6c34931"   # Withdrawal(address,bytes32,address,uint256)

# EIP-1559 (London) on Ethereum: after it the gas price Etherscan logs is the
# effective price (base fee + tip), not a price the user chose (decision 4)
LONDON_BLOCK = 12_965_000

WEI = 10 ** 18

# The ETH pools on Ethereum (decision 1). first_block = the pool's first event,
# read from getLogs on 2026-11-25; denomination checked with denomination() on
# 2026-11-27. Each address also has a known.json label of type mixer.
POOLS: List[Dict] = [
    {"chain": "eth", "address": "0x12d66f87a04a9e220743712ce6d9bb1b5616b8fc", "name": "0.1 ETH",
     "asset": "ETH", "denomination": WEI // 10, "first_block": 9_117_019},
    {"chain": "eth", "address": "0x47ce0c6ed5b0ce3d3a51fdb1c52dc66a7c3c2936", "name": "1 ETH",
     "asset": "ETH", "denomination": WEI, "first_block": 9_117_802},
    {"chain": "eth", "address": "0x910cbd523d972eb0a6f4cae4618ad62622b39dbf", "name": "10 ETH",
     "asset": "ETH", "denomination": 10 * WEI, "first_block": 9_118_009},
    {"chain": "eth", "address": "0xa160cdab225685da1d56aa342ad8841c3b53f291", "name": "100 ETH",
     "asset": "ETH", "denomination": 100 * WEI, "first_block": 9_162_622},
]

# Contracts users call to deposit into and withdraw from the pools; a
# transaction's sender is read from their txlist (decision 2)
ROUTERS: List[Dict] = [
    {"chain": "eth", "address": "0xd90e2f925da726b50c4ed8d0fb90ad053324f31b", "name": "router"},
    {"chain": "eth", "address": "0x722122df12d4e14e13ac3b6895a86e84145b6967", "name": "proxy"},
]


def pool(address: str, chain: str = "eth") -> Optional[Dict]:
    """The catalogue pool at ADDRESS, or None."""
    a = (address or "").lower()
    return next((dict(p) for p in POOLS if p["chain"] == chain and p["address"] == a), None)


def is_router(address: str, chain: str = "eth") -> bool:
    a = (address or "").lower()
    return any(r["chain"] == chain and r["address"] == a for r in ROUTERS)
