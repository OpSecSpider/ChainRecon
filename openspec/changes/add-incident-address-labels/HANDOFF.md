# HANDOFF — add-incident-address-labels

Branch `feat/incident-address-labels` off main 61dcf4e. Find commits by message ("add-incident-address-labels N.N").

## Proposal (2026-11-28)

Owner picked "LE-listed addresses → labels/risk" over 4.9 XRP, 4.23 ICIJ and 4.19 Chainabuse. Input: the 4.15 live check (Binance 628, Bybit 51, Harmony 255 FBI-cited addresses unlabelled in the owner's database; Stake 33 already in `os-us_fbi_lazarus_crypto`). `openspec validate --strict` passes; tasks 1.1–4.3 open. Waits for the owner's go.

Owner said "Так, починай" 2026-11-28.

## 1.1 Rows (2026-11-28)

`hacks.le_rows()` / `le_rows_for()`: address → `hacks-le` rows with `bulk.imported_rows` columns plus `incident`, `role`, `basis`, `dprk`; built once from the catalogue. `labelling_source()` (block source = a `law-enforcement`/`court` source, not `labels: false`), `dprk_by_law()`, `short_role()` (role up to `;`), `source_short()` (source title up to `:`). Optional block field `labels` (bool) validated; `BLOCK_FIELDS` replaces the ("source", "role") skips. `hacks-le` added to `NO_LINK_DATASETS`.

Roles checked, all attacker-side: binance-2026 "holding or held stolen assets (FBI)", bybit-2025 "operated by or closely connected to TraderTraitor (FBI)", stake-2023 "received the stolen funds (FBI)", harmony-2022 "contained or continue to contain stolen assets (FBI); …". Rows: binance 628, bybit 51, harmony 255, stake 33 = 967, all `dprk` true.

Selftest section 218 (8 checks); 1873/0.
