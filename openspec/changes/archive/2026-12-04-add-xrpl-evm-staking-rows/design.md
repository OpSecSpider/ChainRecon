# Design

## Context

add-xrpl-evm-cosmos-side (`ibc.parse`) gives no rows for messages whose type starts with `/cosmos.staking.`, `/cosmos.distribution.` or `/cosmos.gov.` and only counts them for the note. It skips a transaction only when all its messages are `/cosmos.evm.vm.v1.MsgEthereumTx`. Live numbers in proposal.md.

## Decisions

1. **Rows from staking, distribution and governance messages.** For such a message, every `transfer` event in its group (same `msg_index`) whose sender or recipient is the account gives a row like a bank send, the other end being the module account. Kind by that module account (`module_address(name)`): `distribution` → `reward`; `bonded_tokens_pool`, `not_bonded_tokens_pool` → `stake`; `gov` → `gov-deposit`; any other → no kind (a plain transfer). Rows whose denom is not the chain's native coin or a known IBC denom (e.g. `poa`) are dropped — they are not money.
2. **No other events are used.** `withdraw_rewards`, `withdraw_commission`, `delegate`, `unbond` are not read for amounts: the `transfer` event is what moved the balance, and a reward sent to a separate withdraw address (`MsgSetWithdrawAddress`) then belongs to that address, as the chain records it.
3. **Not payments.** `reward`, `stake` and `gov-deposit` join `NOT_PAYMENTS` in `heuristics.py`: counted by `verify` and listed, but not counterparties in flow patterns, clusters or the trace's follow list.
4. **Module labels.** The distribution, bonded pool, not-bonded pool and gov module accounts are labelled from their derived addresses ("XRPL EVM distribution module (staking rewards)" and so on), method "derived from the module name", next to the fee collector and IBC escrows.
5. **The note.** `staking` in the parse result becomes `pending`: the count of `MsgUndelegate` (native denom only) and governance deposits (`MsgDeposit`, `MsgSubmitProposal` with a deposit) whose payout or refund comes without a transaction, with their summed amount. The note reads "N staking/governance move(s) settle outside transactions (X XRP); not counted". Votes and other coinless messages count nothing.
6. **EVM skip.** A message is an EVM message when its type ends in `.MsgEthereumTx`. A transaction made only of EVM messages is skipped; a mixed transaction keeps its Cosmos messages, as before.
7. **Store v27.** Deletes `cosmos_txs` and `cosmos_reads` rows of `xrplevm`, the Cosmos-side rows in `transfers` (`chain='xrplevm'` and a tx hash without `0x`), and the `fetched` records of `xrplevm`, so the next read rebuilds the Cosmos side with the new rules. EVM rows stay.

## Risks

- A chain whose bond denom is the native coin would show `stake` rows out with no matching row back at maturity: the note names those, so `verify`'s gap stays explained.
- Old payloads parsed under the previous rules would mix with new ones; the v27 delete avoids that.
