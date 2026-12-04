# Design

## Context

add-xrpl-evm-axelar reads Axelar legs from chain data (`axelar.leg_for`): XRP Ledger memos, ITS `interchainTransfer` input, ITS `execute` payload. Each leg is stored in `axelar_links` and shown as a `link` finding. The other side is never checked. Live facts are in proposal.md.

## Decisions

1. **One endpoint.** `POST https://api.axelarscan.io/gmp/searchGMP` with a JSON body `{"txHash": <hash>}` or `{"messageId": <id>}` and `size` 10. Hashes are sent as found (0x-prefixed lowercase for EVM, uppercase hex for the XRP Ledger and the hub); both spellings were checked live. No other parameter is used; no search by address.
2. **Following a transfer.** From a source transaction: ask `txHash` → the message whose `call.chain` is the leg's chain; if its `executed.chain` is `axelar`, ask `txHash` = its `executed.transactionHash` → the message whose `call.parentMessageID` equals the first `message_id`; its `executed` is the arrival. From an arrival (ITS `execute` or an XRPL payout): ask `txHash` → the hub message; ask `messageId` = its `call.parentMessageID` → the source message (`call.chain`, `call.transactionHash`, `interchain_transfer.sourceAddress`). A direct message (no hub hop, older routes) is used as it is. At most 3 requests per leg.
3. **State.** `simplified_status` `received` → arrived; `failed` → failed; anything else → on its way, with the raw `status` shown. A transfer is arrived only if the last message of the chain of messages is.
4. **Amounts.** `interchain_transfer.amount` divided by `10**decimals` when `decimals` is given; for the XRP Ledger, drops (6). If neither is known, the amount is not shown.
5. **Shown next to chain data.** A second line under the leg: `Axelarscan: arrived on XRPL EVM in 0x589c…2430, 11.8 XRP` or `Axelarscan: sent by 0x16a4…f316 on XRPL EVM in 0x0302…61b2` or `Axelarscan: still on its way (status approved)`. When Axelarscan names another receiver or amount than the chain data, the line says so and the trace command stays the one from chain data. For an XRPL payout (where chain data names no sender) the Axelarscan sender gives the follow command, with the source "named by Axelarscan (Axelar's indexer)". Kind stays `link`, risk 0.
6. **Store.** Table `axelarscan_messages (chain, tx_hash, state, payload, fetched_at)`, one row per looked-up leg transaction. `arrived` and `failed` are kept for good; `pending` and `notfound` (Axelarscan held no message yet) are asked again when older than an hour, and under `--offline` or at the cap the older answer is shown; a request error is not stored. `--offline` uses only the store. Store v29 adds the table only.
7. **Cap and pace.** At most 50 legs looked up per command (counter separate from the 50 chain reads), at most 2 requests a second. A group of repeated legs looks up newest first and the line says `k of n confirmed by Axelarscan`; legs beyond the cap say they were not looked up (cap), and a new run looks up the next ones.
8. **Untrusted text.** Every string from Axelarscan is cut to 120 characters; an address is offered in a trace command only if it is valid on the named chain, as for memos.

## Risks

- Axelarscan is an indexer run by the Axelar team, not chain data; it may lag or miss a message. A missing answer is shown as "not found on Axelarscan", never as "did not arrive".
- The API is undocumented beyond "public routes"; if it changes shape or starts asking for a key, lookups fail with a note naming api.axelarscan.io and the chain-data leg is shown as today.
- Sending transaction hashes to a third party tells it which transfers were looked at; only hashes already public on chain are sent, and `--offline` sends nothing.
