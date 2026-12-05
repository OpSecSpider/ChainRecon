# HANDOFF — refresh-binance-por

Branch `chore/refresh-binance-por` off main ff8920a. One commit per task. Find them by message: "refresh-binance-por 1.1", "1.1, 1.2", "2.1, 2.2", "2.3".

## Done

- 1.1 `refresh_por.py binance --write` on 2026-12-01. The feed changed after the dry run: 585 listed, **169 new** (106 EVM, 17 TON, 11 BTC, 11 SOL, 10 LTC, 9 Tron, 5 DOGE; 11 custodied by Ceffu), 0 no longer listed. Listed-since dates: 158 on 2026-11-11, 1 on 11-12, 3 on 11-25, 1 on 11-29, 5 on 11-30, 1 on 12-01. The diff is 169 added lines and nothing else. Binance feed labels went from 415 to 584. `labels audit`: every address passes its checksum. It still reports 18 labels with no source, the same 18 as on main, so this change did not add them (the task wording "no labels without a source" assumed zero).
- 1.2 Selftest section 257: the 584/169 counts; every wallet added on 12-01 is an exchange with entity binance, self-published; one new wallet per chain looks up with the feed and fetch date; the EVM one is Ceffu-custodied. The 5 older curated names ("Binance 14 (hot wallet)" …) also carry the feed source, so the name check covers only the new ones. The scenarios "Wallet no longer listed" and "Network not read" are already covered by older sections (around line 1411; section 246, AVAXC).
- 2.1 Live (below). 2.2 `ЛОКАЛЬНІ-ЗМІНИ.md`.
- 2.3 Checks: selftest **2151 passed, 0 failed** (offline, `env -i`, no keys, full PATH; main 2141/0), `openspec validate refresh-binance-por --strict`, and `openspec validate --specs --strict` (29/29) all pass.

All tasks done. Next: archive, sync address-labels, and merge into main when the owner asks.

## Live (2026-12-01)

- `labels why` on ETH 0x0008557e…532b, BTC 16ftSEQ4…JYwe and TON UQAYTKop…sCdn gives "Binance reserve wallet (exchange)", entity Binance.
- `profile`: ETH 0x0008…532b has 0.0049 ETH and 3 transfers on 2017-09-02, with its counterparty also a Binance reserve wallet. BTC 16ftSE… has 0.0376 BTC and 386 transfers from 2017-12 to 2024-01, with its top counterparties Binance reserve wallets. TON UQAYTK… has 2.54 TON and 979 transfers from 2024-08 to 2025-08. The feed also lists long-idle wallets.

## Note on selftest counts

Run selftest with the full PATH (`env -i HOME=$HOME PATH="$PATH"`). With PATH=/usr/bin:/bin, sections that look for external tools are skipped: main gives 2109 instead of 2141.

## Seen, not fixed

- 122 EVM wallets appear only on unmapped Binance networks (AVAXC, zkSync Era, Scroll, opBNB, Manta, Ronin, Kaia …). Map AVAXC when Avalanche is read.
