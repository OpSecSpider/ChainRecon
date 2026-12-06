# Tasks

## 1. Client and storage

- [x] 1.1 `labels/chainabuse.py`: `lookup`/`stored`, Basic auth with `CHAINABUSE_KEY`, storage and budget (decisions 1–4); `config` key, budget var, `SECRET_VARS`. Verify: selftest with a stubbed `requests.get` — the chainabuse-reports and network-access scenarios: no key → no request; stored answer → no request; 11th call in a month → stop before the request; 403 counted, not stored; the key never in output, errors or the database.
- [x] 1.2 `chainrecon chainabuse ADDRESS | --domain D [--refresh] [--all] [--forget] [--json]`. Verify: selftest on the text and JSON of a fixed answer (50 of N, losses, trusted counts, report links).

## 2. Labels, analyses, web

- [x] 2.1 Stored trusted reports as a `community` scam label, untrusted ones as a fact; text output, profile, case file (decisions 5, 6). Verify: selftest — label only with a trusted report and no stronger label; risk category scam only then; case file has links, no descriptions; graph exports have nothing from Chainabuse; `labels hide --dataset chainabuse` hides it.
- [ ] 2.2 `/api/chainabuse` (POST) and the Overview section with the button and the stored answer (decision 7). Verify: selftest — GET on the route is refused, profile carries the stored answer without a request; in the browser pane the button shows the budget and a description with markup shows as text.

## 3. Live check and docs

- [ ] 3.1 Live with the owner's key (via zsh -ic), spending at most 2 of the month's 10 calls: one known scam address with reports, then the same address again (stored, no call). Verify: HANDOFF.md — answer fields as documented, calls left.
- [ ] 3.2 Docs: README (key, section, terms note), `openspec/docs/architecture.md`, `openspec/docs/security.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-chainabuse-reports --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
