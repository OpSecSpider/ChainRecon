# Handoff — fix-addressless-scripts

Branch `fix/addressless-scripts` off main dec74ba. One commit per task, not pushed.

## State

- 1.1 script types per backend (Esplora, Haskoin `pkscript`, BlockCypher `script_type`); selftest 273.
- 1.2 `transfers()` / `change()` take shares and fees over all inputs and outputs; selftest 274.
- 2.1 `script` is not a payment; profile, side panel, funder, web; selftest 275.
- 2.2 store v21 re-reads btc/ltc/bch/doge; offline and `/api/transfers` keep kind and type; selftest 276.
- 3.1 live check (below).
- 3.2 docs (README, architecture, ЛОКАЛЬНІ-ЗМІНИ with 4.4 and 4.1 closed); selftest 2301/0 without keys, validate --strict, specs 30/30. All tasks done; next: archive, merge, push on the owner's word.

## Live check, 2026-12-02 (no API keys)

| Command | Before | After |
|---|---|---|
| `verify 15kDhRAcpgsugmh6mQsTcCHdvbsuYncEEV --chain btc` | MISMATCH, received 44.62018456 vs 104.63018456 | VERIFIED, received 104.63018456, sent 85.48000000, both equal to mempool.space |
| `verify 15kDhRAcpgsugmh6mQsTcCHdvbsuYncEEV --chain bch` | — | VERIFIED, received 104.63007362, sent 85.48000000 (Haskoin) |
| `profile … --chain btc` | no line | "Without an address: From P2PK outputs: 2, total 60.01000000 BTC" |
| `funder … --chain btc` | first address funder | "funded from an output without an address (P2PK): 10.0000 BTC (2010-11-16)", trail stops |

The BCH address of 2026-12-01 (241 pre-fork spends to P2PK) is not in the earlier session's log by name, so it was not re-run. The outgoing case (pay only P2PK + change) is covered by selftest 274 only. No live address of that shape was found quickly.

BlockCypher (Dogecoin) keeps the derived P2PKH address of a P2PK key (checked on tx `f4184fc5…`); see design, Risks.
