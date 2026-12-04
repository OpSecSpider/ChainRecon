# Proposal

## Why

Follow-up left by add-xrpl-evm-cosmos-side: `verify 0xD255ffeB30202A0049D65Ef4783c64675b65F3AF --chain xrplevm` (a validator, `ethm16f2ll6esyq4qqjwktm68s0ryvadktua0fk267l`) says MISMATCH — computed −173.17949117 XRP, chain 9.96 XRP, off by 183.13949117 — and blames "33 staking move(s) on the Cosmos side not counted".

Checked live on 2026-12-04 (cosmos-api.xrplevm.org, the store, explorer.xrplevm.org):

- **Rewards are the missing income.** The account's Cosmos transactions are 27 `MsgVote`, 6 `MsgWithdrawDelegatorReward`, 5 `MsgSend`, 2 `MsgEditValidator`. Each reward withdrawal has a `withdraw_rewards` event and a `transfer` from the distribution module `ethm1jv65s3grqf6v6jl3dp4t6c9t9rk99cd8u3272a` to the account; together 188.09751842 XRP. Votes and validator edits move no coins besides their fee (fees are already rows).
- **One EVM transaction is counted twice.** Tx 3C6F63CC… (2025-12-17, 4.95802725 XRP from 0xE3D3…4130, EVM hash 0x37e212e6…5d44) is listed by the explorer and is also stored as a Cosmos-side row: its message type is the older `/ethermint.evm.v1.MsgEthereumTx`, and the skip rule only knows `/cosmos.evm.vm.v1.MsgEthereumTx`.
- **Together they close the gap exactly:** −173.17949117 − 4.95802725 + 188.09751842 = 9.96000000.
- **Chain rules that shape the scope.** The bond denom is `poa` (XRPL EVM is proof of authority; `/cosmos/staking/v1beta1/params`), so delegations do not move XRP; unbonding time 604800 s. Governance deposits are in `axrp` (min 500 XRP, `/cosmos/gov/v1/params/deposit`); their refund or burn, like a matured unbonding, happens in the block's end events, not in a transaction, so tx search never returns it.

## What Changes

- **Coin moves inside staking, distribution and governance messages become rows.** A `transfer` event of such a message that pays or debits the account gives a native row, with its counterparty the module account and a kind by module: `reward` (distribution: rewards, validator commission), `stake` (bonded / not-bonded pools, only when the denom is the native coin), `gov-deposit` (governance module). Rows are counted by `verify` and shown in histories; module accounts are labelled ("XRPL EVM distribution module", …) and never followed as counterparties.
- **Messages that move nothing are no longer "not counted".** Votes, validator edits and the like give their fee row only and no note.
- **The note keeps only what tx search cannot show:** undelegations of the native coin (their payout comes at maturity without a transaction) and governance deposits (refund or burn without a transaction), with their count and the amount at stake.
- **Every `MsgEthereumTx` type is skipped**: a message type ending in `.MsgEthereumTx` (today `/cosmos.evm.vm.v1.` and the older `/ethermint.evm.v1.`), so EVM transactions are never counted twice.
- **Stored Cosmos-side reads are redone once.** Store v27 drops the stored Cosmos-side rows and reads of `xrplevm` (they lack reward rows and may hold doubled EVM rows); the next read takes them in again.

Not in scope: block end events (matured unbondings, deposit refunds) — would need the CometBFT RPC and a scan of blocks; unclaimed rewards (not in the balance); other Cosmos chains.

Affected: `verify`, `trace`, `profile`, `export`, step trace on `xrplevm` (reward rows, note text); `labels why` on module accounts. No other chain changes.

**No new network host, no new API key, no new dependency.** Store version +1 (deletes only; no new table).

## Capabilities

### Modified Capabilities
- `xrplevm-cosmos-side`: staking, distribution and governance coin moves as rows; all `MsgEthereumTx` types skipped; the note limited to moves without a transaction.

## Impact

`ibc.py` (parse, module accounts, note), `labels/labels.py` (module labels), `heuristics.py` (`reward`/`stake`/`gov-deposit` not payments in flow patterns), `store.py` (v27), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
