# Proposal

## Why

Seen during add-more-free-evm-chains (live check, 2026-11-30): `tokens` on Binance's Plasma wallet printed "No token transfers found for this address on this chain." although 1,000 USDT0 transfers had been read. They were all outgoing, so the net of every token in the read part was ≤ 0 and `chains.token_holdings` returned an empty list — the same empty list it returns when no transfer was read at all. The message then states something false: transfers exist, the read part just leaves no positive balance (older incoming transfers sit outside the read window, or everything received was sent on).

The same empty list also comes back on Bitcoin, Litecoin and Dogecoin, which have no tokens at all; there the message is misleading too.

## What Changes

- **`chains.token_summary(address, chain, limit)`** returns the holdings together with how many token transfers were read and how many distinct tokens they touched. `token_holdings` stays and returns `token_summary(...)["holdings"]`, so `drain.py` and existing callers are unchanged.
- **`tokens` says which empty case it is:**
  - no token transfer read → the current line, unchanged;
  - transfers read, no token with a positive net → "Read N token transfers of K token(s); none leaves a positive balance in the part read (what came in was sent on, or came in before it)."; when the history was cut, the cut line already printed above it says why older transfers are missing;
  - a UTXO chain → "<Chain> has no tokens; `balance` and `trace` read its coin."
- No change when holdings exist, to the table, to spam hiding or to prices.

Not in scope: the case where every positive holding is spam and `--all` is not given (the table's caption already says how many are hidden); computing balances from token `balanceOf` calls.

Affected: `tokens` output only. No output format change for JSON/web (none shows this line).

**New network host:** none. **No new API key, no new dependency, no new files under `~/.chainrecon`.** **Caps:** unchanged.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: token holdings say why none are shown.

## Impact

`chains.py`, `cli.py`, `selftest.py`, `README.md` (if it quotes the message), `ЛОКАЛЬНІ-ЗМІНИ.md`.
