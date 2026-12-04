# Tasks

## 1. Reading Axelarscan

- [x] 1.1 `fetchers/axelarscan.py` (host kept there, no env override): `searchGMP` by `txHash` / `messageId`, 2 req/s, errors named; `axelar.py`: follow the hub hop both ways, state, amounts (decisions 1–4, 8). Verify: selftest with recorded answers — XRP payment 99FA7EA4…1E24 gives arrived on XRPL EVM in 0x589ca535…2430, 11.8 XRP; payout 9257CEBF…783F gives sender 0x16a4…f316 on XRPL EVM in 0x94f452bd…87e6 (the payout already in tools/fixtures/axelar); a `called` message gives on its way; an error body gives no answer and nothing stored.
- [x] 1.2 `store.py` v29: `axelarscan_messages`; final states reused, pending asked again after an hour, `--offline` from the store, cap 50 per command (decisions 6, 7). Verify: selftest — second run makes no request for an arrived leg; a pending leg older than an hour is asked again; offline contacts nothing; 60 legs → 50 looked up, 10 shown as cap; upgrade from v28 keeps every table.

## 2. Into the trace

- [x] 2.1 Second line under each Axelar leg in trace and in the link finding (its `lines`, `follow`, `axelarscan`), so reports, export and case files carry it; the step trace and the page show no Axelar legs today and stay as they are; XRPL payout follow command from the Axelarscan sender; mismatch line; group counts (decision 5, 7). Verify: selftest — `trace rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk --chain xrp --direction in` offers `chainrecon trace 0x16a4e49030e2d07d1d58590533651b761841f316 --chain xrplevm --direction in`; a receiver mismatch shows both and keeps the chain-data command.

## 3. Checks and docs

- [ ] 3.1 Live check: `trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`, `trace 0x16A4E49030E2D07D1D58590533651b761841f316 --chain xrplevm`, `trace rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk --chain xrp --direction in`; then the same with `--offline`. Verify: lines and request counts in HANDOFF.md.
- [ ] 3.2 Docs: `README.md` (Axelar section, roadmap line removed), `openspec/docs/architecture.md` (host, store v29), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: host, what is sent, cap and what stays unread named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-axelarscan-legs --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
