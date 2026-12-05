# Proposal

## Why

`add-panel-overview-flows` built the direct half of a Chainalysis-style exposure wheel: counterparties the address itself transacted with, grouped by category. Its spec says plainly that indirect exposure is not covered, and the memory/queue left it as the next candidate "on request".

On real addresses the *Unlabelled* segment is often the largest one, and it is exactly where an analyst needs the next step: rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk (xrp) received 100.00 of 203.41 XRP from unlabelled counterparties (20 of them) and sent 52.16 of 159.58 XRP to 6 unlabelled ones; on 0x16A4…f316 (xrplevm) unlabelled is 683 of 758 XRP received. Today the ring stops there; the analyst opens each counterparty by hand to see whether the money came from or went on to an exchange, a mixer or a sanctioned address.

Chainalysis, Elliptic and TRM all answer this with *indirect exposure*: follow unattributed intermediaries hop by hop until an attributed service is reached, and share the amount among what was reached. Reactor shows it as the second ring of the exposure wheel next to the direct one.

## What Changes

- **Indirect exposure, on demand.** `GET /api/exposure?address&chain&indirect=1&hops=N` (N 1–3, default 2) keeps the direct answer and adds `indirect`: for each direction, the value that went through unlabelled counterparties, split by the category it reached within N hops. Sent money is followed forward (what the intermediary sent *after* it received from the address), received money backward (what the intermediary received *before* it paid the address). At each hop the amount is shared pro rata among the intermediary's transfers in that window (a haircut, not FIFO), and only unlabelled counterparties are followed further.
- **Bounded cost.** Intermediaries are read largest share first, at most 25 reads per request (`CHAINRECON_EXPOSURE_READS`), history store first. A path whose share falls under 1% of the direction's unlabelled value stops. An intermediary that looks like an unlabelled service (more than 1 000 transfers in its read history, or the read was cut) is not crossed: its share stays *unresolved — busy address*. Whatever is not reached stays *unresolved* with the reason (hop limit, read budget, offline, share too small, busy). Offline: store only, nothing fetched.
- **Ring.** The counterparties card gets a *Look further (indirect)* button; the answer is drawn as an inner ring under the direct one, split the same way by category, with hop counts in the legend and the word *heuristic* on it. Clicking an indirect segment lists the reached counterparties with the intermediary path (address → … → service) and its share; each address opens its Overview.
- **CLI.** `chainrecon exposure ADDRESS [--chain] [--indirect] [--hops N]` prints the same table (direct, and indirect when asked), so the numbers can be checked and scripted without the web page.

Not in scope: token rows (native only, as the direct ring); time-weighted or FIFO allocation; following through labelled services (an exchange or bridge ends a path — bridges are already followed by trace); saving the result in investigation files or reports.

**No new host, no API key, no new dependency, no store change.** Reads go through `chains.transfers` like any other history read, so the existing per-chain sources, pacing and store apply.

## Capabilities

### Modified Capabilities
- `counterparty-exposure`: indirect exposure (hops, pro-rata sharing, bounds, unresolved reasons); the `exposure` CLI command.
- `step-trace`: indirect inner ring in the counterparties card.

## Impact

`exposure.py` (indirect walk), `webapp.py` (`indirect`/`hops` on `/api/exposure`), `cli.py` (`exposure` command), `web/index.html` (button, inner ring, path list), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
