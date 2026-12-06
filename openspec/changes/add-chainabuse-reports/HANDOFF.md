# HANDOFF — add-chainabuse-reports

Branch `feat/chainabuse-reports` off `main` 35df8a5.

## Proposal (2026-12-05)

Owner added `CHAINABUSE_KEY` to ~/.zshrc and asked to write the key-gated work up as tasks. Facts from chainabuse.readme.io (API reference, getting started) and the Terms of Use PDF (text extracted locally): `GET /v0/reports`, Basic auth (key as user), ≤50 reports a call, free key 10 calls/month, terms "personal, non-commercial use", no sublicense. No call made with the key yet (budget). Waiting for the owner's go.

## Implementation (2026-12-05/06)

Started on the owner's "Так, починай"; `main` (94dbd4c) merged first. One commit per task. The network-access MODIFIED block was rewritten from the current spec (the Blockscout key and its scenarios kept, design decision 8).

- 1.1 `labels/chainabuse.py`, `CHAINABUSE_KEY` in `config.SECRET_VARS`; selftest 339.
- 1.2 `chainrecon chainabuse`; selftest 340.
- 2.1 community label, fact lines in `label` / `profile` / `trace`, case-file section, nothing in graph exports, `labels hide --dataset chainabuse`; selftest 341.
- 2.2 `POST /api/chainabuse`, `/api/profile` fields, Overview card; selftest 342. Checked in the browser pane against an `--offline` server on port 8768 with a temporary stored answer (deleted afterwards): description shown as text, button names the budget, a click POSTs and gets the stored answer back (offline: no request).

## Live check (task 3.1)

Calls spent this month: **2 of 10**, both recorded in `~/.chainrecon/chainabuse.sqlite`:

1. Accidental: a debug run during 1.2 ran in a shell where `CHAINABUSE_KEY` was set and asked `0x4444…4444` (a made-up address): 200, no reports. It went to a temporary CHAINRECON_HOME, so it was added to the real `calls` table by hand afterwards. Since then every local run unsets the key (`env -u CHAINABUSE_KEY`).
2. `chainrecon chainabuse 0x47666fab8bd0ac7003bce3f5c3585383f09486e2` (Bybit exploiter) via `zsh -ic`: 200, `count` 1, one report from a trusted contributor, category `OTHER_HACK`, created 2025-02-22, addresses on BTC / ETH / SOL / TRON. The same address again, upper-case: stored answer, no call. `chainrecon label` then shows the community label "Reported to Chainabuse (trusted): other hack" (type scam, risk 85) because no other source labels the address on this machine. The key is not in `chainabuse.sqlite`.

What the live answer looks like compared with the docs: a report here had no `description` and no `losses` keys, and `checked` was `null`. The code treats all three as optional. `addresses[]` lists every address the report names (here the first entry is another address), so a report is matched by the query, not by `addresses[0]`.

Calls left this month after the check: 8 (resets 2027-01-01).

## Full checks (task 3.3)

- `python selftest.py` without keys (every *_KEY unset): 2989 passed, 0 failed (new sections 339–342).
- `openspec validate add-chainabuse-reports --strict`: valid. `openspec validate --specs --strict`: 36/36.
- Not pushed. Next: archive, sync specs and merge into `main` when the owner says so.
