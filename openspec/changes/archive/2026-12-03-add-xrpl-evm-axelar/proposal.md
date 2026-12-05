# Proposal

## Why

Roadmap item "More chains … On XRP: the XRPL EVM sidechain and Axelar bridges", picked by the owner on 2026-12-03. XRP leaves the XRP Ledger for XRPL EVM (and from there for other chains) through Axelar. Today a trace on `xrp` stops at Axelar's account as an unlabelled counterparty, and XRPL EVM cannot be read at all.

Checked live on 2026-12-02/03:

- **XRPL EVM** (chainid 1440000, native XRP with 18 decimals) is not in Etherscan V2's `/v2/chainlist` and Routescan answers "chain not supported". Its own explorer **explorer.xrplevm.org is a Blockscout instance** whose Etherscan-compatible API answers keyless: `txlist`, `txlistinternal`, `tokentx`, `balance`, `proxy eth_blockNumber` in Etherscan's shape; `offset=10000` returns 10,000 rows and `page × offset` over 10,000 answers "Result window is too large…", as on Etherscan. Headers `x-ratelimit-limit: 300` with a reset of about 60 s: 300 calls a minute per IP.
- **Bridged XRP is not a native transaction there.** 0xD2F641d9…0e14 received 11.8 XRP from Axelar: `txlist` and `txlistinternal` are empty, the balance is 11.802 XRP, and the only record is a `tokentx` row of the token 0xEeee…EEeE ("XRP") from 0x0000…0000. So XRPL EVM's XRP must be read like CELO/USDT0/POL (native coin that is also a token), plus a rule for those mint rows.
- **Axelar's own deployment list** (github.com/axelarnetwork/axelar-contract-deployments, `axelar-chains-config/info/mainnet.json`, MIT) names for `xrpl-evm`: AxelarGateway 0xe432150cce91c13a887f7D836923d5597adD8E31 (Blockscout: AxelarAmplifierGateway), InterchainTokenService (ITS) 0xB5FB4BE02232B1bBA4dC8f81dc24C26980dE9e3C, AxelarGasService 0x2d5d7d31F671F86C782533cc367F14109a082712, XRP token id `ba5a21ca…824f`; for `xrpl`: one multisig account rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw as both Gateway and ITS. The same file lists Axelar on most EVM chains ChainRecon reads.
- **XRPL → XRPL EVM names the receiver on chain.** rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum paid 12 XRP to rfmS3… (tx 99FA7EA4…1E24) with memos `type=interchain_transfer`, `destination_chain=xrpl-evm`, `destination_address=d2f641d990a132f5c20a0beacdd989c4a7030e14`, `gas_fee_amount=200000` (drops). On XRPL EVM the ITS `execute` (tx 0x589ca535…2430, from a relayer) carried a payload naming source chain `xrpl`, source address `rfFc99…WBum`, receiver 0xd2f6…0e14 and 11.8 XRP — the 12 XRP less the 0.2 XRP fee.
- **XRPL EVM → XRPL names the receiver in calldata.** 0x16A4…f316 called ITS `interchainTransfer(tokenId, "xrpl", destinationAddress, amount, metadata, gasValue)` (tx 0x94f452bd…87e6) with `destinationAddress` = the text `rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk`; rfmS3… paid that account (tx 9257CEBF…783F, multisigned) with memos `type=proof`, `source_chain=axelar`, `message_id=0xa8b3…07c3-792`. The XRPL payout names Axelar's hub message, not the XRPL EVM sender.
- **Prices:** XRP 0.93 USD (CoinGecko `ripple`, already used); DefiLlama prices `xrplevm:0xEeee…EEeE` (chain key `xrplevm`).

## What Changes

- **New EVM chain `xrplevm`** (chainid 1440000, native XRP, explorer explorer.xrplevm.org) in `config.CHAINS`; every command with `--chain`, the web picker and `chainrecon chains` accept it.
- **Read through its Blockscout explorer, keyless.** The keyless routing added for Avalanche (`config.ROUTESCAN_CHAINS`) becomes a map of keyless Etherscan-compatible hosts with their own name and pacing; `xrplevm` goes to `https://explorer.xrplevm.org/api`, no key, 0.25 s apart. No Etherscan key is needed for it.
- **XRP on XRPL EVM read once as native.** 0xEeee…EEeE joins `chains.NATIVE_TOKEN` for `xrplevm`. A row of it from 0x0 inside an Axelar ITS `execute` is shown as coming from the ITS contract (a labelled bridge), so the trace stops at the bridge and the Axelar line below applies; a mint not made by ITS stays from 0x0 with a note.
- **Dust level** 3 XRP on XRPL EVM (about USD 2.8).
- **Axelar contracts as bridge labels** on every supported chain where Axelar's deployment list names them (Gateway, ITS, GasService; XRPL's multisig account), from the shipped `labels/axelar.json` with the file's source and date.
- **Axelar transfers as links named by the sender** (new capability `axelar-bridge`), recognised from the chain's own data only:
  - on `xrp`, a Payment to Axelar's account is read once in full (`tx`) and its memos `destination_chain`, `destination_address`, `gas_fee_amount` give the receiver;
  - on any supported EVM chain, a transaction to the ITS contract is read once (`eth_getTransactionByHash`) and an `interchainTransfer` call gives destination chain and address;
  - on `xrplevm` and other EVM chains, an ITS `execute` that pays the traced address gives the source chain and source address;
  - an XRPL payout from Axelar's account is marked as Axelar's payout, without a named sender (the XRP Ledger names only the hub message).
  The trace shows the leg with amounts and the fee and offers `chainrecon trace <receiver> --chain <chain>` when the chain is supported and the address valid there. Results are kept in a new `axelar_links` table and used under `--offline`.

Not in scope: Axelarscan's API (it links both legs but is a new host; a later change if wanted), GMP `callContract` messages other than ITS transfers, `interchainTransfer` called on token contracts instead of ITS, Squid routes, XRPL EVM's Cosmos-side `ethm1…` addresses, and the Gnosis/Optimism Blockscout work (paused add-blockscout-fallback).

Affected: every command with `--chain` (new value), `chains`, web picker, `update-labels` summary, `trace`/`crosschain` (Axelar lines, one more chain searched). No output format changes for other chains.

**New network hosts:** explorer.xrplevm.org (analysis, XRPL EVM history; receives the address and query parameters, no key) and rpc.xrplevm.org (XRPL EVM balance by `eth_getBalance`; receives the address). The Etherscan-compatible hosts get one extra read per Axelar transaction met; xrplcluster.com only for XRPL payments to Axelar from histories stored before this change (memos are kept from the history read).
**No new API key, no new dependency.** Store version +1 (new `axelar_links` table only; no history is read again).
**Caps:** Axelar reads count against a per-command cap like THORChain's lookups.

## Capabilities

### New Capabilities
- `axelar-bridge`: Axelar transfers recognised from chain data; receiver named by memo or calldata; source named by the ITS payload; stored and used offline.

### Modified Capabilities
- `evm-history`: dust level for XRPL EVM; XRPL EVM's XRP token read once as native; Axelar mint rows shown from ITS.
- `network-access`: explorer.xrplevm.org as a known keyless host for XRPL EVM, its pacing and errors.

## Impact

`config.py`, `fetchers/etherscan.py`, `fetchers/xrpl.py`, new `axelar.py`, `labels/axelar.json`, `chains.py`, `spam.py`, `prices.py`, `trace.py`, `steptrace.py`, `store.py`, `labels/labels.py`, `web/index.html`, `cli.py` (`chains` text), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`, `licenses-third-party/axelar/`.
