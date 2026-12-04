"""Address validation — checksums, not guesses.

Every address format in use carries a checksum precisely so that a mistyped or
corrupted address can be rejected rather than acted upon. A forensics tool has
no excuse for skipping that check: a single wrong character turns a claim about
one wallet into a claim about a different, usually non-existent one.

This validates without any network access or third-party library, so it works
on user input, on label files, and in tests.
"""
import hashlib
from typing import Optional, Tuple

from chainrecon import config

BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"
B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


# ---------------------------------------------------------------- bech32

def _bech32_polymod(values) -> int:
    gen = [0x3b6a57b2, 0x26508e6d, 0x1ea119fa, 0x3d4233dd, 0x2a1462b3]
    chk = 1
    for v in values:
        top = chk >> 25
        chk = (chk & 0x1ffffff) << 5 ^ v
        for i in range(5):
            chk ^= gen[i] if ((top >> i) & 1) else 0
    return chk


def _hrp_expand(hrp: str):
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def check_bech32(addr: str, expected_hrp: str = "bc") -> Tuple[bool, str]:
    """Validate a bech32 / bech32m address (BIP-173 / BIP-350)."""
    if addr.lower() != addr and addr.upper() != addr:
        return False, "mixed case is not allowed in bech32"
    a = addr.lower()
    pos = a.rfind("1")
    if pos < 1 or pos + 7 > len(a) or len(a) > 90:
        return False, "malformed: bad separator position or length"
    hrp, data = a[:pos], a[pos + 1:]
    if expected_hrp and hrp != expected_hrp:
        return False, f"wrong network prefix '{hrp}' (expected '{expected_hrp}')"
    if any(c not in BECH32_CHARSET for c in data):
        return False, "contains characters not in the bech32 alphabet"
    const = _bech32_polymod(_hrp_expand(hrp) + [BECH32_CHARSET.find(c) for c in data])
    if const == 1:
        return True, "bech32 checksum valid"
    if const == 0x2bc830a3:
        return True, "bech32m checksum valid"
    return False, "checksum does not match — the address is mistyped or invented"


def bech32_encode(hrp: str, data: bytes) -> str:
    """Plain bech32 (BIP-173) of raw bytes, e.g. an EVM account's Cosmos spelling
    (XRPL EVM: `ethm1…`, add-xrpl-evm-axelar 3.1)."""
    acc, bits, five = 0, 0, []
    for b in data:
        acc, bits = (acc << 8) | b, bits + 8
        while bits >= 5:
            bits -= 5
            five.append((acc >> bits) & 31)
    if bits:
        five.append((acc << (5 - bits)) & 31)
    pm = _bech32_polymod(_hrp_expand(hrp) + five + [0] * 6) ^ 1
    return hrp + "1" + "".join(BECH32_CHARSET[x] for x in five + [(pm >> 5 * (5 - i)) & 31 for i in range(6)])


def cosmos_address(evm_address: str, hrp: str = "ethm") -> str:
    """The same key's address on an EVM chain's Cosmos side."""
    return bech32_encode(hrp, bytes.fromhex(evm_address.lower().removeprefix("0x")))


def bech32_decode(addr: str) -> Optional[Tuple[str, bytes]]:
    """(hrp, raw bytes) of a plain bech32 address with a valid checksum, else None
    (a Cosmos account `osmo1…`, `ethm1…`; add-xrpl-evm-cosmos-side)."""
    if not isinstance(addr, str) or not 8 <= len(addr) <= 90:
        return None
    if addr.lower() != addr and addr.upper() != addr:
        return None
    a = addr.lower()
    pos = a.rfind("1")
    if pos < 1 or pos + 7 > len(a):
        return None
    hrp, data = a[:pos], a[pos + 1:]
    if any(not 33 <= ord(c) <= 126 for c in hrp) or any(c not in BECH32_CHARSET for c in data):
        return None
    five = [BECH32_CHARSET.find(c) for c in data]
    if _bech32_polymod(_hrp_expand(hrp) + five) != 1:
        return None
    raw = _convertbits(five[:-6], 5, 8, pad=False)
    return None if raw is None else (hrp, bytes(raw))


def evm_from_cosmos(addr: str, hrp: str = "ethm") -> Optional[str]:
    """The 0x spelling of a 20-byte Cosmos account with prefix `hrp`, else None."""
    got = bech32_decode(addr)
    if not got or got[0] != hrp or len(got[1]) != 20:
        return None
    return "0x" + got[1].hex()


# ---------------------------------------------------------------- base58check

def _b58_decode(s: str) -> Optional[bytes]:
    n = 0
    for ch in s:
        idx = B58_ALPHABET.find(ch)
        if idx < 0:
            return None
        n = n * 58 + idx
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n else b""
    pad = len(s) - len(s.lstrip("1"))
    return b"\x00" * pad + raw


def check_base58check(addr: str, expect_prefix: Optional[bytes] = None) -> Tuple[bool, str]:
    """Validate a base58check address (legacy Bitcoin, Tron)."""
    raw = _b58_decode(addr)
    if raw is None:
        return False, "contains characters not in the base58 alphabet"
    if len(raw) < 5:
        return False, "too short to contain a checksum"
    payload, checksum = raw[:-4], raw[-4:]
    if hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] != checksum:
        return False, "checksum does not match — the address is mistyped or invented"
    if expect_prefix and not payload.startswith(expect_prefix):
        return False, f"unexpected version byte {payload[:1].hex()}"
    return True, "base58check checksum valid"


def _versioned(addr: str, versions: dict, name: str) -> Tuple[bool, str]:
    """base58check plus the chain's version byte — a Bitcoin '3…' address passes the
    checksum too, so the version is what tells the chains apart."""
    ok, why = check_base58check(addr)
    if not ok:
        return ok, why
    v = _b58_decode(addr)[0]
    if v not in versions:
        return False, f"version byte {v:#04x} is not a {name} address"
    return True, "base58check checksum valid"


# ---------------------------------------------------------------- Bitcoin Cash
# CashAddr (BCH spec cashaddr.md): "bitcoincash:" + base32 (bech32 alphabet) of a
# version byte and the hash, then a 40-bit BCH-code checksum over the prefix too.
# Version 0x00 is P2PKH ("q…"), 0x08 P2SH ("p…"), both with a 20-byte hash. A
# legacy "1…"/"3…" address is the same hash in base58check; every spelling is
# turned into the lowercase prefixed CashAddr, the one form ChainRecon keeps.
CASHADDR_PREFIX = "bitcoincash"
_CASH_GEN = (0x98f2bc8e61, 0x79b76d99e2, 0xf33e5fb3c4, 0xae2eabe2a8, 0x1e4f43e470)


def _cash_polymod(values) -> int:
    c = 1
    for d in values:
        c0 = c >> 35
        c = ((c & 0x07ffffffff) << 5) ^ d
        for i in range(5):
            if (c0 >> i) & 1:
                c ^= _CASH_GEN[i]
    return c ^ 1


def _convertbits(data, frombits: int, tobits: int, pad: bool = True):
    acc = bits = 0
    out = []
    maxv = (1 << tobits) - 1
    for v in data:
        acc = (acc << frombits) | v
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            out.append((acc >> bits) & maxv)
    if pad and bits:
        out.append((acc << (tobits - bits)) & maxv)
    elif not pad and (bits >= frombits or ((acc << (tobits - bits)) & maxv)):
        return None
    return out


def cashaddr_encode(kind: str, h: bytes) -> str:
    """CashAddr of a 20-byte hash; kind "p2pkh" or "p2sh"."""
    payload = _convertbits(bytes([0x00 if kind == "p2pkh" else 0x08]) + h, 8, 5)
    pre = [ord(c) & 31 for c in CASHADDR_PREFIX] + [0]
    mod = _cash_polymod(pre + payload + [0] * 8)
    checksum = [(mod >> 5 * (7 - i)) & 31 for i in range(8)]
    return CASHADDR_PREFIX + ":" + "".join(BECH32_CHARSET[d] for d in payload + checksum)


def cashaddr_decode(address: str) -> Optional[Tuple[str, bytes]]:
    """(kind, 20-byte hash) of a main-net CashAddr with or without its prefix, or None."""
    a = (address or "").strip()
    if a.lower() != a and a.upper() != a:
        return None
    a = a.lower()
    pre, _, body = a.rpartition(":")
    if pre and pre != CASHADDR_PREFIX:
        return None
    if len(body) != 42 or any(c not in BECH32_CHARSET for c in body):
        return None
    data = [BECH32_CHARSET.find(c) for c in body]
    if _cash_polymod([ord(c) & 31 for c in CASHADDR_PREFIX] + [0] + data) != 0:
        return None
    raw = _convertbits(data[:-8], 5, 8, pad=False)
    if raw is None or len(raw) != 21 or raw[0] not in (0x00, 0x08):
        return None
    return ("p2pkh" if raw[0] == 0x00 else "p2sh"), bytes(raw[1:])


def bch_cashaddr(address: str) -> Optional[str]:
    """The prefixed lowercase CashAddr for any Bitcoin Cash spelling, or None."""
    a = (address or "").strip()
    d = cashaddr_decode(a)
    if d:
        return cashaddr_encode(*d)
    if a.startswith(("1", "3")) and check_base58check(a)[0]:
        raw = _b58_decode(a)[:-4]
        if len(raw) == 21 and raw[0] in (0x00, 0x05):
            return cashaddr_encode("p2pkh" if raw[0] == 0x00 else "p2sh", raw[1:])
    return None


def looks_like_cashaddr(address: str) -> bool:
    """A "bitcoincash:" address, or a bare 42-character q…/p… payload."""
    a = (address or "").strip().lower()
    return a.startswith(CASHADDR_PREFIX + ":") or (len(a) == 42 and a[:1] in "qp"
                                                  and all(c in BECH32_CHARSET for c in a))


# ---------------------------------------------------------------- per chain

# Keccak-256 (the pre-standard SHA-3 Ethereum uses; hashlib's sha3_256 pads
# differently). Pure Python, about 0.3 ms per address: used to verify EIP-55
# capitalisation where a copying error must be caught (the hacks catalogue's
# address lists), not on every address a user types.
_KECCAK_RC = [
    0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B,
    0x0000000080000001, 0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088,
    0x0000000080008009, 0x000000008000000A, 0x000000008000808B, 0x800000000000008B, 0x8000000000008089,
    0x8000000000008003, 0x8000000000008002, 0x8000000000000080, 0x000000000000800A, 0x800000008000000A,
    0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
_KECCAK_ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
_M64 = (1 << 64) - 1


def _rol(x: int, n: int) -> int:
    return ((x << n) | (x >> (64 - n))) & _M64 if n else x


def keccak256(data: bytes) -> bytes:
    rate = 136
    p = bytearray(data) + b"\x01"
    while len(p) % rate:
        p += b"\x00"
    p[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for i in range(0, len(p), rate):
        for j in range(rate // 8):
            A[j % 5][j // 5] ^= int.from_bytes(p[i + 8 * j:i + 8 * j + 8], "little")
        for rc in _KECCAK_RC:
            C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
            D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
            A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
            B = [[0] * 5 for _ in range(5)]
            for x in range(5):
                for y in range(5):
                    B[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], _KECCAK_ROT[x][y])
            A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
            A[0][0] ^= rc
    return b"".join(A[j % 5][j // 5].to_bytes(8, "little") for j in range(4))


def eip55(address: str) -> str:
    """The EIP-55 checksummed spelling of a 0x address."""
    body = address[2:].lower()
    h = keccak256(body.encode()).hex()
    return "0x" + "".join(c.upper() if c.isalpha() and int(h[i], 16) >= 8 else c for i, c in enumerate(body))


def check_eip55(address: str) -> Tuple[bool, str]:
    """A mixed-case 0x address must match its EIP-55 spelling; one-case ones carry no checksum."""
    body = address[2:]
    if body == body.lower() or body == body.upper():
        return True, "no checksum in this spelling"
    if eip55(address) == address:
        return True, "EIP-55 checksum valid"
    return False, "EIP-55 capitalisation does not match — the address is mistyped"


def validate(address: str, chain: str) -> Tuple[bool, str]:
    """Is this a well-formed address for this chain? Checks the checksum where one exists."""
    a = (address or "").strip()
    if not a:
        return False, "empty address"

    if chain in config.CHAINS:
        if not a.startswith("0x") or len(a) != 42:
            return False, "EVM addresses are 0x followed by 40 hex characters"
        if any(c not in "0123456789abcdefABCDEF" for c in a[2:]):
            return False, "contains non-hexadecimal characters"
        # EIP-55 mixed-case addresses carry a checksum; all-one-case ones don't
        body = a[2:]
        if body != body.lower() and body != body.upper():
            return (True, "valid hex (EIP-55 capitalisation present but unverified)")
        return True, "valid hex address (no checksum in this format)"

    if chain == "btc":
        if a.startswith(("bc1", "tb1")):
            return check_bech32(a, "bc" if a.startswith("bc1") else "tb")
        if a.startswith(("1", "3")):
            return check_base58check(a)
        return False, "not a recognised Bitcoin address format"

    if chain == "ltc":
        if a.lower().startswith("ltc1"):
            return check_bech32(a, "ltc")
        if a.startswith(("L", "M", "3")):
            return _versioned(a, {0x30: "L", 0x32: "M", 0x05: "3"}, "Litecoin")
        return False, "not a recognised Litecoin address format (L…, M…, 3… or ltc1…)"

    if chain == "doge":
        if a.startswith(("D", "A", "9")):
            return _versioned(a, {0x1E: "D", 0x16: "A/9"}, "Dogecoin")
        return False, "not a recognised Dogecoin address format (D…, A… or 9…)"

    if chain == "bch":
        if looks_like_cashaddr(a):
            return (True, "CashAddr checksum valid") if cashaddr_decode(a) else \
                (False, "not a valid CashAddr — bad checksum, prefix or length")
        if a.startswith(("1", "3")):
            ok, why = _versioned(a, {0x00: "1", 0x05: "3"}, "Bitcoin Cash")
            return (True, f"legacy address, read as {bch_cashaddr(a)}") if ok else (ok, why)
        return False, "not a recognised Bitcoin Cash address format (bitcoincash:q…/p…, 1… or 3…)"

    if chain == "tron":
        if not a.startswith("T") or len(a) != 34:
            return False, "Tron addresses start with T and are 34 characters"
        return check_base58check(a, b"\x41")

    if chain == "sol":
        if not (32 <= len(a) <= 44):
            return False, "Solana addresses are 32–44 base58 characters"
        raw = _b58_decode(a)
        if raw is None:
            return False, "contains characters not in the base58 alphabet"
        if len(raw) != 32:
            return False, "does not decode to a 32-byte public key"
        return True, "valid 32-byte key (Solana addresses carry no checksum)"

    if chain == "ton":
        if ":" in a:
            return (True, "valid raw TON address (the raw form carries no checksum)") \
                if ton_parse(a) else (False, "raw TON addresses are workchain:64 hex characters")
        if len(a) != 48:
            return False, "TON addresses are 48 characters (EQ…/UQ…) or workchain:hex"
        return (True, "TON checksum valid") if ton_parse(a) else \
            (False, "checksum does not match — the address is mistyped or invented")

    if chain == "xrp":
        if a.startswith(("X", "T")) and len(a) == 47:
            x = xrp_xaddress_decode(a)
            if x is None:
                return False, "not a valid X-address (bad checksum or test-net prefix)"
            return True, (f"valid X-address for {x[0]}"
                          + (f" with destination tag {x[1]}" if x[1] is not None else ""))
        return check_xrp_classic(a)

    return False, f"unknown chain '{chain}'"


# ---------------------------------------------------------------- TON
# One account, several spellings: raw "0:<64 hex>", and 48-character base64 forms
# that are bounceable ("EQ…") or not ("UQ…"), each ending in a CRC16 of the rest.
# Everything is compared in one canonical spelling: non-bounceable, url-safe —
# the form wallets show, and so the one a poisoner imitates.

def _crc16_xmodem(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
            crc &= 0xFFFF
    return crc


def ton_parse(address: str) -> Optional[Tuple[int, bytes]]:
    """(workchain, 32-byte account id) from any TON spelling, or None."""
    import base64
    import re
    a = (address or "").strip()
    m = re.fullmatch(r"(-?\d+):([0-9a-fA-F]{64})", a)
    if m:
        return int(m.group(1)), bytes.fromhex(m.group(2))
    if len(a) != 48:
        return None
    try:
        raw = base64.b64decode(a.replace("-", "+").replace("_", "/"), validate=True)
    except (ValueError, TypeError):
        return None
    if len(raw) != 36 or (raw[0] & 0x7F) not in (0x11, 0x51):
        return None
    if _crc16_xmodem(raw[:34]) != int.from_bytes(raw[34:], "big"):
        return None
    wc = raw[1] - 256 if raw[1] > 127 else raw[1]
    return wc, raw[2:34]


def ton_friendly(address: str, bounceable: bool = False) -> Optional[str]:
    """The canonical 48-character spelling (non-bounceable "UQ…" by default)."""
    import base64
    p = ton_parse(address)
    if not p:
        return None
    wc, account = p
    body = bytes([0x11 if bounceable else 0x51, wc & 0xFF]) + account
    return base64.urlsafe_b64encode(body + _crc16_xmodem(body).to_bytes(2, "big")).decode()


# ---------------------------------------------------------------- XRP Ledger
# Classic addresses ("r…") are base58check with the XRPL alphabet, version byte
# 0x00 and a 20-byte account ID. X-addresses (XLS-5d) pack the account ID and a
# destination tag in one string: prefix 0x05 0x44 (main net; 0x04 0x93 is test
# net), account ID, a tag flag byte, the tag as 8 little-endian bytes, checksum.
XRP_ALPHABET = "rpshnaf39wBUDNEGHJKLM4PQRST7VWXYZ2bcdeCg65jkm8oFqi1tuvAxyz"
_XRP_TO_B58 = str.maketrans(XRP_ALPHABET, B58_ALPHABET)
_B58_TO_XRP = str.maketrans(B58_ALPHABET, XRP_ALPHABET)
_X_MAIN, _X_TEST = b"\x05\x44", b"\x04\x93"


def _xrp_decode(s: str) -> Optional[bytes]:
    """Payload of an XRPL base58check string, or None (alphabet or checksum)."""
    if any(c not in XRP_ALPHABET for c in s):
        return None
    raw = _b58_decode(s.translate(_XRP_TO_B58))
    if raw is None or len(raw) < 5:
        return None
    payload, checksum = raw[:-4], raw[-4:]
    if hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4] != checksum:
        return None
    return payload


def _xrp_encode(payload: bytes) -> str:
    data = payload + hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    n = int.from_bytes(data, "big")
    out = ""
    while n:
        n, r = divmod(n, 58)
        out = B58_ALPHABET[r] + out
    out = "1" * (len(data) - len(data.lstrip(b"\x00"))) + out
    return out.translate(_B58_TO_XRP)


def check_xrp_classic(address: str) -> Tuple[bool, str]:
    a = address or ""
    if not a.startswith("r") or not (25 <= len(a) <= 35):
        return False, "XRP addresses start with r and are 25–35 characters (or an X-address)"
    if any(c not in XRP_ALPHABET for c in a):
        return False, "contains characters not in the XRP Ledger base58 alphabet"
    payload = _xrp_decode(a)
    if payload is None:
        return False, "bad checksum — the address is mistyped or invented"
    if len(payload) != 21 or payload[0] != 0:
        return False, "does not decode to a 20-byte account ID"
    return True, "XRP Ledger checksum valid"


def xrp_classic(account_id: bytes) -> str:
    """The classic "r…" spelling of a 20-byte account ID."""
    return _xrp_encode(b"\x00" + account_id)


def xrp_xaddress_decode(address: str) -> Optional[Tuple[str, Optional[int]]]:
    """(classic address, destination tag or None) from a main-net X-address, else
    None. A test-net X-address is refused: its account is not on the main ledger."""
    p = _xrp_decode((address or "").strip())
    if p is None or len(p) != 31 or p[:2] != _X_MAIN or p[22] not in (0, 1):
        return None
    tag = int.from_bytes(p[23:31], "little")
    if p[22] == 0:
        return (xrp_classic(p[2:22]), None) if tag == 0 else None
    return (xrp_classic(p[2:22]), tag) if tag <= 0xFFFFFFFF else None


def xrp_xaddress(classic: str, tag: Optional[int] = None) -> Optional[str]:
    """The main-net X-address for a classic address and optional tag."""
    p = _xrp_decode(classic or "")
    if p is None or len(p) != 21:
        return None
    flag = 0 if tag is None else 1
    return _xrp_encode(_X_MAIN + p[1:] + bytes([flag]) + (tag or 0).to_bytes(8, "little"))


def xrp_split(address: str) -> Tuple[str, Optional[int]]:
    """Classic address and tag for any XRP spelling; a classic address has no tag."""
    x = xrp_xaddress_decode(address) if (address or "").startswith("X") else None
    return x if x else ((address or "").strip(), None)


def canonical(address: str, chain: str) -> str:
    """The one spelling labels are kept and looked up under: TON's "UQ…" form, an XRP
    X-address's classic address (its tag is not part of the account), Bitcoin Cash's
    prefixed CashAddr; else as given."""
    a = (address or "").strip()
    if chain == "ton":
        return ton_friendly(a) or a
    if chain == "bch":
        return bch_cashaddr(a) or a
    if chain == "xrp":
        return xrp_split(a)[0]
    if chain == "xrplevm" and a.lower().startswith("ethm1"):
        return evm_from_cosmos(a) or a                 # the Cosmos spelling of the same account
    return a


def label_key(address: str) -> str:
    """`canonical` for a lookup that does not know the chain: TON spellings, XRP
    X-addresses and prefixed CashAddr are told by their shape."""
    a = (address or "").strip()
    if a.lower().startswith(CASHADDR_PREFIX + ":"):   # Bitcoin Cash, before TON's "wc:hex"
        return bch_cashaddr(a) or a
    if len(a) == 48 or ":" in a:                       # TON, in whatever spelling
        return ton_friendly(a) or a
    if len(a) == 47 and a.startswith("X"):            # an XRP X-address
        return xrp_split(a)[0]
    if a.lower().startswith("ethm1"):                  # XRPL EVM's Cosmos spelling
        return evm_from_cosmos(a) or a
    return a


def looks_like_txid(value: str) -> bool:
    """64 hex characters — a transaction id, which people paste in by mistake."""
    v = (value or "").strip()
    return len(v) == 64 and all(c in "0123456789abcdefABCDEF" for c in v)
