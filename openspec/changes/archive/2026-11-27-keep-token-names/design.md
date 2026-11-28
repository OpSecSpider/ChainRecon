# Design

## Context

- **Rows.** EVM token rows (`chains._token_row`) carry `name` from Etherscan `tokenName`; TRC-20 rows (`fetchers/tron.py`) carry `token_info.name`; TON jetton rows (`fetchers/ton.py`) carry the jetton's `name` and `flagged` (TonAPI's scam mark). Solana rows carry no name.
- **Store.** `transfers` has `symbol` and `contract` but no `name` or `flagged`; `store.save` drops them, `store.load` returns rows without them. The row id hashes chain, hash, from, to, symbol and value, not the name, so a re-read row replaces its stored copy in place.
- **Consumers.** `spam.verdict(chain, contract, symbol, name, flagged)` is called by `chains.token_holdings`, `chains._token_counter` (paging), `steptrace.classify`, `drain._history`. Each reads `r.get("name")` and `r.get("flagged")`; a stored row gives `""` and `False`.
- **Incremental reads.** A stale EVM or Tron record with a `newest_block`/`newest_ts` is extended from that point (`chains._extend`); its stored older rows are returned from `store.load`. A record without them is read from the top.
- **Owner's store (2026-11-27):** version 14, 1,997 token rows, 789 contracts, all Ethereum; 3 token fetch records.

## Goals / Non-Goals

**Goals:** one junk verdict per token whatever the read path; names filled for stores written before, without deleting rows.

**Non-Goals:** a token-info lookup; names for Solana; new outputs showing names.

## Decisions

### 1. A table per contract, not a column per row

`token_meta (chain TEXT, contract TEXT, name TEXT, flagged INTEGER, seen_at INTEGER, PRIMARY KEY (chain, contract)) WITHOUT ROWID`.

A name belongs to the contract. A column on `transfers` would repeat it on every row and leave a contract's older rows nameless when only new blocks are read; one row per contract is filled by the first read of any address holding the token and serves all its rows. Rejected: a `name` column on `transfers` (larger, and old rows stay empty until each is re-read).

Contract keys are stored lower-case, as `transfers.contract` is (Tron contracts are lower-cased by the fetcher too).

### 2. Writing

`store.save` upserts one `token_meta` row per distinct contract in the rows it saves, in the same transaction:

- a non-empty name replaces the stored one (latest read wins); an empty name never erases a stored one;
- `flagged` is set by the latest read that gives it (TON); sources that never flag (Etherscan, TronGrid) leave a stored flag as it is;
- names over 1,000 characters are cut to 1,000 (bounds the table; junk detection looks at the text, and real names are short);
- `seen_at` is the save time.

### 3. Reading

`store.load` (all three forms: one contract, `*`, native) left-joins `token_meta` on `(chain, lower(contract))` and sets `name` when non-empty and `flagged: True` when set. Native rows have no contract and get neither. `_extend` and every stored read then return what a network read returns.

### 4. Upgrade (store version 15)

Create the table. Then, so that existing token histories get names without deleting anything, every token fetch record (`fetched.asset != ''`) gets `fetched_at = 0`, `newest_block = NULL`, `newest_ts = NULL`: it is stale, and its next online read starts from the top (the existing "older record" path) instead of extending from the stored newest block. That read's rows replace their stored copies in place (same row id) and write `token_meta`. Rows outside the re-read window keep their place and get a name as soon as their contract appears in any later read.

Rejected: deleting token rows and records (as versions 4–9 did for other chains) — it loses what `--offline` and reference cases read until the network is back. Rejected: no upgrade step — incremental reads would only ever see new blocks, so a quiet junk token would never get a name.

`--offline` before that re-read: rows are judged by symbol as today; nothing is fetched.

### 5. Untrusted text

Names are attacker-controlled, like symbols. Nothing new reaches output: no command or page prints a token's name; `spam.verdict` quotes only what its patterns matched (a link of letters, digits, dots and dashes, a handle, a bait word), and the `tokens` table prints reasons and symbols through `untrusted.rich`. Stored rows now carry `name` into the step-trace JSON exactly as network rows already did; the page does not show it. Selftest checks `tokens --all` from the store on a name and symbol with HTML and rich markup.

### 6. Size and speed

One small table; about 800 rows for the owner's store. The join is on the primary key; selftest checks a stored read of 5,000 rows is not measurably slower (recorded in HANDOFF.md, not asserted).
