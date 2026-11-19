# Proposal

## Why

`update-labels` already downloads wallet-attribution, which carries the current Tether and Circle blacklists (~11k addresses on Ethereum and Tron, rebuilt from the issuers' own contract events with unfreezes applied), but throws them away: a freeze is not a label (decision 10 of add-open-attribution-sources, phase-4 item 4.11). So a case file only knows about a freeze when the live contract check runs for the subject; offline, when the check fails, and for every other address in the trace (counterparties, graph nodes, findings) the investigator never learns that the issuer has blacklisted it. Separately, the live check adds 40 points of risk to an address the issuer froze, although issuers also freeze victims' and exchanges' addresses (decision 10).

## What Changes

- `update-labels` keeps wallet-attribution's stablecoin-blacklist facts (issuer, token, chain, snapshot date) instead of skipping them, in the local label database next to the dataset they came from, replaced together with it. Its report line says how many it kept per issuer instead of "skipped N stablecoin freezes".
- A freeze fact is never a label: it sets no type, no risk and no trace decision, and never changes which label is shown.
- `chainrecon labels why ADDRESS` lists the freeze facts ("blacklisted by Tether (USDT on Tron) per wallet-attribution, snapshot 2026-10-01; not checked live").
- Case files (Markdown, HTML, JSON) show stored freeze facts for every address they show a label or provenance for, in a "Stablecoin blacklists" section; the subject's live check, when it ran, wins over the stored fact and a disagreement is shown ("listed on 2026-10-01, not frozen now").
- `investigate` guidance and the case file fall back to the stored fact when the live check could not run (offline, node unreachable), worded as a snapshot, not a live reading.
- **BREAKING (scores)**: the assessment signal "frozen by issuer" keeps its text but its weight goes from 40 to 0; risk scores of frozen addresses drop accordingly.
- GraphSense `black_list` tags stay skipped (historical, unfreezes not applied).

Affected: CLI `update-labels`, `labels why`, `investigate`, `assess`, `report`; web routes that return assessments and case files (same JSON, new `freezes` fields); output files: case files (MD/HTML/JSON). No new network host, API key or dependency; no new file under `~/.chainrecon` (a new table in the existing `bulk_labels.sqlite`).

## Capabilities

### New Capabilities
- `stablecoin-freezes`: what ChainRecon says about issuer blacklists (Tether, Circle) — where the facts come from, how they are worded and dated, how stored and live readings combine, and that they carry no risk.

### Modified Capabilities
- `address-labels`: new requirement "Freeze facts travel with their list" — the update report states the freeze facts kept from wallet-attribution instead of skipping them, apart from the label count.

## Impact

- Code: `src/chainrecon/labels/labels.py` (`_wa_rows`), `labels/bulk.py` (new `freezes` table, replace with the dataset, lookup, hide list), `labels/audit.py` (`evidence`, `provenance`), `freeze.py` (stored facts, wording), `assess.py` (weight), `report.py`, `investigate.py`, `cli.py` (`labels why`), `selftest.py`.
- Data: `bulk_labels.sqlite` gains table `freezes`; older databases gain it on open. Filled on the next `update-labels`.
- Docs: `openspec/docs/architecture.md` (Labels section), `ЛОКАЛЬНІ-ЗМІНИ.md`.
