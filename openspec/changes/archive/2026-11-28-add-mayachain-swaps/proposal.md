# Proposal

## Why

Follow-up of `add-thorchain-swaps` (phase-4 item 4.16, archived 2026-11-28). MAYAChain is a THORChain fork with its own vaults, routers and indexer, and it writes the same memos (`=:`, `OUT:`, `REFUND:`). The THORChain live run on 2026-11-28 already hit one: a Bitcoin payout with `OUT:` that THORChain's Midgard did not know turned out to be MAYAChain's, and today the trace can only say "MAYAChain uses the same memos and is not covered". On Ethereum and Arbitrum a MAYAChain deposit goes to MAYAChain's router, which ChainRecon does not know, so the trail stops at an unlabelled contract.

MAYAChain's Midgard has the same API as THORChain's. Checked live on 2026-11-28:

- `https://midgard.mayachain.info/v2` answers keyless (Cloudflare in front, no browser challenge; 12 pages of 50 read back to back plus 5 other requests, all 200). `/v2/actions?txid=`, `?address=`, `?type=swap,refund`, `nextPageToken` behave as on THORChain. Liquify's gateway does not serve MAYAChain ("Chain not publicly accessible", 403).
- `https://mayanode.mayachain.info/mayachain/inbound_addresses`: routers on ETH `0xe3985e6b61b814f7cdb188766562ba71b446b46d` and ARB `0x700e97ef07219440487840dc472e7120a7ff11f4`; vaults on BTC, DASH, ZEC, ADA, THOR (halted). Pools also on KUJI/XRD history, ARB tokens, `MAYA.CACAO`, `MAYA.MAYA`.
- A sampled BTC payout (`579a1153…b818`) carries `OP_RETURN "OUT:BF6610A6…"`, exactly like THORChain's; an ETH payout (`9cc97de7…54cb`) is a call from the vault to the MAYAChain ETH router (`transferOut`).
- Of 600 recent actions, most are trade-asset (`~`) swaps that never leave MAYAChain; swaps with an on-chain payout on BTC, ETH, ARB and ZEC are a minority but present. Of the chains ChainRecon reads, MAYAChain touches eth, arbitrum and btc.

## What Changes

- **MAYAChain routers.** `labels/thorchain_routers.json` gets a `protocol` field per entry (`thorchain` or `mayachain`); MAYAChain's current and earlier routers on eth and arbitrum are added by the same refresh tool, with first/last seen and the deposits checked. They become curated `bridge` labels "MAYAChain: Router". A transfer to or from one is a MAYAChain deposit or payout, and only MAYAChain's Midgard is asked about it.
- **Shared memos on btc/ltc/doge.** A marked UTXO transaction does not say which protocol wrote it. ChainRecon asks THORChain's Midgard first and, only when it has no record, MAYAChain's Midgard with the same hash. A swap found there is shown as MAYAChain's record. When neither knows it, the line says so for both.
- **Lines and findings name the protocol.** "MAYAChain swap: 0.0022 BTC → 0.0595 ETH to 0x… (tx 9CC9…, success)"; findings of kind `link` with method `mayachain-midgard`. Assets that stay on MAYAChain (trade assets `~`, `MAYA.CACAO`, `MAYA.MAYA` to a `maya1…` address) are said as staying on MAYAChain. A payout on THORChain (`THOR.RUNE` to `thor1…`) is shown as a leg on a chain ChainRecon does not read.
- **`crosschain`** lists MAYAChain swaps from the address's marks beside THORChain's.
- **New command `chainrecon mayachain ADDRESS_OR_TXHASH`**, the twin of `thorchain` (`--json`, `--pages`); for an address it says first that the address is sent to MAYAChain's Midgard.

Not in scope: Chainflip; DASH, ZEC, ADA, KUJI, XRD (ChainRecon does not read them; their legs are shown with that note); MAYAChain liquidity, savers and bonds; Tron and Solana memos; the web step trace.

## Affected

- CLI: `trace`, `crosschain`, `report`, `investigate`, new `mayachain`; case files and evidence packs.
- Code: `thorchain.py` (protocol table, asset map for MAYAChain, fallback order), `fetchers/midgard.py` (base URL per protocol, stop-after-failure per host), `store.py`, `cli.py`, `render.py`, `labels/thorchain_routers.json`, `tools/refresh_thorchain_routers.py`.
- **New network host:** `midgard.mayachain.info`, reason: MAYAChain's own public indexer and the only keyless one that answered. `CHAINRECON_MAYA_MIDGARD_URL` replaces it (joins `config.ENDPOINT_VARS`, redacted in errors). Only hashes of transactions already marked as THORChain/MAYAChain go there during analysis, as for THORChain. The refresh tool also reads `mayanode.mayachain.info` (maintainer tool only, not at runtime). **No API key, no dependency.**
- **Store:** `thorchain_swaps` gets a `protocol` column (existing rows are THORChain), store version 17; no new file under `~/.chainrecon`.
- **Caps:** unchanged numbers; `--max-swaps` counts looked-up transactions across both protocols (a UTXO hash that falls through to MAYAChain is one lookup, at most two requests).
- Specs: new `mayachain-swaps`; `thorchain-swaps` "Midgard failures are said" modified (the no-record case falls through to MAYAChain); `network-access` "Known hosts only" modified.
- Docs: README, `openspec/docs/architecture.md`, `openspec/docs/security.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
