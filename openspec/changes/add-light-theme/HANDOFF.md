# HANDOFF — add-light-theme

Branch `feat/light-theme` off `main` 35df8a5.

## Proposal (2026-12-05)

Owner asked for a light background in the web UI and `🕸️` instead of `🔎` in the header. Page today: dark `:root` variables plus ~25 colour literals in CSS/JS (16 white rgba strokes, graph font `#e8eef7`, edge halo `rgba(8,11,18,.85)`). Proposed: light default, dark kept behind a header switch (localStorage `chainrecon.theme`). Waiting for the owner's go.
