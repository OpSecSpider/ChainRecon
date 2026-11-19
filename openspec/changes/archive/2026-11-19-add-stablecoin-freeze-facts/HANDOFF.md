# Handoff — add-stablecoin-freeze-facts

Phase-4 item 4.11 of the archived change `2026-11-19-add-open-attribution-sources`. Branch `feat/stablecoin-freeze-facts` (off `main` 4e339c6), not merged.

## State (2026-11-19)

All tasks done, one commit per step: proposal 2911446; 1.1 4a866a6; 1.2 2026c24; 2.1+2.2 60dd0a3; 3.1 76b0631; 3.2 df2681a; 3.3 20dcc87; 4.1+4.2 in the commit that adds this file. `openspec validate add-stablecoin-freeze-facts --strict` passes; selftest **452 passed, 0 failed** (venv with `.[web,pdf,labels]`).

- Storage: `bulk.freezes` table, `replace_dataset(meta, rows, freezes)`, `bulk.freezes(address, include_hidden)`.
- Import: `labels.WA_FREEZES`, `FREEZE_CHAINS`, `_wa_freezes`; `_wa_rows` returns `(rows, note, facts)`; fetchers may return a 4th item (facts) to `update()`.
- Wording: `freeze.stored`, `describe_stored`, `describe_history`, `combine` (states confirmed / history / snapshot).
- Owner decision 2026-11-19: `assess` "frozen by issuer" weight 40 → 0.
- Output: `audit.evidence()["freezes"]` / `labels why`; `report.collect` → `freeze_facts`, `label_evidence[…].freezes`, section "Stablecoin blacklists" (MD/HTML); `investigate` → `freeze_facts` and a snapshot step.

## Not done / next

- `update-labels` not run against a real `~/.chainrecon` (counts come from parsing the downloaded snapshot).
- Web UI shows case-file JSON as before; no dedicated blacklist panel.
- Freeze dates (contract logs) — Open Questions in design.md.
- Archived 2026-11-19 at the owner's request: `openspec/specs/stablecoin-freezes/spec.md` created (5 requirements); `address-labels` gained "Freeze facts travel with their list" (split out of "Updating imported lists", which would have exceeded the strict 500-character limit). Next: merge `feat/stablecoin-freeze-facts` into `main` when the owner asks.
