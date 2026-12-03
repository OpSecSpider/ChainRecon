# Proposal

## Why

The flow-pattern detector (add-flow-patterns, archived 2026-12-02) names five of IBM AML-Data's eight laundering shapes. Two of the three it left out, `bipartite` and `stack`, are the ones a layering crew makes when several of its wallets pay several others in a short time: a set of senders spread value over a set of recipients (bipartite), or that happens twice in a row through a middle layer (stack). On a trace graph these show as a dense block of crossing edges that no fan, scatter-gather or cycle result describes. The archived design (decision 7) left them out because "which senders belong together" sounded like the clustering problem; on a drawn graph it does not have to be: a dense block of payments between two sets of addresses within a day can be found from the edges alone, with no claim about who owns them. `random` stays out (every trace path already shows it). The README roadmap says "Bipartite and stack patterns are not detected yet"; this change detects them.

## What Changes

- `patterns.py`: two more graph shapes with `graph=True` (design decisions 1–3), thresholds ours and printed with each result:
  - `bipartite` — at least 3 senders and at least 3 different recipients, within 24 hours, where every sender pays at least 2 of the recipients and every recipient is paid by at least 2 of the senders (a dense block, found as the (2,2)-core of the window's payments), sender and recipient sets disjoint.
  - `stack` — two bipartite blocks in a row: at least 3 recipients of the first are senders of the second, the second starts no later than 24 hours after the first ends and moves at least half the value the shared middle received. Reported instead of the two blocks, as gather-scatter replaces its two fans.
- Services (exchange, mixer, bridge, DEX, service, vaults and routers, custodial-mixer clusters) are never members of these blocks; they are taken out before the search and counted in the existing "not checked" note.
- Shown wherever graph shapes are shown now, with no new read: `trace` and `/api/trace` (drawn addresses only), `case patterns`, `case export`, `report` case files, graph JSON, web tooltips and info panel, the `patterns` node attribute in GraphML/GEXF/CSV.
- Search bounded by the existing 200,000-step budget; when it runs out the existing "pattern search cut" note is shown.
- Results are heuristic leads like the other five: no label, no label type, no risk points, no trace stop.

Affected: CLI `trace`, `report`, `case patterns`, `case export`; web `/api/trace`, `/api/report`, the auto-trace page; output files: case files, graph exports. `profile`, `investigate` and `/api/profile` are unchanged (one address's history cannot hold a block of 3 × 3 other addresses). No new network request or host, no API key, no dependency, no store change.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `flow-patterns`: two more shapes on drawn and step graphs, with their thresholds, service exclusion and bounds; the list of shapes shown by `case patterns` and `case export` grows from five to seven.

## Impact

- Code: `src/chainrecon/patterns.py` (detector, `RULES`, `line`), `src/chainrecon/heuristics.py` (two `METHODS` entries); callers already pass `graph=True` results through, so `trace.py`, `cli.py`, `casefile.py`, `export.py`, `webapp.py`, `web/index.html` change only where they name the shapes in text; `selftest.py`.
- Docs: README (pattern table, roadmap line), `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`; spec `flow-patterns` Purpose updated by hand after archive (it names the shapes).
- Out of scope: the IBM AML-Data benchmark (its own change once the owner downloads HI-Small; it will then measure these two shapes too), `random`, `profile` output.
