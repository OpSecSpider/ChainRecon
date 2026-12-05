# Proposal

## Why

The owner asked on 2026-12-05 to change the web UI's dark background to a light one, and to replace the magnifier emoji in the header (`🔎 ChainRecon`) with a spider web (`🕸️ ChainRecon`).

Today the page is dark only: `:root` in `web/index.html` sets `--bg:#080b12`, dark glass panels and light text, and about two dozen colours are written straight into CSS and JavaScript — 16 `rgba(255,255,255,…)` strokes and highlights, 6 dark shadows, the header bar `rgba(10,14,22,.5)`, and the graph's label colours (`font:{color:'#e8eef7'}`, edge labels with a dark `strokeColor`, edges `rgba(255,255,255,.18)`). Swapping `--bg` alone would leave white lines and white text on a white page.

## What Changes

- **Light theme is the default.** A light palette for `:root`: light background, white/near-white panels, dark text, borders and shadows tuned for a light page. Category colours (exchange, mixer, CoinJoin, sanctioned/scam, bridge, unknown, summary, group) keep their hue but are darkened where needed so text and node outlines stay readable on white (contrast ≥ 4.5:1 for text, ≥ 3:1 for node fills against the background).
- **No hard-coded dark colours left.** Every colour in CSS and in the JS that builds the graph, the exposure ring, timeline and badges is read from CSS variables (`getComputedStyle`), so the theme is defined in one place.
- **The dark theme stays as a switch.** A small button in the header (☀/☾) switches between light and dark; the choice is kept in `localStorage` (`chainrecon.theme`), like the panel width. Without a stored choice the page is light. The vis-network graph is redrawn with the new colours without reloading or losing the investigation.
- **Header: `🕸️ ChainRecon`** instead of `🔎 ChainRecon`.

Not in scope: colours of downloaded files (Gephi/yEd/CSV exports and case files keep their own colours), the CLI's terminal colours, following the operating system's `prefers-color-scheme` (light is the default the owner asked for).

**Network, keys, files, dependencies, caps:** none. The page still loads nothing from outside (`No external page resources`).

## Capabilities

### New Capabilities
- `web-appearance`: the web UI's theme (light by default, dark on request, remembered), colours from one place, readable category colours, header mark.

### Modified Capabilities
None.

## Impact

- Code: `src/chainrecon/web/index.html` only (CSS variables, inline colours, graph/ring/timeline colour reads, theme button); `selftest.py` (static checks on the page).
- Docs: README (screenshots or wording that says "dark"), `ЛОКАЛЬНІ-ЗМІНИ.md`.
