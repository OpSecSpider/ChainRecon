# Tasks

## 1. Page

- [ ] 1.1 Menu helper (decision 2): button + `role="menu"` popover, click/Enter/Space/arrows/Escape/outside click; *File* and *Export* menus built from the existing buttons with their ids. Verify: selftest — each id still present once, inside its menu; browser pane — every export downloads as before, Escape returns focus.
- [ ] 1.2 Trace settings popover with direction, depth and grouping; summary label for non-defaults (decision 3); links still fill them. Verify: selftest on the summary function through node; browser — `/?…&direction=in&depth=4` shows "← in · depth 4".
- [ ] 1.3 Graph corner: Fit and Undo with the zoom column; Legend button and panel; flow-patterns chip (decision 5). Verify: browser — legend in both themes, chip expands, nothing overlaps the corner buttons.
- [ ] 1.4 *Checks ▾* with Poisoning and Was I drained? (decision 4); status line in the tab row. Verify: selftest — `tab=check` / `tab=poison` still reach `showView`; browser — both views load from the menu and from a link.
- [ ] 1.5 Space check (decision 6). Verify: browser at 1280×800 — graph stage ≥ 70% of the window height; at 800 px wide the toolbar is at most two rows; screenshots before/after in HANDOFF.

## 2. Checks and docs

- [ ] 2.1 README *Web UI* (button and menu names), `ЛОКАЛЬНІ-ЗМІНИ.md`.
- [ ] 2.2 Full checks: selftest (offline, no keys, 0 failed), `openspec validate simplify-web-toolbar --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
