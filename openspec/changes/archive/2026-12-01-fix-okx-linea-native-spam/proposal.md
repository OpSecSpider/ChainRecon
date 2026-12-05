# Proposal

## Why

Two gaps seen during add-avalanche-chain (live check, 2026-12-01), left unfixed there:

1. **OKX addresses on some read chains are dropped.** OKX's proof-of-reserves file names the Linea network `ETH_LINEA`, but `bulk.OKX_NETWORKS` knows only `LINEA`; and `DOGE` (40,854 rows) and `LTC` (78) were never mapped although ChainRecon reads Dogecoin and Litecoin (survey in HANDOFF.md, task 1.1). These rows are skipped without a count.
2. **A token named after the chain's own coin is a counterfeit only on five chains.** `spam._NATIVE` covers eth, tron, ton, xrp and avalanche. A token with the symbol BNB on BSC, POL on Polygon, S on Sonic, ETH on Arbitrum/Base/Optimism and the other EVM chains ChainRecon reads is shown in `tokens` as a real holding. Some chains do have a real token contract for their coin (CELO on Celo; possibly the POL system contract on Polygon, ETH on Mantle, USDT0 on Stable), so a plain symbol match would hide the real one.

## What Changes

- **OKX network names:** survey every network name in the current OKX file; map each one that names a chain ChainRecon reads (`ETH_LINEA` → linea, `DOGE` → doge, `LTC` → ltc). `update-labels --okx` prints how many rows were skipped for networks ChainRecon does not read, so a new spelling is visible next time.
- **Counterfeit coin on every chain ChainRecon reads:** `spam._NATIVE` covers all of `config.CHAINS` plus the non-EVM chains it already has. Where the coin has a real token contract on its own chain, that contract (and only it) is not called a counterfeit. Each entry checked live or in the chain's docs.
- No change to label precedence, risk, other bulk sets, the token history limit rules, or the counterfeit check for known tokens (USDT, USDC…).

Not in scope: other exchanges' network-name mapping (Binance and wallet-attribution already have their own maps and were checked in their changes); hiding tokens whose symbol imitates another chain's coin (a "BNB" on Ethereum may be a real bridged token).

**New network host:** none (OKX's page and static.okx.com are already used). **No new API key, no new dependency, no new files under `~/.chainrecon`.**

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `address-labels`: the OKX import maps every network spelling of a chain ChainRecon reads and reports rows skipped for other networks.
- `evm-history`: a token named after its chain's own coin is a counterfeit on every chain ChainRecon reads, except the coin's own token contract.

## Impact

`labels/bulk.py`, `spam.py`, `selftest.py`, `README.md`, `docs/architecture.md` (if it lists the counterfeit rule), `ЛОКАЛЬНІ-ЗМІНИ.md`. Re-import of the OKX set on the owner's machine.
