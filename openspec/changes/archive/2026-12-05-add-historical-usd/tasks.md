# Tasks

## 0. Before

- [x] 0.1 Merge `main` after `add-transfers-sorting` is merged there (this change switches its USD column and sort).

## 1. Prices

- [x] 1.1 `day_prices` table in cache.sqlite, read and kept (decision 3); NULL retried after 24 h; `--fresh` keeps, `--offline` reads only. Verify: selftest on a temp cache.
- [x] 1.2 Batch historical lookup: keys, UTC days, batches of 100, cap 10 (env 1–50), 429 stops, wider second ask marked approximate (decisions 1, 2, 4). Verify: selftest with the fetcher stubbed — request count, nothing but keys and days in the query, cap note.

## 2. Listing and panel

- [x] 2.1 `usd=historical` → `usd_at` per row and group, sort by it, 400 on a bad value (decision 5). Verify: selftest — the 2018/2025 ETH order, unknown last.
- [x] 2.2 Panel switch *USD: today / on the date*, ≈ marks with the tooltip, cap note. Verify: browser pane on 0xfa3f…6c49 — online once, then offline from the cache.
- [x] 2.3 Live check (one listing, ≤ 10 requests): prices of a few days against DefiLlama's own page; record in HANDOFF.

## 3. Checks and docs

- [x] 3.1 README, `openspec/docs/architecture.md` (table, cap), `openspec/docs/security.md` (what reaches coins.llama.fi), `ЛОКАЛЬНІ-ЗМІНИ.md`.
- [x] 3.2 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-historical-usd --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
