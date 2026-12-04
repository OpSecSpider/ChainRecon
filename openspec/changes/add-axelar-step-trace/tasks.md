# Tasks

## 1. Server

- [x] 1.1 `axelar.row_info` (decision 2) and `steptrace.annotate` adds `axelar` to Axelar rows from the store only (decision 1). Verify: selftest with stored legs — rfFc99's 99FA7EA4…1E24 row has the 12 XRP leg, "arrived on XRPL EVM in 0x589ca5…302430, 11.8 XRP" and follow `{xrplevm, 0xd2f6…0e14, out}`; a payout row of rhnu1 has follow `{xrplevm, 0x16a4…f316, in}` named by Axelarscan; both rows of 0x030250e8…61b2 carry the same leg; a Gas Service refund row has state `none`; an unread row has state `unread`; the listing makes no request.
- [x] 1.2 `GET /api/axelar` with its checks, and caps reset per request (decisions 3, 4). Verify: selftest — a hash not in the address's history, a non-Axelar row, a bad hash and another chain give 400 before any request; a stored leg answers without a request; an unread one makes one read and ≤3 Axelarscan requests and is stored; offline answers from the store; two `/api/trace` calls each get the full 50-read cap.
- [x] 1.3 `axelar.edge_lines`, `trace` prints from it unchanged, `build_graph` edge `axelar` (decision 6). Verify: selftest — CLI trace text of rfFc99 and rhnu1 (in) unchanged; `/api/trace` for rfFc99 gives the Axelar arrow the same lines and continue entries.

- [x] 1.4 (added after the live check) `/api/trace` takes Axelar legs and records from the store only (`axelar.stored_only()`), naming unread ones; the CLI is unchanged (decision 6, changed). Verify: selftest — the auto trace of an unread address makes no request and says where to look the legs up; the CLI trace on the same store still reads them.

## 2. Page

- [x] 2.1 Listing lines, *Look up*, *Look up this page* (count and time named, 50 per press), continue links; arrow tooltip and panel in auto trace (decisions 5–7). Verify: selftest on the page's render functions — a leg text with markup shows as text; a follow on an unread chain gives no link; the link carries `mode=step` and does not start; saved files have no `axelar` field.

## 3. Checks and docs

- [x] 3.1 Live check in the browser pane: step by step on rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum (xrp) → continue link → 0xd2f6…0e14 (xrplevm); rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk *Look up* on an unread payout; auto trace of 0x16A4E49030E2D07D1D58590533651b761841f316 arrow panel; then `--offline`. Verify: lines, request counts and screenshots noted in HANDOFF.md.
- [ ] 3.2 Docs: `README.md` (web UI and Axelar sections), `openspec/docs/architecture.md` (route), `ЛОКАЛЬНІ-ЗМІНИ.md`. Verify: route, what it sends, caps per request named.
- [ ] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-axelar-step-trace --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
