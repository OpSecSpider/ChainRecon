# Design

## Decisions

### 1. Keep every id

`#save`, `#open`, `#fromCase`, `#casefile`, `#exp-gexf`, `#exp-graphml`, `#exp-csv`, `#undo`, `#fit`, `#dir`/`#depth`/grouping selects and the `data-view` tabs keep their ids and handlers; only their place in the markup changes. Selftests that grep for them keep passing, and handlers need no rewrite.

### 2. Menus are plain buttons with a popover

A menu is `<button aria-haspopup="menu" aria-expanded>` plus a `<div role="menu">` of the existing buttons. It opens on click, Enter or Space; Escape, a click outside, or choosing an item closes it; arrow keys move between items. No library. Disabled items (e.g. *Save investigation* before a graph) stay disabled inside the menu.

### 3. Trace settings summary

The ⚙ button's label is empty for the defaults (→ out, depth 3, no groups) and otherwise lists what differs, so a changed direction is visible without opening the popover. Settings filled from a link open the investigation with that summary shown.

### 4. Victim checks

*Checks ▾* follows the four view tabs, before the status line (which fills the rest of the row, so on a narrow window the row wraps after the status rather than leaving *Checks* alone on a line), and lists *Poisoning* and *Was I drained?*. Choosing one shows its view exactly as the tab did (same `showView(v)`); while one is open the menu button is highlighted like an active tab. `tab=check` / `tab=poison` in a link call the same `showView`.

### 5. Graph corner

Bottom-right column: + − ⌖ ⟷ →← (today) plus Fit and Undo (↶, `aria-label` Undo) above them. Bottom-left: the scale, the Legend button and the flow-patterns chip; their panels open upwards and never cover the corner buttons.

### 6. Space check

Target: at 1280×800 the graph stage is at least 70% of the window height (today ~48%); at 800 px wide the toolbar still fits in two rows at most.
