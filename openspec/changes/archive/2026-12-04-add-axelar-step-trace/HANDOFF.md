# HANDOFF — add-axelar-step-trace

Branch `feat/axelar-step-trace` off main e2d5fae. One commit per task, nothing pushed.

## 1.1 Step listing

`axelar.row_info(chain, address, tx, lookup=False)` → `{tx, state found|none|unread, leg, scan, scan_state, follow, reason}`; `follow_entries` builds `{chain, address, direction, source}` (chain data, or Axelarscan's sender for a payout). `steptrace.annotate` adds `axelar` to rows with an Axelar counterparty, store only. Both rows of one ITS call (transfer + gas) carry the same leg; a Gas Service refund is `none`. Selftest section 312.

## 1.2 `/api/axelar`

`GET /api/axelar?address&chain&tx`: chain `xrp`/`xrplevm` only, hash shape per chain, the hash must be in `store.load` of the address with an Axelar counterparty — else 400 before any request. Then `row_info(lookup=True)`. `before_request` now resets `thorchain` and `axelar` caps per API request (they were reset once per `serve`). Section 313.

## 1.3 Arrows

`axelar.edge_lines` returns the CLI's groups as data (`leg`, `scan_lines`, `commands`, `follow`, `finding`, plus not-looked-up groups); `trace._axelar_lines` prints from it (CLI text unchanged, sections 299/311 pass as before); `build_graph` puts `axelar: [{lines, follow}]` on edges. Section 314.

## 1.4 (added after the live check) Auto trace from the store only

Live: `/api/trace` on 0x16A4…f316, depth 2, with the CLI caps took 142 s standalone (50 chain reads, 100 Axelarscan requests) and ~6 min in `serve` (12:26→12:32). Now `build_graph` runs `edge_lines` inside `axelar.stored_only()`: legs/records from the store only, the rest named "not read yet; Look up in the address's Transfers tab, or `chainrecon trace`, reads it". After the change the same auto trace finished in under 10 s with 0 Axelar requests. Section 314 extended.

## 2.1 Page

`cpCell` adds `axelarHtml` (leg, Axelarscan line, continue links, *Look up the Axelar leg*); *Look up this page's Axelar legs (n, about 2n s)* — at most 50 per press, one `/api/axelar` request at a time, 0.7 s apart, stops at the first error, updates the cached listing. Continue link = `/?address&chain&direction&mode=step` in a new tab (fills in, does not start; existing prefill reads `mode`). Only chains the page offers are linked. Arrows with `axelar` open the panel (lines + links) instead of the explorer; tooltip shows the first line. Saved files drop `axelar` from auto-trace edges. Old sections 100/102 updated for the new dependencies and click rule. Section 315.

## 3.1 Live check (2026-12-04, browser pane, `serve --port 8766`)

- Link `/?address=rfFc99…WBum&chain=xrp&mode=step` filled in and did not start. Step by step, Transfers: 3 Axelar rows, each with its leg, "Axelarscan: arrived on XRPL EVM in …" (3.23266, 11.8, 4.29995 XRP) and continue links `/?address=0xd2f6…0e14&chain=xrplevm&direction=out&mode=step`, no request beyond `/api/transfers`.
- rhnu1…gfk: first page 50 rows, 50 with *Look up* (legs stored, Axelarscan not asked). One *Look up* → arrived 0.05 XRP. *Look up this page* (49) took ~100 s (~2 s a leg; the estimate was changed from 1.5 to 2 s), "49 Axelar legs looked up", 0 errors. Incoming payouts (dust, noise shown) on page 3: *Look up* on CA1088DD… → "Axelarscan: sent by 0x16a4…f316 on XRPL EVM in 0xb0c942…c6ea76, 0.001 XRP" with a continue link `--direction in`.
- Auto trace 0x16A4…f316 (xrplevm, depth 2) after 1.4: two arrows to ITS carry the groups (147 transfers to rhnu1… all arrived; Solana, Base, Monad legs; on the second sender's arrow 54 "not asked yet"); the panel lists them with continue links to xrp, sol, base, monad.
- `--offline` server (8765): listings from the store; `/api/axelar` on an unread payout E5AF1309… answered `unread`, "offline, and not read before", in 10 ms.
- Not covered: clicking an arrow on the canvas by mouse (panel opened through `inspectArrow`; the click rule is in selftest 102/315).

## 3.2 Docs

README (Web UI: "Axelar legs on the page" paragraph; Axelar section points to it), `openspec/docs/architecture.md` (route, store-only arrows, caps per request), `ЛОКАЛЬНІ-ЗМІНИ.md`.

## 3.3 Full checks

Selftest without keys 2734/0 (sections 312–315 new; 100, 102 updated), `openspec validate add-axelar-step-trace --strict` ok, `openspec validate --specs --strict` 34/34. Next: archive, merge, push on the owner's word.
