# Proposal

## Why

Follow-up left by add-xrpl-evm-axelar (README roadmap: "Axelar's own record of both legs of a transfer (Axelarscan)"). Today an Axelar leg is read from one side only:

- an outgoing transfer says "receiver named by the sender; arrival not checked" — we do not know whether the funds arrived, how much arrived, or in which transaction;
- a payout from Axelar's XRP Ledger account says "the XRP Ledger does not name the sender" and only shows the hub `message_id`, so a trace with `--direction in` stops there;
- an ITS arrival on an EVM chain names the sender from the payload, but not the source transaction.

Checked live on 2026-12-04:

- **`POST https://api.axelarscan.io/gmp/searchGMP` answers without a key** (JSON body, HTTP 200; 8 quick requests in a row all 200, no rate-limit headers). docs.axelarscan.io calls its routes "public routes" and states no keys, limits or terms.
- **Every transfer is two messages through the Axelar hub.** Source chain → `axelar`, then `axelar` → destination chain. The first message's `executed.transactionHash` is the hub transaction; `searchGMP {"txHash": <hub tx>}` returns both messages, and the second one's `executed` is the transaction on the destination chain. The second message's `call.parentMessageID` is the first message's id.
- **XRPL → XRPL EVM:** the arrival 0x589ca535…2430 on XRPL EVM is found by `txHash`; its parent `0x99fa7ea4…1e24` is the XRP Ledger payment from rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum to Axelar, `interchain_transfer` 11.8 XRP to 0xd2f641d990a132f5c20a0beacdd989c4a7030e14, status `executed` / `received`.
- **XRPL EVM → XRPL:** 0x16A4E49030E2D07D1D58590533651b761841f316's ITS call 0x030250e8…61b2 (message `…-3`, 0.001 XRP to rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk) went through hub tx d0c4adb2…8a48 and was paid out on the XRP Ledger in F3D340FF…03D0. Asking `txHash` F3D340FF…03D0 (the payout) returns the hub message, whose parent names the sender 0x16A4… on `xrpl-evm` and its transaction.
- **Fields used:** `status` / `simplified_status`, `message_id`, `call.chain`, `call.transactionHash`, `call.parentMessageID`, `call.returnValues.destinationChain`, `executed.chain`, `executed.transactionHash`, `interchain_transfer.{sourceAddress, destinationAddress, amount, decimals, symbol}`.

## What Changes

- **Both legs from Axelarscan.** For every Axelar leg the trace already shows (out, in, XRPL payout), ChainRecon asks Axelarscan for the messages of that transaction and follows the hub hop (at most 3 requests per leg). The leg then also says what Axelar's record shows: arrived (destination transaction, amount received), still on its way, or failed; for an arrival, the source transaction.
- **XRPL payouts name their sender.** A payout from rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw is matched to its hub message, whose parent names the source chain, sender and source transaction; the trace offers `trace <sender> --chain <chain> --direction in` when the chain is supported.
- **Kept apart from chain data.** Axelarscan's record is shown as "Axelarscan says …", a link from Axelar's indexer, never as a heuristic, label or risk. Where it differs from what the chain shows (a different receiver or amount), both are shown and the chain wins for the trace command.
- **Stored and capped.** Final answers (arrived, failed) are stored and reused, including under `--offline`; an answer still on its way is asked again after an hour. At most 50 Axelarscan lookups per command, separate from the 50 transaction reads; a group of repeated transfers looks up its newest legs first and says how many were confirmed.
- **New host:** api.axelarscan.io (keyless, only transaction hashes and message ids are sent).

Not in scope: Axelar messages that are not interchain transfers (contract calls), Axelar's own Cosmos chain beyond the hub hop, transfers through token contracts instead of ITS, any search by address (only by the transaction ChainRecon already found).

Affected: `trace`, step trace, `export` and the page on `xrp` and `xrplevm` (and any chain with Axelar labels) where an edge touches an Axelar address. No other chain data changes.

**One new network host, no API key, no new dependency.** Store version +1 (one new table, nothing dropped).

## Capabilities

### Modified Capabilities
- `axelar-bridge`: Axelarscan's record of both legs (arrival state and transaction, sender of an XRP Ledger payout).
- `network-access`: Axelarscan's GMP search, keyless.

## Impact

`axelar.py` (lookup, hub hop, leg text), new `fetchers/axelarscan.py`, `config.py` (host), `store.py` (v29: `axelarscan_messages`), `trace.py` / `steptrace.py` / `web/index.html` (extra line and link), `tools/fixtures/axelarscan/` (recorded answers), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
