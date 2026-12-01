# Proposal

## Why

Seen during fix-tokens-empty-message (live check, 2026-11-30): `tokens` on Binance's Plasma wallet 0x31a1… read 1,000 USDT0 transfers — the whole of its single read — and printed no warning that older transfers were left out. The read stops once `limit` (1,000) rows count; `_evm_list` treats that as "enough that matters: not cut, just not all of it", so the record has `cut` = False and `complete` = False. `cli.tokens` only warns when `history_cut` returns a record, i.e. at the `--history-pages` cap or a stuck cursor. Holdings are a net over the part read, so a read that stopped at the limit can show a wrong balance (or none) with no hint why — on exactly the busy wallets where it matters most.

`tokens` also has no `--limit`, so the user cannot read further even when told.

## What Changes

- **`chains.history_record(address, chain, asset_key)`** returns the record of the last read (this process first, then the store) whether or not it was cut; `history_cut` keeps its answer (the record only when cut).
- **`tokens` warns when the read stopped at the limit:** a read that is neither cut nor complete prints "⚠ read the latest N token transfers, back to YYYY-MM-DD — older ones not read (the read stops at --limit); holdings below are from that part" (counts and date from ChainRecon only). The cut line stays as it is and wins when the read was cut.
- **`tokens --limit N`** (default 1000, as now): how many token transfers that count are read.
- No change to holdings, the table, spam hiding, prices, the empty-case lines, or other commands.

Not in scope: the same note in `profile`, `trace`, case files and exports (they already show cuts; whether a limit stop belongs there is a separate question); Solana and TON token reads (no read record); computing balances from `balanceOf`.

**New network host:** none. **No new API key, no new dependency, no new files under `~/.chainrecon`.** **Caps:** unchanged (`--history-pages` still caps pages).

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `evm-history`: token holdings say when the read stopped at the limit; `tokens --limit`.

## Impact

`chains.py`, `cli.py`, `selftest.py`, `README.md`, `docs/architecture.md` (if it describes `tokens`), `ЛОКАЛЬНІ-ЗМІНИ.md`.
