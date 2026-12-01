# Tasks

## 1. Code

- [x] 1.1 `chains.history_record`; `_READS` keeps every record; `history_cut` on top of it (decisions 1, 2). Verify: selftest — record for a complete, a cut and a limit-stopped read, from `_READS` and from the store; `history_cut` answers unchanged on existing sections.
- [x] 1.2 `cli.tokens` limit-stop line and `--limit` (decisions 3, 4, 5). Verify: selftest — CliRunner output for a limit-stopped read (line printed, with holdings and with the empty-case line), a cut read (only the cut line), a complete read (no line); `--limit` reaches the read.

## 2. Checks and docs

- [ ] 2.1 Live check (owner's free key): `tokens` on Binance's Plasma wallet 0x31a1… shows the line; with a larger `--limit` the date goes further back. Verify: output in HANDOFF.md.
- [ ] 2.2 Docs: `README.md`, `docs/architecture.md` if it covers `tokens`, `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: wording matches.
- [ ] 2.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate fix-tokens-cut-note --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
