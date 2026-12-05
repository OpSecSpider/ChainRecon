# Tasks

## 1. Server

- [x] 1.1 `exposure.flows` and `flows` in `/api/profile` (decisions 2, 3). Verify: selftest — self, CoinJoin and fake rows counted apart, dust kept and counted; no token read when tokens are not stored; cut history flagged. Owner store offline: rhnu1 (xrp) 480 in / 421 out, 203.41 / 159.58 XRP (477 dust).
- [x] 1.2 `exposure.group`, categories and cluster attribution; `GET /api/exposure` with its checks (decisions 4–6). Verify: selftest — rhnu1 in: bridge 103.41, unknown 100.00; a sanctioned counterparty lands in `sanctioned` before its type; a BTC counterparty in a stored labelled cluster gets `via: "cluster"`; a bad address gives 400 before any request; offline answers from the store. Owner store offline: rhnu1 in bridge 103.41 (409 tx) / unknown 100.00 (71 tx, 20 counterparties); out bridge 107.42 / unknown 52.16.

## 2. Page

- [x] 2.1 Resizable panel (decision 1). Verify: selftest on the clamp and stored-width parsing; in the browser pane drag, keyboard, double-click reset, width kept after reload. Browser pane (1024 px): drag 352 → 544, kept after reload, ← 568, double-click 352.
- [x] 2.2 Profile rows for in/out and tokens (decisions 2, 3). Verify: render functions escape a token symbol with markup; "not read yet" shown with no stored tokens. Browser pane offline, rhnu1: "incoming 480 · 203.414106 XRP ≈ $165.85 (477 dust)", "outgoing 421 · 159.580494 XRP ≈ $130.11", tokens not read yet.
- [x] 2.3 Counterparties ring card (decision 7). Verify: `ringSvg` on fixed data gives the expected arcs; a label with markup shows as text; a click lists the group and a counterparty opens its Overview. Browser pane offline, rhnu1: received bridge 51% / unlabelled 49%, sent bridge 67% / unlabelled 33%; Unlabelled opens 10 linked counterparties. IBC counterparties (another chain) are not linked.

## 3. Checks and docs

- [x] 3.1 Live check in the browser pane on rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk (xrp), 0x16A4E49030E2D07D1D58590533651b761841f316 (xrplevm) and one labelled ETH address; then `--offline`. Verify: screenshots and numbers in HANDOFF.md (rhnu1, 0x16A4 and 0x140c…c3e3 offline; a 0% share of a non-zero group now reads <1%).
- [x] 3.2 Docs: `README.md` (web UI), `openspec/docs/architecture.md` (route), `ЛОКАЛЬНІ-ЗМІНИ.md`.
- [x] 3.3 Full checks: selftest (offline, no keys, 0 failed), `openspec validate add-panel-overview-flows --strict`, `openspec validate --specs --strict`; HANDOFF.md.

## Workflow follow-up

- Archive, sync specs, merge into `main` when the owner asks.
