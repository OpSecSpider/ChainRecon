# Handoff — add-cashfusion-detection

Branch `feat/cashfusion-detection` off main 35e646c. One commit per task, not pushed.

## State

- Owner said "Так, починай" 2026-12-02.
- 1.1 `coinjoin.detect(tx, chain)`: `cashfusion` rule (script exactly 39 bytes `6a0446555a0020…`, value 0, ≥ 2 inputs), bch tries cashfusion then equal-output, Wasabi/Whirlpool btc only; `_from_haskoin` keeps `pkscript` as `scriptpubkey` on OP_RETURN outputs; fixture `tools/fixtures/cashfusion/cbe2290b….json` (raw Haskoin); selftest 291.
- 1.2 `transfers`, `co_inputs`, `cluster` call `detect(tx, chain)` on every chain (None off btc/bch); `trace.coinjoin_steps` opened to bch; selftest 292 (rows, verify, trace, --offline, cluster).
- 2.1 `cluster._confidence` and `render.coinjoin_cluster_note` treat bch like btc; old section-268 check narrowed to the read cap; selftest 293.
- 2.2 store v24 drops bch transfers/fetched and bch common-input clusters without `seed_entity` (members too); section 290 version check relaxed to >= 23; selftest 294.
- 3.1 live check (below).
- 3.2 docs: README (BCH CoinJoins, cluster confidence, roadmap now names the CashShuffle gap), architecture (CoinJoin on Bitcoin Cash, store v24), ЛОКАЛЬНІ-ЗМІНИ, `licenses-third-party/electron-cash/` (LICENSE-MIT, NOTICE). selftest 2478/0 without keys, validate --strict, specs 32/32. All tasks done; next: archive, merge, push on the owner's word.
- Found in 1.1: a CashShuffle round where each player spends one coin is likely missed by `equal-output` (that input alone covers equal + change); design Risks updated, spec scenario fixed to the shape the rule does catch.

## Facts checked while proposing (2026-12-02)

- Marker source: Electron Cash (MIT) `electroncash_plugins/fusion/protocol.py` `FUSE_ID = b'FUZ\x00'`; `util.py` `tx_from_components` puts `OP_RETURN 04 FUZ\0 20 <session_hash>` as output 0 with value 0.
- Live (Haskoin): tx `cbe2290bc89db7c2264cd0fac6bb8c55de527e13c65be74eb8cf3acf3d917c42`, block 822,373: 63 P2PKH inputs (63 distinct addresses), 80 outputs, output 0 `6a0446555a00206cf5e6…4a19` value 0, no equal output amounts, so `equal-output` misses it.
- Owner's store: 4 BCH common-input clusters, 7 BTC (2 seeded).

## Live check, 2026-12-03 (no API keys; owner's store upgraded to v24, its 4 BCH clusters dropped)

Address `bitcoincash:qqqh5ua688vd63sm92hq4n0yr7f76exgnupp6erc6q` (input 0 of fusion `cbe2290b…`):

| Command | Result |
|---|---|
| `trace --chain bch` | one terminal step "CoinJoin (CashFusion, 1 tx) — trail obscured, not followed [heuristic: coinjoin] 0.0587 BCH"; no fusion output followed |
| `verify --chain bch` | received 0.05873633 and sent 0.05873633 BCH, both ✓ against Haskoin |
| `cluster --chain bch` | 1 address, confidence high, "skipped 1 CoinJoin transaction (heuristic: coinjoin)"; before this change the round would have joined its 62 other inputs |

CashShuffle: no live round found. Web search gave no txid, and the two news.bitcoin.com articles about large shuffles fail with an expired TLS certificate. The single-coin-per-player miss (design, Risks) stays unconfirmed live; covered offline only by the ten-input fixture of selftest 291.
