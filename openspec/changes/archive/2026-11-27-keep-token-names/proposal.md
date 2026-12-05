# Proposal

## Why

A token's junk verdict (`spam.verdict`) reads its symbol **and its name**: link bait ("USDT - usdtunlock.com"), bait words ("claim", "airdrop"), domains on the phishing lists (`add-phishing-domains`, `add-scamsniffer-domains`). On TON it also reads the indexer's scam flag. The fetchers give both (Etherscan `tokenName`, TronGrid `token_info.name`, TonAPI jetton metadata and `scam`), but `transfers.sqlite` keeps neither: the `transfers` table has a `symbol` column and no `name` or `flagged`, and `store.load` returns rows without them.

So the same history gives two answers. Read from the network, a token named "Visit usdtunlock.com to claim" is junk; read again from the store within 24 hours, with `--offline`, or as the stored part of an incremental read, its name is empty and only the symbol is judged. Found while building `add-phishing-domains` (2026-11-27) and left for its own change. It reaches:

- `tokens` / `token_holdings`: junk tokens shown as holdings, priced if their symbol matches nothing;
- the step trace (`steptrace.classify`): `fake_token` noise not set, so bait rows are shown;
- `drain`: junk token rows counted into a sweep;
- EVM and TRC-20 token paging (`_token_counter`): junk rows from the stored part count toward `--limit`.

The owner's store holds 1,997 token rows of 789 Ethereum contracts (2026-11-27), all without names.

## What Changes

- **Token names and scam flags are stored.** A new table `token_meta (chain, contract, name, flagged, seen_at)` in `transfers.sqlite`, one row per token contract, written with every save of token rows. A name is a fact about a contract, not about a transfer, so it is stored once, and a later read of any address holding the token fills it for every stored row of that contract.
- **Stored reads return them.** `store.load` joins `token_meta`, so rows from the store carry `name` and `flagged` as a network read does. Every consumer of `spam.verdict` gives the same answer for the same history, online, stored or `--offline`.
- **Stores written before are refreshed, not deleted.** The upgrade (store version 15) marks every stored token history as stale and to be read from the top, so the next online read of it reads it again and fills names; no rows are deleted, and `--offline` keeps working on the old rows (judged by symbol, as today, until read again).
- **Names stay untrusted text.** Stored as given (capped at 1,000 characters), escaped in HTML, neutralised in CSV, as token symbols already are.

Not in scope: names of native coins (they have none); fetching names from a token-info endpoint (Etherscan's is a paid plan); showing the name in new places (outputs that already show it keep doing so); Solana (its rows carry no token name today).

Affected: `store.py` (table, upgrade, save, load), `chains.py` (nothing beyond what the store returns, checked by selftest), README "Local store" paragraph, `openspec/docs/architecture.md` (the `transfers.sqlite` tables), `ЛОКАЛЬНІ-ЗМІНИ.md`. CLI commands affected in output only: `tokens`, the step trace (web UI), the drain check, and everything that pages token history. No network host, API key, dependency or new file under `~/.chainrecon`; `transfers.sqlite` grows by one small table (about 800 rows for the owner's store). No graph walk or whole-history download is added. New spec: `token-names`.
