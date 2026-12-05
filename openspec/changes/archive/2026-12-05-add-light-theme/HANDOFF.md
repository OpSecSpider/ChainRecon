# HANDOFF — add-light-theme

Branch `feat/light-theme`, `main` 1c18a26 merged in on 2026-12-05 (cd6cee1). Not pushed.

## Proposal (2026-12-05)

Owner asked for a light background in the web UI and `🕸️` instead of `🔎` in the header. Page before: dark `:root` variables plus ~65 colour literals in CSS/JS (white rgba strokes, graph font `#e8eef7`, edge halo `rgba(8,11,18,.85)`). Proposed: light default, dark kept behind a header switch (localStorage `chainrecon.theme`). Owner said go on 2026-12-05.

## Done (2026-12-05), one commit per task

- 1.1 (854c7c2) — light `:root`, dark `:root[data-theme="dark"]` with today's values; every CSS colour from variables (tints through `color-mix`); exposure ring filled with `style="fill:var(--x-…)"`. Selftest 329: same variable names in both blocks, text ≥ 4.5:1 and categories ≥ 3:1 against `--bg` in each theme, no colour literal in the CSS outside the blocks.
- 1.2 (f68d96b) — `themeColors()` reads `COLOR_VARS` from the computed style; `nodeLook`/`edgeLook` hold only colours and fonts; `recolorGraph()` updates nodes/edges by id; `setTheme()` stores and recolours; stored dark applied by a script in `<head>`. Selftest 330 (no colour literal anywhere outside the two blocks; nodeLook/edgeLook through node).
- 1.3 (3f19f1a) — `<h1><span class="mark">🕸️</span> ChainRecon</h1>`. The macOS glyph is pale grey and nearly vanished on the light header, so `.mark` has a thin `drop-shadow` from `--mark-edge` (transparent in dark).
- 2.1 (608008a) — README Web UI paragraph on the theme switch (no screenshot or "dark" wording existed); ЛОКАЛЬНІ-ЗМІНИ.md entry.
- 2.2 — selftest without keys 2863/0; `openspec validate add-light-theme --strict` valid; `openspec validate --specs --strict` 35/35.

## Browser check (preview `chainrecon-offline`, 0xfa3f…6c49 eth, depth 2, from the store)

- Light: light-grey page, white glass panels, dark node labels with a white halo, grey arrows, coloured category dots; legend, Overview ring and Timeline bars readable.
- Dark: identical to the old page.
- Switch with a node selected: positions identical (JSON compare), selection kept, 0 new network requests, edge and label colours changed.
- Reload after dark: opens dark (button ☀); `localStorage` cleared: opens light (button ☾).

## Next

Archive, sync the new `web-appearance` spec, merge into `main` and push when the owner asks.
