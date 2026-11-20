# Proposal

## Why

The web UI builds the whole graph at once: `Investigate` runs `trace.build_graph` to `depth` hops with `branching` counterparties per address and draws all of it. On a real theft that is either too much (dozens of addresses the investigator never wanted, dust and poisoning lookalikes among them) or too little (the transfer that matters was the sixth by value and `branching` cut it). Investigators work the other way round: they start from one wallet, look at its transfers, pick the ones that belong to the case and follow those, one step at a time, building a graph that holds only what they chose. The side panel already shows an address profile on click; it does not list the address's transfers or let the investigator add them to the graph.

Phase-4 item 4.20 asks for this step-by-step tracing. It is also the base for 4.7 (investigation graph): clusters, risk and mixer links from later items will appear in this panel and on this graph.

## What Changes

- **Step-by-step mode.** A mode switch next to `Investigate`: *Auto trace* (today's behaviour, unchanged) and *Step by step*. In step mode the graph starts with the investigated address alone.
- **Transfers in the side panel.** Clicking an address node opens the panel with two tabs: *Overview* (today's profile cards: label, risk, balance, deposits, off-ramp, freeze, first funder) and *Transfers* (the address's transfers in both directions for the selected asset, from the same store and readers `trace` uses). Two views: *Chronology* (newest first) and *By counterparty* (grouped, with count and total per asset). Filters: direction, counterparty, noise. Rows are served in pages.
- **Add chosen transfers.** The investigator ticks transfers (or whole counterparty groups) and presses *Add to graph*; their counterparties appear as new nodes with the edges. *Add all outgoing* and *Add all incoming* are shortcuts. Every addition is one step in a journal; *Undo* removes the last step. Auto-trace graphs can be continued the same way.
- **Noise is hidden in the panel only.** Dust (below `spam.dust_threshold`), address-poisoning lookalikes (`poisoning.resemblance` to a counterparty the address paid) and fake tokens (`spam.verdict`) are hidden by default, counted by reason, and shown with one switch. The graph, exports and case files never depend on this classification.
- **Edges drawn per counterparty and asset.** Parallel transfers between two addresses in one asset are one arrow with the total and the count; clicking an arrow of one transaction opens it on the explorer as today; clicking an arrow of several lists them in the panel with explorer links.
- **Heavy addresses on request.** For a node labelled exchange, mixer or bridge, or with a cut history, the panel shows the overview and a *Load transfers* button instead of reading the history on click.
- **Save and open.** *Save investigation* downloads a JSON file (seed, chain, steps with their edges, notes per address); *Open* reads such a file in the browser and redraws the graph without fetching anything. Notes per address are written in the panel and kept in the file.
- **Look.** The page keeps ChainRecon's own look: vis-network, its colours by type, the hop-ordered left-to-right layout and the card-style side panel. The interaction follows how analytical graph tools work in general; no names, logos, icons or colours of any commercial product are copied.

Not in scope (design.md): clustering and entities (4.5, 4.6), collapsed summary nodes and node caps above 300 (4.7), risk scoring (4.8), Tornado Cash links (4.13), writing step graphs into case files under `~/.chainrecon/cases/` and the PDF/MD case file.

Affected: web page `index.html` (mode switch, panel tabs, transfer list, journal, save/open); new route `GET /api/transfers`; `/api/profile` unchanged. CLI unchanged. No new network host (the same explorers `trace` reads, through `chains.transfers` and `transfers.sqlite`), no new API key, no new dependency, no new file under `~/.chainrecon` (the saved investigation is a download the user keeps where they like).

**Caps** (Resource limits): one panel read is one `chains.transfers` call, bounded by `--limit` 1000 and `--history-pages` (default 5, 1–20, web `pages`); the panel receives at most `per_page` rows a request (default 50, 1–200, 400 outside); the graph holds at most 300 addresses and 3000 transfers, an addition that would pass either is refused whole with "the graph holds at most 300 addresses (N now); nothing added". A cut history shows the existing cut note in the panel. Caching: rows come from `transfers.sqlite` (current 24 h, extended incrementally as today); the page keeps each listing for the session; no new table.

## Capabilities

### New Capabilities
- `step-trace`: step-by-step tracing in the web UI — transfer listing route, panel, adding chosen transfers, undo, noise hiding, edge grouping, heavy-address guard, saved investigation file.

### Modified Capabilities
None.

## Impact

- Code: `webapp.py` (route `/api/transfers`), new `src/chainrecon/steptrace.py` (transfer keys, listing pages, counterparty groups, noise reasons, validation of an opened file's shape), `web/index.html`, `selftest.py`.
- Docs: `openspec/docs/architecture.md` (Layers: web route; Resource limits: step graph caps), `README.md` (web UI section), `ЛОКАЛЬНІ-ЗМІНИ.md`.
