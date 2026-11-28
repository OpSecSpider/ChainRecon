# Proposal

## Why

Follow-up of `add-thorchain-swaps` and `add-mayachain-swaps` (both archived 2026-11-28). Chainflip is the third large cross-chain swap protocol: native BTC, ETH, USDT/USDC on Ethereum, Arbitrum, BSC, Tron and Solana in and out. Today a deposit to Chainflip ends the trail at an unlabelled contract or one-off address, and a payout from Chainflip arrives from an unknown vault.

Chainflip does not write memos. Its marks are its vaults and its deposit addresses. Checked live on 2026-11-28 / 29:

- **Status API.** `https://chainflip-swap.chainflip.io/v2/swaps/{id}` (the backend of the SDK's `getStatusV2`) answers keyless. `{id}` may be a swap id, a deposit channel id or a **deposit transaction hash**: an Ethereum vault-swap hash (`0x7020c416…`), an Ethereum channel-deposit hash (`0x7210d095…`) and a Tron channel-deposit hash (`ebe70d85…`, no `0x`) each returned their swap. A **payout (egress) hash is not found** (`0xeaba3d9d…` → 404 "resource not found"). The answer holds `srcChain/srcAsset`, `destChain/destAsset/destAddress`, `deposit.{amount,txRef}`, `swap.*Amount`, `swapEgress.{amount,txRef}`, `refundEgress`, `fallbackEgress`, `fees`, `brokers`, `depositChannel.{id,depositAddress}`, `state` (`WAITING`, `RECEIVING`, `SWAPPING`, `SENDING`, `SENT`, `COMPLETED`, `FAILED`). There is no endpoint that lists swaps by address.
- **Rate limit.** About 45 requests in a burst got HTTP 429 from Cloudflare for about 12 minutes; one request every 4 seconds for 40 requests was fine. No limit is documented.
- **Vaults** (docs.chainflip.io "Mainnet addresses", updated 2026-09-21): Ethereum Vault `0xF5e10380213880111522dd0efD3dbb45b9f62Bcc`; Arbitrum and BSC Vault `0x79001a5e762f3bEFC8e5871b42F6734e00498920`; Tron Vault `TEcDijvKSXcfWT7S6rd44H5vNgufm7Y4XC`; Solana Vault program `AusZPVXPoUM8QJJ2SL4KwvRGCQ22cDg6Y4rg7EvFrxi7`. Bitcoin's vault is a Taproot address that changes at key rotation; the current one paid out both sampled BTC egresses (`bc1pypc0kf38…syssp94`, one input, batched outputs, change back to itself, no OP_RETURN).
- **Deposit channels are recognisable from chain data.** The Ethereum channel address `0x08db13fc…b045` (a contract) received ten deposits from ten different senders and passed each one, same token and amount, to the Ethereum Vault. The Tron channel address `TCRvphrF…JkZb` did the same to the Tron Vault. Channel addresses are reused across channels.
- **Bitcoin vault swaps** carry output 0 to a deposit address and output 1 `OP_RETURN` with a binary payload whose first byte is the version `0x01` (`6a30 01 03 d56f…`); EVM vault swaps are calls to the Vault (`xSwapNative` / `xSwapToken`).

## What Changes

- **Chainflip vaults** in a shipped file `labels/chainflip_vaults.json`: the EVM and Tron Vault contracts from the docs and the Bitcoin vault addresses (current and earlier), each with first/last seen and how it was found. Curated `bridge` labels "Chainflip: Vault". A refresh tool `tools/refresh_chainflip_vaults.py` (maintainer only) collects the Bitcoin vaults from the payout inputs of swaps sampled across Chainflip's history.
- **Deposits recognised from chain data:** a transfer to a Chainflip Vault (vault swap); a transfer into an address whose own history, already read by the trace, passes funds on to a Chainflip Vault (deposit channel); a btc transaction whose output 1 is an `OP_RETURN` starting with Chainflip's version byte and that is not a THORChain-style memo (Bitcoin vault swap). Only the deposit transaction's hash is sent to the status API.
- **Payouts recognised from chain data:** a transfer from a Chainflip Vault is shown as a Chainflip payout. The line says that Chainflip's status API cannot be asked by payout hash, so the source side is not known; nothing is sent.
- **Lines and findings:** "Chainflip swap: 5,000 USDT (Ethereum) → 0.0855 BTC to bc1q… (tx 403e9d4c…, completed)" with "continue there: chainrecon trace bc1q… --chain btc"; findings of kind `link`, method `chainflip-status`, no label, no risk score. Refunds and failed swaps say so; legs on chains ChainRecon does not read (Polkadot, Assethub) carry that note and no command.
- **`crosschain`** lists Chainflip swaps beside THORChain's and MAYAChain's.
- **New command `chainrecon chainflip TXHASH|SWAP_ID|CHANNEL_ID`** (`--json`). It does not take an address: the API has no address search, and no address is ever sent to Chainflip.

Not in scope: Solana (the vault program and its instruction data; a Solana leg is still shown and gets a trace command); Polkadot and Assethub legs beyond their note; finding the source swap of a payout; Chainflip liquidity, lending, staking and FLIP buy-back swaps; the web step trace.

## Affected

- CLI: `trace` (both directions), `crosschain`, `report`, `investigate`, new `chainflip`; case files and evidence packs.
- Code: new `chainflip.py` (marks, legs, lines, findings), new `fetchers/chainflip.py` (status API, pacing, stop after 429), `store.py`, `cli.py`, `render.py`, `config.py`, new `labels/chainflip_vaults.json`, new `tools/refresh_chainflip_vaults.py`, label loading.
- **New network host:** `chainflip-swap.chainflip.io`, reason: the only keyless source of Chainflip's own swap records (the backend of Chainflip's SDK). `CHAINRECON_CHAINFLIP_URL` replaces it (joins `config.ENDPOINT_VARS`, redacted in errors). During analysis only hashes of deposit transactions recognised from chain data are sent; never an address, never a key. The refresh tool also reads docs.chainflip.io and mempool.space (maintainer tool, not at runtime). **No API key, no dependency.**
- **Store:** new table `chainflip_swaps` (deposit hash → trimmed status answer, state, fetched at), store version 18; no new file under `~/.chainrecon`.
- **Caps:** Chainflip lookups count toward the existing `--max-swaps` (shared with THORChain and MAYAChain, default unchanged); requests to the status API are spaced at least 4 s apart (`CHAINRECON_CHAINFLIP_PACE`, seconds, minimum 1); after a 429 or a failure the host is not asked again in that run and each remaining swap says "not looked up (rate-limited)". Deposit-channel recognition uses only histories the trace already read: no extra request. Finished swaps are cached and reused; `--offline` reads only the cache; `--fresh` asks again.
- Specs: new `chainflip-swaps`; `network-access` "Known hosts only" modified.
- Docs: README, `openspec/docs/architecture.md`, `openspec/docs/security.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
