# Tasks

## 1. Page

- [x] 1.1 Light palette in `:root`, dark palette under `[data-theme="dark"]`, new variables for header, shadows, edges, node text and categories (decisions 1, 2, 4). Verify: selftest — no colour literal in the page outside the two variable blocks; each category's light value has ≥ 3:1 contrast against the light background, text ≥ 4.5:1.
- [x] 1.2 Graph, exposure rings, timeline and badges read colours from the variables; theme switch in the header, kept in `localStorage` `chainrecon.theme`, applied before first paint; switching redraws in place (decisions 2, 3). Verify: in the browser pane, an investigation on a known address in light, switch to dark and back — positions and side panel unchanged, no white-on-white lines or labels; reload keeps the choice; a cleared `localStorage` opens light.
- [x] 1.3 Header `🕸️ ChainRecon` (decision 5). Verify: browser pane screenshot.

## 2. Checks and docs

- [x] 2.1 Docs: README wording or screenshots that call the UI dark, `ЛОКАЛЬНІ-ЗМІНИ.md`.
- [x] 2.2 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-light-theme --strict`, `openspec validate --specs --strict`; HANDOFF.md with light and dark screenshots described.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
