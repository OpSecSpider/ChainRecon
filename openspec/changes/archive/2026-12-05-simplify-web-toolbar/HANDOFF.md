# HANDOFF — simplify-web-toolbar

Branch `feat/simplify-web-toolbar` off `main` 4435a34, `main` 4a14716 merged in first. Not pushed.

## Proposal (2026-12-05)

Owner asked for a UI review against Chainalysis Reactor / TRM Forensics and agreed with all of it: one toolbar row (File ▾, Export ▾, ⚙ trace settings), Undo/Fit to the graph corner, legend on demand, Poisoning and Was I drained? under Checks ▾, flow-patterns banner as a chip. Sibling proposals the same day: `add-transfers-sorting`, `add-historical-usd` (both merged before this one started).

## Done (2026-12-05, owner: "давай наступну задачу")

- 1.1–1.5 in `src/chainrecon/web/index.html`: `setupPop` / `closePop` menu helper (no library), File / Export / Checks menus and the ⚙ popover, `traceSummary` + `syncTraceSum`, Fit / Undo (↶) above the zoom column, `#gleft` corner with scale, Legend panel and the `#patChip` chip over `#patBanner`, status line in the tab row. Every old id kept. `showView` now marks only `.tabs > .tab[data-view]` (it used to clear `on` on the side panel's Overview/Transfers tabs too).
- Real ids are `#direction` and `#groupBy` (design text says `#dir`/grouping).
- Checks ▾ sits after the four tabs and before the status (design decision 4 updated): with it at the far right a narrow window left it alone on a third line.
- `[hidden]` needs `!important` on `.pop/.gpanel/.gchip`: `#legendPanel{display:flex}` otherwise showed the legend at load.
- selftest section 338 (static checks + `traceSummary` through node).
- 2.1 README *Web UI* (toolbar paragraph, File ▸ / Checks names), `ЛОКАЛЬНІ-ЗМІНИ.md`.

## Browser checks (server `chainrecon-offline-8767`, 0xfa3fcccb…6c49 eth depth 2 from the store)

| | before | after |
|---|---|---|
| 1280×800: graph stage height | 505 px = 63 % | 613 px = 77 % |
| 1280×800: toolbar / tab rows | 2 + legend row / 1 | 1 / 1 |
| 800×800: toolbar rows | — | 2 (tab row 3: status on its own line) |

- `/?…&direction=in&depth=4` → ⚙ shows "← in · depth 4" before Investigate.
- File menu: focus on the first item, ↓ moves, Escape closes and gives focus back to *File ▾*; outside click closes; Export menu stays inside the window.
- Export ▸ GraphML by keyboard (↓ ↓ Enter): `GET /api/trace?…&format=graphml` 200, "graph saved: …graphml"; Gephi, CSV and Case file through the menu save as before.
- Checks ▸ Poisoning shows the view and marks *Checks*; Flow graph clears it. `tab=check` link + Investigate → *Was I drained?* view, *Checks* marked.
- Dark theme: Legend panel and patterns list readable, nothing overlaps the zoom column.

- 2.2 full checks: selftest without keys 2936/0 (section 338: 19 checks), `openspec validate simplify-web-toolbar --strict`, specs 36/36.
- Commits: 1.1–1.5 48fa5d2, 2.1 bbdc2d4, 2.2 this one.

## Left

- Archive + sync the `web-appearance` spec, merge into `main` and push — on the owner's word.
