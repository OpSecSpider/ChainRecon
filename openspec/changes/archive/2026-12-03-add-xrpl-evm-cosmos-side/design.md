# Design

## Context

add-xrpl-evm-axelar reads XRPL EVM from its Blockscout explorer and the balance from rpc.xrplevm.org; `verify` names the account's `ethm1…` spelling (`addresses.cosmos_address`, `config.KEYLESS_EVM_APIS["xrplevm"]["cosmos"]`) because Cosmos-side moves are not read. This change reads them from the chain's Cosmos REST API. Survey of 2026-12-03 in proposal.md.

## Decisions

1. **Host and reads.** `KEYLESS_EVM_APIS["xrplevm"]["cosmos"]` gains `"rest": "https://cosmos-api.xrplevm.org"`. New `fetchers/cosmos.py` asks `/cosmos/tx/v1beta1/txs` with `query=message.sender='ethm1…'` and `query=transfer.recipient='ethm1…'`, `limit=100`, `page=N`, `order_by=ORDER_BY_DESC`; it stops at `total`, at 10 pages, or at a hash already stored (incremental reads, as for Tron). Requests are paced 0.5 s apart on their own clock; a non-200, a gRPC error body (`code`/`message`) or a timeout raises an error naming cosmos-api.xrplevm.org and is not cached or stored. The two queries are merged by tx hash.

2. **What is skipped.** A transaction whose messages are all `/cosmos.evm.vm.v1.MsgEthereumTx` is dropped (the explorer read has it). A failed transaction (`code != 0`) keeps only its fee row. Staking, distribution and governance messages give no rows; the history notes "staking moves not counted" with their count.

3. **Rows.** Amounts in `axrp` are XRP with 18 decimals. Each row: `hash` = Cosmos tx hash (uppercase hex, no `0x`), `timeStamp` from `timestamp`, `blockNumber` = height, `from`/`to` as 0x when the end is an `ethm1…` account (bech32 decoded, `addresses.evm_from_cosmos`), else the text as written (`osmo1…`), and `side="cosmos"` with `msg` (`send`, `ibc_out`, `ibc_in`, `ibc_refund`, `fee`). Rows join the native list of the address's `xrplevm` history before dedupe, dust and pricing, so every consumer sees one history. A row's explorer link goes to governance.xrplevm.org's tx page.
   - `MsgSend` / `MsgMultiSend`: one row per (from, to, amount) touching the address.
   - IBC out (`ibc_transfer` + `send_packet` with the address as sender): row from the address to the event's receiver, with `ibc = {channel, dst_channel, sequence, chain_id, memo}`. The coins go to the escrow; the escrow's `transfer` event is not a second row.
   - IBC in (`fungible_token_packet`, `success=true`, receiver = the address): row from the event's sender, `ibc` as above with the packet's source side.
   - Refund (`acknowledge_packet` / `timeout_packet` returning coins from the escrow to the address): row from the escrow, `msg="ibc_refund"`, naming the original sequence.
   - Fee (`auth_info.fee`) of a transaction whose signer is the address: row to the fee collector with `msg="fee"`, counted as gas, not as an outflow to a counterparty.

4. **Counterparty chain.** The destination (or source) chain id is read once per channel from `/ibc/core/channel/v1/channels/{ch}/ports/transfer/client_state` (`chain_id`), cached 30 days and stored. A known chain id is named in words (`osmosis-1` → Osmosis, `cosmoshub-4` → Cosmos Hub, `injective-1` → Injective…; the map lives in `ibc.py`); an unknown one is shown as is.

5. **Escrow labels.** An escrow address is `SHA-256("ics20-1\0transfer/" + channel)[:20]` (ICS-20, checked live for channel-3). `ibc.escrow(channel)` derives it; `labels.py` labels the escrows of XRPL EVM's 13 open transfer channels as `bridge` "IBC escrow (channel-N → chain id)", method "derived from the channel name (ICS-20)". The channel → chain id list is shipped in `ibc.CHANNELS` (read from each channel's client state on 2026-12-03), so labels load without the network; a newer channel is still read in a trace, only its escrow is unlabelled. Labels are also found under an `ethm1…` spelling (`addresses.label_key`).

6. **Other denoms.** A denom other than `axrp` (an `ibc/…` hash) is resolved once via `/ibc/apps/transfer/v1/denoms/{hash}` to base denom and path, cached 30 days. Such rows go to the token list with symbol = base denom (e.g. `uatom`, decimals unknown → raw amount), unpriced. A denom `transfer/channel-X/axrp` arriving on the chain is XRP coming back (it unescrows as `axrp`), so it is native.

7. **Trace and crosschain.** An `ibc_out` row is a cross-chain leg like Axelar's (`trace._axelar_lines` pattern): kind `link`, method `ibc-event`, "IBC transfer over channel-3 to Osmosis (osmosis-1): 11.737 XRP to osmo102vq…w7pl; fee 0.063 XRP; the other chain is not read by ChainRecon". No follow command (no Cosmos chain is supported). An `ibc_in` row names its sender and source chain the same way. A bank send is an ordinary edge and is followed. Event text is untrusted: cut to 120 characters, shown only after validating bech32 form; otherwise "unreadable receiver".

8. **verify.** The Cosmos-side rows count in the sum. The note naming the `ethm1…` account stays only when the Cosmos read hit the page cap, failed, or was not made under `--offline`; it then says which.

9. **Storage.** New tables (store v26): `cosmos_txs(chain, address, tx_hash, height, payload, fetched_at, PRIMARY KEY(chain, address, tx_hash)) WITHOUT ROWID` holds the parsed rows of one transaction for one account as JSON (with their IBC details and staking count), so a later run reads only newer pages and the trace finds a leg's channel and chain by hash; `cosmos_reads(chain, address, state, detail, fetched_at)` keeps how the last read went (read, cut, failed), so `verify` and the trace say it under `--offline`. The rows themselves also go to `transfers` with the rest of the history, so `--offline` needs nothing else. The upgrade drops the `fetched` records of `xrplevm` (stored EVM rows stay), so the next read takes the Cosmos side in. Channel client states and denom traces go to the HTTP cache (30 days).

10. **Pacing and caps.** 0.5 s between requests; 10 pages × 100 per query per address per command (2,000 transactions); a capped read says "older Cosmos-side moves not read (cap)". Per-command reads of channels and denoms are not capped (13 channels, a handful of denoms).

## Risks

- The REST provider is one company's public endpoint without published terms or limits; pacing is conservative and the README names it as the data source. Other chain-registry providers (Cumulo, Polkachu) are not used by default.
- Pruned nodes may drop old transactions from the tx index; an empty answer for an old account is then incomplete. If `total` is 0 while the chain balance and the EVM history disagree, `verify` keeps the note.
- Event formats differ across ibc-go versions; decoding is by event and attribute names seen live (exrpd 11.5.0) and tolerant: an unknown shape gives a note, not a row.
