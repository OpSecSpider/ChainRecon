# Proposal

## Why

Phase-4 item 4.9, second change: EVM chains that Etherscan's API V2 serves on the free key ChainRecon already uses. The owner picked this on 2026-11-29 (after XRP, add-xrp-chain). Stolen and scam funds bridge out of Ethereum onto cheaper L2s and alt-L1s; today a trace that reaches Linea, Mantle, Sonic, Unichain or Celo stops with "unsupported chain", although the same API and the same key would read them.

Checked live on 2026-11-29 with the owner's free key (`module=account&action=txlist`, chainid per chain):

- **Answers on the free key:** Mantle (5000), Sonic (146), Unichain (130) — `status 1`, normal rows.
- **Free, under a shared daily quota:** Linea (59144) and Celo (42220) answered "Community Free API Limit reached. Resets 2026-11-30 00:00:00 UTC". They are on the free tier, but all free keys share one daily allowance per chain; once it is spent the chain cannot be read until 00:00 UTC.
- **Paid only:** Avalanche (43114), Gnosis (100) — "Free API access is not supported for this chain" (already handled as `PAID_PLAN_CHAINS`). Not in this change.
- **Not on Etherscan V2:** Scroll, Blast, zkSync Era, Polygon zkEVM, ApeChain (unsupported chainid). Not in this change.
- **Also free, not asked for:** Abstract, Berachain, World Chain, Sei, HyperEVM, Monad answered `status 1`. Left for a later change if the owner wants them.
- **Prices:** CoinGecko has `mantle`, `sonic-3`, `celo` and `ethereum` (Linea and Unichain pay gas in ETH); DefiLlama prices tokens on `linea`, `mantle`, `sonic`, `unichain`, `celo` (USDC checked on each).

## What Changes

- **Five new EVM chains** `linea`, `mantle`, `sonic`, `unichain`, `celo` in `config.CHAINS` with their chainids; every command with `--chain`, the web chain picker and `chainrecon chains` accept them. Native symbols ETH, MNT, S, ETH, CELO; explorer links to lineascan.build, mantlescan.xyz, sonicscan.org, uniscan.xyz, celoscan.io.
- **Same reading code.** Native, internal and token history through `fetchers/etherscan.py` with the existing paging, page cap, dust rule, incremental store and `--offline`/`--fresh`; addresses validated as `0x` addresses.
- **Dust levels** about USD 3 each at 2026-11-29 prices: 0.002 ETH on Linea and Unichain, 10 MNT, 100 S, 50 CELO.
- **Prices.** Native coins from CoinGecko, tokens from DefiLlama by chain name.
- **Shared daily quota said plainly.** Etherscan's "Community Free API Limit reached … Resets …" is reported as the chain's shared free quota being spent until the reset time it names, never as an empty wallet, and not retried. Linea and Celo are listed in `chainrecon chains` as "free, shared daily quota".
- **Celo's native coin is also a token.** CELO moved through the ERC-20 interface of the CELO contract (0x471EcE3750Da237f93B8E339c536989b8978a438) shows only as a token `Transfer` event; plain sends show only as native transactions. Celo's native history reads both and keeps a move once; the all-token history leaves the contract out.
- **Labels.** Lists that already name these chains keep their addresses: OpenSanctions and Binance/OKX PoR network codes, eth-labels/Etherscan-derived chainids, GraphSense where present. Counts in the `update-labels` summary.
- **Bridges.** The L1 bridge contracts of each chain (Linea rollup/message service and token bridge, Mantle/Unichain/Celo standard bridge and portal, Sonic gateway token deposit), taken from the projects' own contract lists, are `bridge` labels, so `crosschain` sees a deposit into one and searches the other chains — the new ones included — for the arrival.

Not in scope: Avalanche and Gnosis (paid on Etherscan; Routescan/Blockscout later), chains Etherscan V2 does not serve, the other free chains listed above, Celo's fee-currency accounting beyond the fee in CELO, THORChain/Chainflip (they do not pay out on these chains).

Affected: every command with `--chain` (new values), `chains`, web chain picker, `update-labels` summary. No output format changes.

**New network host:** none — api.etherscan.io (already used), api.coingecko.com and coins.llama.fi (already used).
**No new API key, no new dependency, no new files under `~/.chainrecon`.**
**Caps:** unchanged (1,000 rows per page, `--history-pages` 1–20).

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: dust levels for the five chains; CELO moved through its token contract read once as native CELO.
- `network-access`: Etherscan's shared daily free quota is reported as such.

## Impact

`config.py`, `chains.py`, `addresses.py`, `assets.py`, `prices.py`, `spam.py`, `bridges.py`, `hacks.py`, `cli.py` (`chains`), `fetchers/etherscan.py` (quota message), `labels/labels.py`, `labels/opensanctions.py`, `labels/bulk.py`, `tools/refresh_por.py`, `web/index.html`, `selftest.py`, docs.
