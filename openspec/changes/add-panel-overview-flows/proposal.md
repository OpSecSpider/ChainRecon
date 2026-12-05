# Proposal

## Why

Queued by the owner on 2026-12-04 (during add-axelar-step-trace) as one UI change:

1. The side panel (Overview / Transfers) is fixed at 352 px. Transfer rows with an Axelar or IBC line, long labels and the counterparty view wrap into several lines; there is no way to give the panel more room or the graph more room.
2. Overview's *Profile* card shows one number, `transfers`. An analyst's first questions are "how much came in, how much went out, in how many transfers" — today that needs the Transfers tab and counting by hand.
3. There is no picture of *who* the address deals with. Chainalysis Reactor answers it with an exposure wheel: counterparties grouped by category (exchange, mixer, bridge, …), received on one side and sent on the other; the outer ring is direct exposure (counterparties the address transacted with), the inner ring indirect (unattributed hops followed to the next attributed service).

Checked on 2026-12-04 against the owner's store (offline, native rows as `/api/profile` reads them):

- rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk (xrp): 901 transfers — 480 in (203.41 XRP), 421 out (159.58 XRP); by counterparty type: in bridge 103.41 / unknown 100.00, out bridge 107.42 / unknown 52.16.
- 0x16A4E49030E2D07D1D58590533651b761841f316 (xrplevm): 615 — 156 in (757.93 XRP), 459 out (275.28 XRP); in unknown 683.44 / bridge 74.48, out unknown 175.06 / bridge 100.22.

So the counts and the split by category come from rows the profile already reads; no new request is needed for direct exposure.

## What Changes

- **Resizable panel.** The panel's left edge can be dragged (and moved with the keyboard) between 300 px and 60% of the window; the graph takes the rest and refits. The width is kept in the browser (`localStorage`); double-click on the edge resets it to 352 px.
- **In / out in Profile.** `/api/profile` adds `flows`: for incoming and outgoing native transfers, the count, the total and USD when priced; plus the same for tokens whose rows are already in the store (no token read is started), per symbol, top 10 by USD. Fake tokens, lookalikes, self-transfers and CoinJoin rows are left out and counted separately; dust is real money and stays in, counted. When the history read was cut, the card says the numbers cover the latest N transfers.
- **Counterparties ring (direct exposure).** New route `GET /api/exposure?address&chain`: the same rows grouped by counterparty category — sanctioned, scam/hack, mixer, exchange, bridge/swap, mining (block rewards), other service, unlabelled, no counterparty — per direction with value, USD, transfers and counterparty count, and the top counterparties of each group (label, entity). On Bitcoin-family chains a counterparty in a stored cluster takes the cluster's attribution, marked "via cluster". Overview gets a card with an SVG ring: left half received, right half sent, segments by USD share (by native value when unpriced); clicking a segment lists its counterparties, clicking one inspects it.

Not in scope: indirect exposure (following unattributed counterparties hop by hop costs requests per counterparty; a later change can add it on request), token rows not already stored, saving the ring in investigation files or reports.

**No new host, no API key, no new dependency, no store change.** The ring is drawn by hand in SVG; the page loads nothing external.

## Capabilities

### New Capabilities
- `counterparty-exposure`: direct-exposure grouping of an address's counterparties and its route.

### Modified Capabilities
- `step-trace`: resizable side panel; in/out flows in Overview's Profile card; counterparties ring card.

## Impact

`exposure.py` (new: grouping, categories, cluster attribution), `webapp.py` (`flows` in `/api/profile`, `/api/exposure`), `web/index.html` (resize handle, Profile rows, ring card), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
