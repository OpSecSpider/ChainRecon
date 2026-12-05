# Design

## Context

The side panel is `.side` (fixed `width:352px`) next to the graph in a flex row. Overview is built in `inspect()` from `/api/profile`, which reads `chains.transfers(addr, chain, limit=1000)` (native, newest first, store first). Token rows live in the store under asset key `*`. `labels.type_of`, `labels.lookup` (entity, sanctions) and the cluster store already attribute addresses. Chainalysis Reactor's exposure wheel (direct outer ring, indirect inner ring, received vs sent) is the model for the ring; only the direct part is built here.

## Decisions

1. **Resize.** A 6 px handle on the panel's left edge (`role="separator"`, `aria-orientation="vertical"`, focusable; ←/→ move 24 px). Pointer drag sets the panel width, clamped to [300, max(300, 0.6 × window width)], re-clamped on window resize. The width is stored as `chainrecon.sideWidth` in `localStorage` (a number only; bad values are ignored). After a drag the graph calls `network.redraw()` and keeps its view (no refit, so the analyst's zoom stays). Double-click resets to 352.
2. **Flows are computed on the server.** `exposure.flows(address, chain, rows, token_rows)` returns `{in: {count, value, usd}, out: {...}, self, coinjoin, noise, tokens: [{symbol, contract, in, out, in_usd, out_usd}], cut, of}`. Direction is decided by `from`/`to` against the canonical address (as the step listing does); a row with both sides the address is `self`. Rows are marked by `steptrace.classify`, so Overview and Transfers judge the same rows. Fake tokens and lookalikes are left out of the totals (`fake`); dust is kept in them and counted (`dust`).
   *Changed in task 1.1:* the first draft left all noise out. On rhnu1 (xrp) 477 of 480 incoming rows are dust — Axelar payouts of 0.001 XRP, real money — so leaving dust out showed 3 incoming transfers. Dust moves value; only fakes and lookalikes do not.
3. **Token flows from the store only.** `store.load(contract="*")` without a fresh check; if nothing is stored, `tokens` is empty and the card says "tokens: not read yet — open Transfers to read them". USD for tokens uses `prices.token_prices` only when prices are already cached (no DefiLlama request from Overview); unpriced tokens show no USD.
4. **Categories.** A fixed map from the label type to a ring category, in this priority: `sanctioned` (any `sanctioned_by`), `scam` (scam, hack, phishing, ransomware), `mixer`, `exchange`, `bridge` (bridge, swap, THORChain/MAYA/Chainflip vaults), `gambling`, `mining`, `service` (other labelled types), `unknown`. Unknown types fall to `service` when labelled, `unknown` when not. The map lives in `exposure.CATEGORIES`, so the CLI could print the same table later.
5. **Cluster attribution.** On `btc`, `ltc`, `doge`, `bch` an unlabelled counterparty that is a member of a stored cluster with a labelled member takes that label's category and name, with `via: "cluster"`. Only the store is read (no cluster growth).
6. **Route `GET /api/exposure?address&chain`.** Same checks as `/api/profile` (address valid before any request). Reads the same rows (`chains.transfers(limit=1000)`; served from the store after `/api/profile`), returns `{in: [group], out: [group], cut, of, priced}` where a group is `{category, value, usd, txs, counterparties, top: [{address, label, entity, via, value, usd, txs}]}` with at most 10 in `top`. Rows of the address's own noise are left out as in decision 2. Offline: store only.
7. **Ring on the page.** A card *Counterparties (direct)* after Profile: SVG built by a pure function `ringSvg(exposure)` — left half received, right half sent, each half split by the groups' USD (native value when `priced` is false), fixed colours per category, a legend with % and amounts. All text through `esc`; no innerHTML of chain text outside `esc`. Clicking a segment or legend row lists the group's `top`; a counterparty link calls `inspect()`. An address with no rows shows "no transfers to group".

## Risks

- Big histories are cut at 1000 rows; the card names it ("latest 1000 of more") so a share is not read as the whole history.
- USD shares mix prices at read time, not at transfer time; the legend says "at today's price".
- Cluster attribution is a heuristic; segments that rest on it say "via cluster" and the counterparty line names the cluster member that carries the label.
