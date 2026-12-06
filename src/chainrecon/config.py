"""Configuration and shared constants."""
import os
import sys
from pathlib import Path


def env(name: str, default: str = "") -> str:
    """An environment variable — falling back, on Windows, to the user environment, so a key
    saved with [Environment]::SetEnvironmentVariable(..., "User") works in an already-open shell."""
    value = os.environ.get(name)
    if not value and sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as reg:
                value = winreg.QueryValueEx(reg, name)[0]
        except OSError:
            value = None
    return (value or default).strip()

# Data dir for cache + labels (created on first run)
DATA_DIR = Path(os.environ.get("CHAINRECON_HOME", Path.home() / ".chainrecon"))
DATA_DIR.mkdir(parents=True, exist_ok=True)

CACHE_DB = DATA_DIR / "cache.sqlite"

# Etherscan v2 API. One key works across all EVM chains via chainid param.
# Get a free key at https://etherscan.io/myapikey and export it:
#   export ETHERSCAN_API_KEY=xxxx
ETHERSCAN_API_KEY = env("ETHERSCAN_API_KEY")
ETHERSCAN_BASE = "https://api.etherscan.io/v2/api"

# Supported EVM chains: name -> chainid
CHAINS = {
    "eth": 1,
    "bsc": 56,
    "polygon": 137,
    "arbitrum": 42161,
    "optimism": 10,
    "base": 8453,
    "linea": 59144,
    "mantle": 5000,
    "sonic": 146,
    "unichain": 130,
    "celo": 42220,
    # add-more-free-evm-chains (checked live 2026-11-30)
    "abstract": 2741,
    "berachain": 80094,
    "worldchain": 480,
    "sei": 1329,
    "hyperevm": 999,
    "monad": 143,
    "plasma": 9745,
    "stable": 988,
    # add-avalanche-chain: read through Routescan, not Etherscan (checked live 2026-12-01)
    "avalanche": 43114,
    # add-xrpl-evm-axelar: read through the chain's own Blockscout explorer (checked live 2026-12-02)
    "xrplevm": 1440000,
    # add-blockscout-fallback decision 11: Etherscan serves Gnosis on paid plans only, and
    # it has no keyless source left; read from api.blockscout.com with BLOCKSCOUT_API_KEY
    "gnosis": 100,
}
# EVM chains read from a keyless Etherscan-compatible API instead of Etherscan
# (add-xrpl-evm-axelar decision 2; Avalanche since add-avalanche-chain). Same
# parameters and answers; no chainid and no key are sent. Per chain: the service
# name used in notes and errors, its URL, the spacing of requests in seconds, and
# its daily allowance (None when it has none).
#   Routescan: 2 requests a second and 10,000 a day per IP keyless (docs.routescan.io,
#   read 2026-12-01). XRPL EVM's Blockscout explorer: 300 a minute per IP
#   (x-ratelimit-limit, read 2026-12-02).
KEYLESS_EVM_APIS = {
    "avalanche": {"name": "Routescan (api.routescan.io)",
                  "url": "https://api.routescan.io/v2/network/mainnet/evm/43114/etherscan/api",
                  "interval": 0.5, "daily": "10,000 calls a day per IP"},
    "xrplevm": {"name": "XRPL EVM explorer (explorer.xrplevm.org)",
                "url": "https://explorer.xrplevm.org/api",
                "interval": 0.25, "daily": None,
                # Blockscout has no `proxy` module: one transaction is read with
                # module=transaction&action=gettxinfo (checked live 2026-12-03)
                "blockscout": True,
                # the explorer's balance misses moves on the chain's Cosmos side (IBC
                # transfers, bank sends): 11.802 XRP shown for an account the chain says
                # holds 0.002 (2026-12-03), so the balance is asked from the chain's own
                # JSON-RPC (cosmos/chain-registry xrplevm/chain.json evm-http-jsonrpc)
                "balance_rpc": "https://rpc.xrplevm.org",
                # the Cosmos-side spelling of an account and where to look it up; its
                # bank sends, IBC transfers and fees are read from the chain's Cosmos REST
                # API (cosmos/chain-registry xrplevm/chain.json apis.rest, Peersyst;
                # keyless, checked live 2026-12-03; add-xrpl-evm-cosmos-side)
                "cosmos": {"hrp": "ethm", "explorer": "https://governance.xrplevm.org/xrplevm/accounts/{}",
                           "tx_explorer": "https://governance.xrplevm.org/xrplevm/tx/{}",
                           "rest": "https://cosmos-api.xrplevm.org", "denom": "axrp", "decimals": 18,
                           # the chain's CometBFT RPC (cosmos/chain-registry xrplevm/chain.json
                           # apis.rpc; keyless, checked live 2026-12-04): block events, where
                           # deposit refunds and matured undelegations are paid without a
                           # transaction (add-xrpl-evm-block-payouts)
                           "rpc": "https://cosmos-rpc.xrplevm.org"}},
}
# not served on Etherscan's free plan; the API says so and chainrecon reports it
PAID_PLAN_CHAINS = {"bsc", "optimism", "base", "gnosis"}
# on the free plan, but every free key shares one daily allowance per chain; once
# it is spent Etherscan says so with a reset time (add-free-evm-chains decision 5).
# Only labels `chainrecon chains`: the error itself follows Etherscan's answer.
SHARED_QUOTA_CHAINS = {"linea", "celo"}

# Keyless Etherscan-compatible APIs (Blockscout) for chains Etherscan's free plan
# leaves out, used without a key or after Etherscan's paid-plan answer
# (add-blockscout-fallback). Checked live 2026-11-27: Base's instance answers
# scripts with a Cloudflare challenge, BNB Chain has no official one.
BLOCKSCOUT_API = {
    "optimism": "https://explorer.optimism.io/api",
}
# The public instances allow few keyless requests (explorer.optimism.io: 10 per ~30 min
# per IP, 2026-11-27). With a free key from dev.blockscout.com (5 a second, 100,000
# credits a day) the same calls go to Blockscout's multichain API instead.
BLOCKSCOUT_API_KEY = env("BLOCKSCOUT_API_KEY")
BLOCKSCOUT_PRO = "https://api.blockscout.com/v2/api"
# Chains Blockscout's multichain API serves on the free key (checked live 2026-12-05).
# Gnosis has no keyless instance (gnosis.blockscout.com redirects to gnosisscan.io), so it
# is read from Blockscout only with the key (decision 11).
BLOCKSCOUT_CHAIN_ID = {"optimism": 10, "gnosis": 100}

WEI = 10 ** 18


# ---------------------------------------------------------------- secrets in error text
# A failed request's error text carries its URL, and some URLs carry a secret:
# Etherscan's key is the `apikey` parameter, a private RPC endpoint has its key in
# the query (Helius) or the path (QuickNode, Infura). Every fetcher passes its
# request errors through redact() before raising, so terminal output, web API JSON
# and case files never show one. See openspec/specs/network-access/spec.md.

# environment variables whose values are secrets wherever they appear
SECRET_VARS = ("ETHERSCAN_API_KEY", "BLOCKSCOUT_API_KEY", "TRONGRID_API_KEY", "TONCENTER_API_KEY", "TONAPI_KEY",
               "TRONSCAN_API_KEY", "CHAINABUSE_KEY", "CHAINRECON_TG_TOKEN")
# user-supplied endpoints whose path and query may hold a key
ENDPOINT_VARS = ("CHAINRECON_SOLANA_RPC", "CHAINRECON_ETH_RPC", "CHAINRECON_MIDGARD_URL",
                 "CHAINRECON_MAYA_MIDGARD_URL", "CHAINRECON_CHAINFLIP_URL", "CHAINRECON_XRPL_URL",
                 "CHAINRECON_HASKOIN_URL")
MIN_SECRET_LEN = 6          # shorter values would mangle ordinary text
REDACTED = "***"

_KEY_PARAM = None


def redact(text) -> str:
    """`text` with API keys and the secret parts of custom endpoint URLs replaced by ***.

    Secrets are read at call time, so a key set or patched after import is covered."""
    import re
    from urllib.parse import urlsplit
    global _KEY_PARAM
    if _KEY_PARAM is None:
        _KEY_PARAM = re.compile(
            r"(?i)\b(apikey|api_key|api-key|access_token|token|key)=[^&\s'\")\]]+")
    s = str(text)

    # 1. the path and query of a user-supplied endpoint, in full-URL and "url: /path" forms
    for var in ENDPOINT_VARS:
        url = env(var)
        if not url:
            continue
        parts = urlsplit(url)
        tail = parts.path + (f"?{parts.query}" if parts.query else "")
        if tail and tail != "/":
            s = s.replace(tail, "/" + REDACTED)

    # 2. known key values, wherever they appear
    values = {ETHERSCAN_API_KEY, BLOCKSCOUT_API_KEY} | {env(v) for v in SECRET_VARS}
    for value in sorted((v for v in values if v and len(v) >= MIN_SECRET_LEN), key=len, reverse=True):
        s = s.replace(value, REDACTED)

    # 3. key-like query parameters, configured or not
    return _KEY_PARAM.sub(lambda m: f"{m.group(1)}={REDACTED}", s)
