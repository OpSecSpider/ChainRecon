# Proposal

## Why

The owner asked on 2026-12-05 for a review of the web UI against Chainalysis Reactor and TRM Forensics, and agreed with every point of it.

Above the graph the page now stacks four bands before the view tabs: the header, a search row of 7 controls (address, chain, asset, mode, direction, depth, grouping), 10 buttons in two rows (Investigate, Undo, Fit, Save investigation, Open, From a case…, Case file, Gephi, GraphML, CSV) and 8 legend chips; then 6 view tabs. In an 800 px high window the graph gets less than half the height. Reactor and TRM give the graph nearly the whole screen: a search on top, tools as a few icons or menus, details in a side drawer, the category legend on demand.

Two of the six tabs (*Poisoning*, *Was I drained?*) are checks for a victim, not steps of an investigation. The *Flow patterns* banner sits over the graph.

## What Changes

- **One toolbar row.** The search row keeps address, chain, asset, mode and *Investigate*. Direction, depth and grouping move into a **⚙ trace settings** popover next to *Investigate*; the button shows a short summary of non-default settings (e.g. "← in · depth 4") so nothing is hidden silently.
- **Menus instead of button rows.** **File ▾** holds *Save investigation*, *Open* and *From a case…*; **Export ▾** holds *Case file*, *Gephi*, *GraphML* and *CSV*. **Undo** and **Fit** move to the graph's corner controls next to zoom and ⌖.
- **Legend on demand.** The 8 chips become a **Legend** button in the graph's corner that opens the same chips as a small panel; every node's tooltip already names its category. The status line ("4 addresses · 3 transfers · …") stays, moved into the tab row.
- **Victim checks apart.** *Poisoning* and *Was I drained?* move out of the investigation tabs into a **Checks ▾** menu in the tab row; the view tabs left are *Flow graph*, *Assessment*, *Timeline*, *Who sent funds here*. Links with `tab=check` or `tab=poison` still open those views.
- **Flow patterns folded.** The banner becomes a one-line chip ("◇ 1 flow pattern") in the graph's corner that expands on click.

Nothing is removed: every action, its id, title and keyboard reach stay. Investigation links (`/?address=…&direction=…&depth=…&tab=…`) keep working.

Not in scope: the Transfers table (change `add-transfers-sorting`), the side panel's Overview cards, exports' content, the CLI.

**Network, keys, files, dependencies, caps:** none. No web route changes; the page still loads nothing from outside.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `web-appearance`: toolbar in one row with File / Export / Checks menus and a trace-settings popover; legend and flow patterns on demand; graph controls gain Undo and Fit.

## Impact

- Code: `src/chainrecon/web/index.html` only; `selftest.py` (static checks on the page and the existing button checks).
- Docs: README *Web UI* section (button names), `ЛОКАЛЬНІ-ЗМІНИ.md`.
