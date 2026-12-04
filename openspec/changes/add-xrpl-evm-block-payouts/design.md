# Design

## Context

add-xrpl-evm-cosmos-side reads an account's Cosmos transactions from cosmos-api.xrplevm.org (`ibc.read`). add-xrpl-evm-staking-rows turns staking, distribution and governance transfers inside those transactions into rows, and counts native undelegations and governance deposits as `pending`, because their payout comes without a transaction. Live facts are in proposal.md.

## Decisions

1. **Finding the blocks.** Two `block_search` queries per address against `https://cosmos-rpc.xrplevm.org`: `transfer.recipient='<ethm1>'` and `transfer.sender='<ethm1>'`, `order_by="desc"`, `per_page=100`, at most 5 pages each per command. `block_search` matches only block (finalize) events, never transaction events, so message rows are not found twice. The block header in the answer gives height and time.
2. **Reading a block.** `block_results?height=H` for each new height. Only `finalize_block_events` of type `transfer` are used. A `transfer` whose sender or recipient is the account gives a row (amount split by coin as in `_coins`; denoms that are not money, such as `poa`, are dropped). The kind comes from the module account on the other end through `MODULE_KINDS`: `gov` → `gov-deposit`, unbonding or bonded pool → `stake`, distribution → `reward`. Any other end gives a plain row with that address as the counterparty, which the trace can follow. At most 100 `block_results` per address and command, at most 2 requests a second (the cosmos-api limit, shared).
3. **Row identity.** A block row has the tx hash `block:<height>` and an id made of chain, height, event index and coin, so two refunds in one block stay two rows. The step trace and the page link it to the block's `block_results` answer on cosmos-rpc.xrplevm.org (the governance explorer's block page route was not found on 2026-12-04; task 2.1 checks it again in a browser and uses it if it exists). `is_cosmos_hash` stays as it is; block rows are recognised by the `block:` prefix.
4. **Incremental reads.** Table `cosmos_blocks (chain, address, height, payload, fetched_at)` holds each read block's parsed rows (an empty list too, so a block is not read again). Table `cosmos_block_reads (chain, address, state, top_height, detail, fetched_at)` holds `read | cut | failed` and the highest height searched. A later run pages down from the newest block and stops at the first page that reaches `top_height`. `--offline` uses only the store.
5. **The note.** If the block read for the address is `read`, the pending note is not given: payouts that already happened are rows, and those not yet due (an unbonding still maturing, a proposal still in voting) do not touch the balance either. If it is `cut`, the note says how many blocks were not read. If it is `failed`, the note keeps today's pending count and amount and names cosmos-rpc.xrplevm.org.
6. **Not payments.** Block rows with a module kind are `NOT_PAYMENTS` like the message rows (counted by `verify`, not counterparties). Plain block rows are ordinary transfers.
7. **Store v28.** Adds the two tables. Deletes nothing. Stored addresses have no block read yet, so their next online run reads the block events.

## Risks

- A busy account (a validator paid in many blocks) could need many `block_results` calls. The cap of 100 per command and the incremental store bound this; `cut` says so.
- The node may prune old block results one day. A failing `block_results` makes the read `failed`, with the note, and the next run asks again; the error is not stored as an empty block.
- `block_search` and `block_results` return block events only for heights the node indexed. If the index were reset, a later `block_search` would miss old blocks, but stored rows stay.
