# Proposal

## Why

Roadmap line "XRPL EVM's Cosmos side: IBC transfers and bank sends of an `ethm1…` account", left by add-xrpl-evm-axelar (decision 13). XRPL EVM is a Cosmos EVM chain: the same key also moves XRP through Cosmos messages (IBC transfers, bank sends), which the Blockscout explorer does not list. Today a trace on `xrplevm` sees 16.1 XRP arrive from Axelar and then nothing, while the chain says the account holds 0.002 XRP; `verify` only names the `ethm1…` account to look up by hand.

Checked live on 2026-12-03:

- **The chain's Cosmos REST API answers keyless.** cosmos-api.xrplevm.org (first REST endpoint for `xrplevm` in cosmos/chain-registry, provider Peersyst, who also run the explorer) serves `/cosmos/tx/v1beta1/txs?query=…&limit=…&page=…&order_by=ORDER_BY_DESC` with a `total` count; `limit=100` returns 100 rows, `page=2` works. No rate-limit headers; answers took 0.7–3 s. Network `xrplevm_1440000-1`, exrpd 11.5.0.
- **The missing moves are there.** For 0xD2F641d9…0e14 (`ethm16tmyrkvs5ye0tss2p04vmkvfcjnsxrs5t0ugmz`) the query `message.sender='ethm1…'` returns two `MsgTransfer` transactions (2026-12-02, txs E87BE63C…, 1265897D…): 4.23495 XRP and 11.737 XRP over channel-3 to `osmo102vq2rxm6qk57m3dvndfpckq8lnyyhrzrgw7pl`, each with a 0.063 XRP fee. The account received two Axelar mints (4.29995 and 11.8 XRP, EVM side); 16.09995 − 4.23495 − 11.737 − 2 × 0.063 = 0.002 — the balance the chain reports (`/cosmos/bank/v1beta1/balances` and `eth_getBalance` say 0.002 XRP; the explorer showed 11.802).
- **Events name every leg.** An outgoing IBC transfer has an `ibc_transfer` event (sender, receiver, denom, amount, memo) and `send_packet` (source and destination channel, sequence); the coins go to the channel's escrow account `ethm1krtrt5dvhnw5j46ljgah7q5f9pm3vvakcd053p`, which is derived from the channel name (first 20 bytes of SHA-256 of `ics20-1\0transfer/channel-3`, checked). An incoming transfer (`MsgRecvPacket`, 1,588 on the chain) has `fungible_token_packet` with sender (`osmo1…`), receiver (`ethm1…`), denom (`transfer/channel-104325/axrp` = XRP coming home) and amount. Bank sends (`MsgSend`, 87 on the chain) name both `ethm1…` ends.
- **EVM transactions are in the same index.** `transfer.recipient='ethm1…'` also returns the account's two `MsgEthereumTx` (the Axelar mints) — already read from the explorer, so they must be skipped.
- **Channels name their chain.** `/ibc/core/channel/v1/channels/channel-3/ports/transfer/client_state` gives `osmosis-1`; 13 open transfer channels. Other IBC tokens exist on the chain (`ibc/…` denoms: ATOM, INJ, Osmosis' alloyed XRP); `/ibc/apps/transfer/v1/denoms` names their base denom and path.

## What Changes

- **Cosmos-side history for `xrplevm`.** For every XRPL EVM address read, ChainRecon also reads the Cosmos transactions of its `ethm1…` spelling from cosmos-api.xrplevm.org (two queries: sent by it, coins received by it), skips transactions made only of `MsgEthereumTx`, and turns the rest into rows of the same history:
  - **bank sends** (`MsgSend`, `MsgMultiSend`) as native XRP rows between the two 0x spellings, so a trace follows them like any transfer;
  - **IBC transfers out** as rows to the counterparty receiver (e.g. `osmo1…`) with the destination chain id; **IBC transfers in** as rows from the counterparty sender; a refund of a failed or timed-out transfer as a row back from the channel's escrow;
  - the **fee** of a transaction the address signed as a fee row.
  Rows carry the Cosmos tx hash and are marked as Cosmos-side.
- **IBC legs as links.** An IBC transfer is shown in `trace`/`crosschain` as a cross-chain leg with amount, fee, channel, counterparty chain (from the channel's client state, read once per channel) and the receiver or sender as written in the event. No chain beyond XRPL EVM is read: the leg says the other chain is not read by ChainRecon and names the account to look up there.
- **IBC escrow accounts labelled** as "IBC escrow (channel-N → chain id)", derived from the channel name, so a bank-level row to an escrow is never shown as a plain unknown counterparty.
- **Tokens.** XRP (`axrp`) is the native coin; other IBC denoms received are listed in `tokens` with their base denom and channel path, unpriced unless the base denom is XRP.
- **`verify`** sums the Cosmos-side rows; the note naming the `ethm1…` account stays only when the Cosmos read was capped, failed or not made (`--offline` without stored rows).
- **Stored and offline.** Cosmos transactions are kept in the store (new table, store v26), read incrementally (newest first until a known hash) and used under `--offline`.

Not in scope: reading Osmosis or any other Cosmos chain, Axelarscan, staking messages (delegate, undelegate, rewards; shown as one note "staking moves not counted" when met), governance, `MsgConvertERC20`-style token conversions (none seen), the other REST providers in chain-registry (used only through `--cosmos-api` if the owner wants it later).

Affected: `trace`, `profile`, `crosschain`, `tokens`, `verify`, `export` on `xrplevm` (more rows, IBC lines); `labels why` on escrow accounts. No other chain changes.

**New network host:** cosmos-api.xrplevm.org (XRPL EVM Cosmos-side history and IBC channel data; receives the `ethm1…` address, channel ids, denom hashes; no key).
**No new API key, no new dependency.** Store version +1 (new table only; no history is read again).
**Caps:** 10 pages of 100 per query per address and command (as the explorer's history cap allows), noted when reached.

## Capabilities

### New Capabilities
- `xrplevm-cosmos-side`: Cosmos-side moves of an XRPL EVM account (bank sends, IBC transfers, fees) read keyless, merged into the address's history, IBC legs shown as cross-chain links, stored and used offline.

### Modified Capabilities
- `network-access`: cosmos-api.xrplevm.org as a known keyless host, its pacing and errors.

## Impact

`config.py` (`KEYLESS_EVM_APIS["xrplevm"]["cosmos"]`), new `fetchers/cosmos.py`, new `ibc.py`, `analysis.py` / history assembly for `xrplevm`, `trace.py`, `steptrace.py`, `verify.py`, `labels/labels.py` (escrow labels), `store.py`, `cli.py` (cap reset), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
