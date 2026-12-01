# HANDOFF — fix-tokens-cut-note

Branch `fix/tokens-cut-note` off main dffb41a. One commit per task (find by message: "fix-tokens-cut-note 1.1", "1.2", "2.1, 2.2", "2.3").

## Done

- 1.1 `chains.history_record` (any read: `_READS`, then the store); `_READS` keeps every record; `history_cut` and `history_stopped` (neither cut nor complete) on top. Selftest section 255.
- 1.2 `cli.tokens`: limit-stop line from `chains.limit_note` where the cut line would be (cut wins); `--limit` (default 1000, min 1). Selftest section 256.
- 2.1 Live (below). 2.2 Docs: README (paragraph after the empty cases), architecture.md, ЛОКАЛЬНІ-ЗМІНИ.md.
- 2.3 Checks: selftest **2141 passed, 0 failed** (offline, `env -i`, no keys; main was 2124/0); `openspec validate fix-tokens-cut-note --strict` and `openspec validate --specs --strict` (29/29) pass.

All tasks done. Next: archive, sync evm-history, merge into main when the owner asks.

## Live (2026-11-30, owner's free key, `--fresh`)

- Binance Plasma 0x31a1dbdef674c859eb5539df72755ba94ce002e8: "⚠ read the latest 1,000 token transfers, back to 2026-11-30 — older ones not read (the read stops at --limit)", then the empty-case line.
- Same, `--limit 3000`: "read the latest 3,979 token transfers, back to 2026-11-30" — the record's rows are every row of the pages read; the limit counts only rows that count. The wallet moves thousands of USDT0 a day, so the date stays on the same day.
- Ceffu 0x5d87f3b8fe3f0e4a18694d80806e09dc3a4f710a: whole history read, no warning, table unchanged (121,126.54 USDT0 ≈ $121.0K).

## Seen, not fixed

- The note's N is rows read (incl. dust/fake rows and page overshoot), not the `--limit` value; correct but can look larger than the limit.
