# HANDOFF — add-incident-address-labels

Branch `feat/incident-address-labels` off main 61dcf4e. Find commits by message ("add-incident-address-labels N.N").

## Proposal (2026-11-28)

Owner picked "LE-listed addresses → labels/risk" over 4.9 XRP, 4.23 ICIJ and 4.19 Chainabuse. Input: the 4.15 live check (Binance 628, Bybit 51, Harmony 255 FBI-cited addresses unlabelled in the owner's database; Stake 33 already in `os-us_fbi_lazarus_crypto`). `openspec validate --strict` passes; tasks 1.1–4.3 open. Waits for the owner's go.

Owner said "Так, починай" 2026-11-28.

## 1.1 Rows (2026-11-28)

`hacks.le_rows()` / `le_rows_for()`: address → `hacks-le` rows with `bulk.imported_rows` columns plus `incident`, `role`, `basis`, `dprk`; built once from the catalogue. `labelling_source()` (block source = a `law-enforcement`/`court` source, not `labels: false`), `dprk_by_law()`, `short_role()` (role up to `;`), `source_short()` (source title up to `:`). Optional block field `labels` (bool) validated; `BLOCK_FIELDS` replaces the ("source", "role") skips. `hacks-le` added to `NO_LINK_DATASETS`.

Roles checked, all attacker-side: binance-2026 "holding or held stolen assets (FBI)", bybit-2025 "operated by or closely connected to TraderTraitor (FBI)", stake-2023 "received the stolen funds (FBI)", harmony-2022 "contained or continue to contain stolen assets (FBI); …". Rows: binance 628, bybit 51, harmony 255, stake 33 = 967, all `dprk` true.

Selftest section 218 (8 checks); 1873/0.

## 1.2 Lookup (2026-11-28)

`bulk.imported_rows` appends `hacks.le_rows_for(address)` (sorted by strength, then dataset; `hidden` from the hide list), also when no labels database exists. `LIST_ORDER["hacks-le"] = 6`. `lookup_imported` writes the source of a `hacks-le` row as "<source title>, <page url> (ChainRecon hack catalogue, checked <date>)" — never "downloaded" — and adds `url` and `incident`. Licence text `hacks.LE_LICENCE`.

Section 182's fixture block now carries `"labels": false`: under this change a law-enforcement block labels, and that section tests the context-only incident line.

**Reference cases re-accepted early** (otherwise selftest 74 fails from 1.2 on): `refresh_reference_cases.py --expect bybit-2025 ronin-2022 dmm-2024`. Bybit: the three 10,000 ETH recipients 0x09278b36…, 0x0e8c1e28…, 0x140c9ab9… are PSA addresses — now 🔴 with the hacks-le name, type scam, three `attribution` findings; tree shape and amounts unchanged (the trace still continues past them). Ronin and DMM byte-identical. Task 3.2 re-checks after 2.1/3.1.

Selftest section 219 (6 checks); 1879/0.

## 2.1 Risk (2026-11-28)

`risk.official_entries`: a non-hidden `hacks-le` row gives `dprk` (when its row's `dprk` flag is set) and `hack`, both with the row's `basis`, e.g. "FBI/IC3 PSA I-022625-PSA: Bybit (operated by or closely connected to TraderTraitor (FBI))". `risk.LE_DATASET`. Design decision 5 corrected: `risk.ordered` keeps one entry per category, so several incidents on one address show the first.

`label 0xf03AfB…F0b1` now: risk 100/100 — dprk (FBI/IC3 PSA …), hack. The counterparty check needed no change: it asks `labels.risk_categories` for every counterparty.

Selftest section 220 (5 checks); 1884/0.

## 3.1 Outputs (2026-11-28)

Cited catalogue rows carry `labels` (true for a law-enforcement/court block, false for known.json and other blocks). `hacks.describe`, `tie_text` and the HTML tie add "— labelled (law-enforcement source)" (`hacks.LABELS_NOTE`). `hacks.CONTEXT_NOTE` replaces "an incident is context: it adds no label and no risk" in `labels why` and `hacks show`; `CASE_NOTE` and the `hacks` command help say law-enforcement and court citations label (dataset hacks-le). `hacks show`: Link column "cited · labels"; JSON rows have `labels`. Old checks in sections 181/182 now match the new note.

Selftest section 221 (6 checks); 1889/0.

## 3.2 Reference cases (2026-11-28)

`refresh_reference_cases.py --expect bybit-2025 ronin-2022 dmm-2024` after 2.1 and 3.1: all three expected.json byte-identical to the versions accepted in 1.2 (git shows no change). Bybit's diff against main stays the one in 1.2: three PSA recipients (0x09278b36…, 0x0e8c1e28…, 0x140c9ab9…) labelled scam with the hacks-le name and three `attribution` findings; tree, amounts and facts (fan-out, reaches-any) unchanged. Selftest section 74 passes.

## 4.1 Live check (2026-11-28, owner's labels and transfers databases, no network)

`labels.lookup` over all 967 cited addresses: 0.2 s; building the index: 75 ms. Shown label per incident: binance-2026 628 hacks-le, bybit-2025 51 hacks-le, harmony-2022 255 hacks-le, stake-2023 33 `os-us_fbi_lazarus_crypto` (the FBI list names a holder, so it wins the tie as designed; categories the same). Every one scores 100 with `dprk` and `hack`. Samples per chain (binance btc/eth/sol, bybit eth, harmony btc/eth, stake bsc/btc/eth/polygon) all checked.

`labels why 0xf03AfB…F0b1` (Bybit): hacks-le row "shown" with the PSA page, incident line "… per https://www.ic3.gov/PSA/2025/PSA250226 — labelled (law-enforcement source)", risk 100 — dprk (FBI/IC3 PSA I-022625-PSA: Bybit (…)), hack.

`--offline profile 0x47666Fab…86E2 --chain eth` (Bybit's first-hop address, not itself in the PSA; 42 stored transfers, ETH key loaded from `zsh -ic` but no request made): top counterparties are 🔴 PSA addresses with the hacks-le name. `--offline report` of the same address (2.3 s): assessment signals "sent to DPRK-attributed" — 390,007.51 ETH to 41 PSA wallets — and "received from DPRK-attributed" — 271.58 ETH from 1; risk 100. Before this change the same report had no DPRK signal. The report files written to ~/chainrecon-reports were removed after the check.

No address outside the PSA list with its own stored history pays a cited address with value above zero except 0x47666Fab… (owner's store: zero-value poisoning rows into 0x51e9…135d only).

## 4.2 Docs (2026-11-28)

README "Hack incidents": what labels (law-enforcement/court blocks → `hacks-le`, ranking, risk, how to hide) and what stays context; the usage-policy paragraph. `openspec/docs/architecture.md`: `hacks.py` layer line, lookup order item 2, the Hack incidents paragraph, resource limits (index ~75 ms). `ЛОКАЛЬНІ-ЗМІНИ.md`: the change in Ukrainian with the live numbers.

## 4.3 Full checks (2026-11-28)

- `PYTHONPATH=src .venv/bin/python3 selftest.py` under `env -i` (PATH and HOME only, no API keys): 1889 passed, 0 failed.
- `openspec validate add-incident-address-labels --strict`: valid.
- `openspec validate --specs --strict`: 26 passed, 0 failed.

All tasks 1.1–4.3 done.

## Next

Archive the change (sync specs: hack-incidents, risk-scoring, address-labels) and merge `feat/incident-address-labels` into `main` when the owner asks.
