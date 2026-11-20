# Design

## Context

Today (`webapp.py`, `web/index.html`):

- `Investigate` calls `/api/trace`, which runs `trace.build_graph(address, chain, depth, branching, asset, direction)` and returns `{nodes, edges, symbol, direction, history_cut, …}`. `renderGraph` draws it with vis-network (hierarchical, left to right by `level`, colours by `type`/`deadend`).
- Clicking a node calls `inspect(addr)`: `/api/profile`, `/api/funder`, `/api/offramp`, `/api/freeze`, `/api/evidence`, rendered as cards in `#side`. CoinJoin and dead-end nodes have their own panels.
- `chains.transfers(address, chain, limit, asset=…)` returns normalised rows (`from`, `to`, `value`, `timestamp`, `hash`, `symbol`, token rows also `contract`, `name`; UTXO CoinJoin rounds `kind: "coinjoin"`), served from `transfers.sqlite` when current and paged back past dust by `--history-pages`.
- Every value from the chain is untrusted text; the page escapes it (`esc`, `safeUrl`).

Prior art: the owner's earlier Streamlit prototype implemented the same workflow on Ethereum. What carries over is its mechanics, not its look: a journal of steps replayed into the graph (exact undo), selective addition by transfer key, noise hidden only in the panel and counted by reason, parallel transfers drawn as one arrow, heavy addresses loaded only on request, notes kept apart from evidence. ChainRecon's own page (vis-network, its palette, hop-ordered layout, card panel) is already richer than that prototype and stays as it is.

## Goals / Non-Goals

**Goals:**
- Start from one address and grow the graph only with transfers the investigator chose.
- One transfer listing for every chain `chains.transfers` reads (EVM, Bitcoin/UTXO, Tron, Solana, TON), for the native asset or one token.
- Exact undo and a saved file that redraws the same graph without fetching.
- Bounded time and memory per click and per graph.

**Non-Goals:**
- Entities, clusters, risk scores, collapsed summary nodes (4.5–4.8).
- Changing `/api/trace`, `trace.build_graph`, exports or case files.
- Server-side storage of step graphs; multi-user or remote use of the server.
- Copying the look of a commercial product (names, logos, icons, brand colours).

## Decisions

### 1. A transfer key the page and the file can rely on

Each row gets `key = "<hash>:<from>:<to>:<contract or ''>:<n>"`, where `n` numbers rows equal in the first four parts ordered by value, then time, then the order the reader returned them, so either end's listing numbers them alike (one transaction can move the same token twice between the same pair). Addresses in the key use `chains.norm_addr`. CoinJoin rows have key `"coinjoin:<hash>:<n>"` (one round gives one address several rows). The key identifies the transfer in the journal, the saved file and the edge's transaction list; it is never shown as evidence (the hash is).

Alternative: the hash alone. Rejected: internal and token transfers share a hash with the outer transaction.

### 2. `GET /api/transfers`

Parameters: `address`, `chain`, `asset` (as `/api/trace`), `pages` (as `/api/trace`), `page` (1-based, default 1), `per_page` (default 50, 1–200), `view` (`chronology` | `counterparty`), `direction` (`both` | `in` | `out`, default `both`), `counterparty` (optional filter), `noise` (`hide` | `show`, default `hide`).

The server reads `chains.transfers(address, chain, limit=1000, asset=asset)` under `chains.pages_cap(pages)`, adds the key, direction and counterparty to each row (with `from` / `to` spelled as `chains.norm_addr` gives them, so the page draws one node per address), classifies noise (decision 4), filters, then cuts the page. Response:

```json
{"address": "...", "chain": "eth", "symbol": "ETH",
 "total": 812, "page": 1, "per_page": 50, "pages_total": 17,
 "hidden": {"dust": 640, "lookalike": 9, "fake_token": 0},
 "view": "chronology", "note": null,
 "history_cut": {"note": "history cut: read 5 pages ..."} ,
 "rows": [{"key": "...", "hash": "...", "from": "...", "to": "...", "direction": "out",
           "counterparty": "...", "value": 12.5, "symbol": "ETH", "timestamp": 1708000000,
           "noise": null, "cp_label": "Binance 14", "cp_type": "exchange"}],
 "groups": [{"counterparty": "...", "direction": "out", "count": 3, "total": 40.0,
             "symbol": "ETH", "first": 1707990000, "last": 1708000000,
             "cp_label": null, "cp_type": "unknown", "keys": ["..."]}]}
```

`rows` in the chronology view, `groups` in the counterparty view (groups sorted by count, then first time; totals are per asset and the listing has one asset, so no amounts of different assets are added). Errors as the other routes: 400 with `error` for a bad address, `pages` or `per_page` (and for a `page` below 1, an unknown `view`, `direction` or `noise`, or a `counterparty` that is not an address of the chain), before any read; the same-origin checks apply. `note` is null except under `--offline` for an address with nothing stored (decision 8). Explorer tags (Tron, TON) are fetched only for the counterparties of the returned page, and not offline.

Alternative: send the whole listing to the page and page it there. Rejected: 20 000 rows of JSON per click on a cut history, and the browser would hold every listing it opened.

### 3. The graph state lives in the page as a journal

`steps = [{address, keys, edges}]`, where `edges` are the chosen rows as the page received them (key, hash, from, to, value, symbol, timestamp, and counterparty, cp_type, cp_label for the node). The drawn graph is a function of `seed` and `steps`: nodes are the seed and every endpoint, edges are all rows grouped by `(from, to, symbol)`. *Undo* pops the last step and redraws. An Auto-trace graph becomes step 0 (its edges as `/api/trace` returned them, without keys), so it can be continued and undone back to; *Undo* never removes step 0, and an auto-trace graph with no step on top is drawn exactly as `/api/trace` returned it. A row added on an arrow the auto trace already drew is listed with that arrow but not added to its total (the trace's total already includes it).

Node type, label and colour come from the row's `cp_type` / `cp_label` (the same `labels.type_of` / `labels.label_of` the trace uses), so the palette and legend are unchanged. `level` is the hop distance from the seed computed in the page (breadth-first over the drawn edges), so the hierarchical layout stays left to right; incoming steps place senders to the left (negative level). The hierarchical layout only places the nodes: once drawn it is switched off (with physics), so any node can be dragged to stretch or shorten its arrows, and two buttons stretch or compress all arrows along the flow; a redraw lays the graph out afresh.

Adding: ticked rows, ticked counterparty groups, or *Add all outgoing* / *Add all incoming* (every row of that direction in the listed asset, whatever the filters, except noise while it is hidden). The page reads a group's or a direction's rows from `/api/transfers` 200 a request; a ticked group is checked against the caps on its keys before its rows are read. Ticks survive paging and filters; a recorded step empties them.

Caps: 300 addresses and 3000 transfers. An addition that would pass either is refused whole, before any change, with "the graph holds at most 300 addresses (N now); nothing added" (or "3000 transfers"). Largest structure held: on the server, one address's rows for one request (at most `--history-pages` × 1000 rows on EVM, as `trace` today); in the page, the journal (≤ 3000 rows) and the listings opened in this session.

### 4. Noise classification (panel only)

Per row, the first that applies:

- `fake_token`: a token row that `spam.verdict` marks junk (fake symbol, known spam contract).
- `lookalike`: the counterparty is not one the address sent a non-dust transfer to, and `poisoning.resemblance(counterparty, paid, chain)` holds for some counterparty `paid` that it did send one to.
- `dust`: value below `spam.dust_threshold(chain, asset)` and the address did not send it.

A weak resemblance (the cheap Tron-style match of a few end characters) counts only for a zero or dust row, the bait; a strong one for any row. A counterparty the address paid for real is never `lookalike`: that payment is the evidence. CoinJoin rows are not classified (their own panel explains them). Look-alikes are judged on the whole listing, before the direction and counterparty filters, so `hidden` counts follow the filters but the classification does not.

Hidden rows are counted in `hidden` by reason; `noise=show` returns them with their reason, and the panel marks them. Nothing else (graph, exports, `/api/trace`, case files) reads this classification. A transfer the investigator adds while noise is shown is added like any other.

### 5. Heavy addresses

When the clicked node's type is `exchange`, `mixer` or `bridge`, or the node carries `history_cut`, the Transfers tab shows a short explanation and *Load transfers*; the request runs only on that click. Other nodes load the first page when the tab opens. Repeat clicks on the same address, asset and filters use the page's cached response.

### 6. Edges and their transactions

One arrow per `(from, to, symbol)` with label `"<total> <symbol> ×N"` (and USD when every row of the group has a price, as the trace labels do). Clicking an arrow that stands for one transaction opens it on the explorer, as today (also in *Auto trace*). Clicking an arrow that stands for several opens the panel with its transactions (time, value, hash link to the explorer via `tx_url`), since one explorer page cannot show them all. CoinJoin and dead-end nodes keep their own panels.

### 7. Saved investigation file

*Save investigation* downloads `chainrecon-steps_<chain>_<seed[:12]>.json`:

```json
{"chainrecon_steps": 1, "chain": "eth", "asset": "eth", "seed": "0x…",
 "saved": "2026-11-21T10:00:00Z", "steps": [{"address": "0x…", "keys": ["…"], "edges": [{…}]}],
 "notes": {"0x…": "text"}}
```

An auto-trace step 0 is saved as `{"auto": true, "address", "graph"}` with the graph as `/api/trace` returned it; *Open* keeps only the node and arrow fields the page draws. Notes are saved only for addresses on the graph (an undone address takes its note away).

*Open* reads a local file with the browser's file input; the server is not involved. The page checks the shape (format number, known chain, string fields, numbers where numbers belong, at most 300 addresses and 3000 transfers, notes at most 2000 characters each) and refuses the whole file with a message otherwise. Everything in it is drawn through `esc`/`safeUrl` like chain data: a file from someone else is untrusted. Opening does not fetch; clicking a node afterwards reads as usual.

Alternative: a server route writing into `~/.chainrecon/cases/`. Rejected for now: a state-changing route on the local server, and the case-file format would need a graph section; a download keeps the server read-only. Linking step graphs to case files can follow.

### 8. `--offline` and `--fresh`

The route goes through `chains.transfers`, so `serve` started under `--offline` lists only stored rows (an address never stored gives an empty listing with "offline: nothing stored for this address"), and `--fresh` reads around the store as the CLI does. No other cache is added.

## Risks / Trade-offs

- **Noise rules are heuristics** → hidden rows are never dropped, the counts say what was hidden and why, one switch shows everything.
- **A click on an unread address costs requests** (up to `--history-pages` pages) → spinner, the store, the page's cache, and heavy addresses only on request.
- **Graph state lost on reload** → the page warns before unload while steps or notes are not saved (a fresh auto trace can be run again and does not warn); *Save investigation* keeps it.
- **Mixed assets on one graph** → each step uses the asset selected when it was added; arrows are per symbol and totals are never added across symbols.
- **UTXO rows** have one counterparty per row as `chains.transfers` gives them; multi-input transactions appear as several rows with one hash, as in the trace.
