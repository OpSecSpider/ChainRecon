# Design

## Context

`patterns.detect(rows, *, centres, graph, is_service)` (spec flow-patterns) finds fan-out, fan-in and gather-scatter around given centres and, with `graph=True`, scatter-gather and cycle among all rows given. Its input rows are payments with `from`, `to`, `value`, `symbol`, `timestamp`, `hash`, already without noise and without rows lacking a time (`_usable`). `of_graph` runs the graph shapes over rows whose both ends are drawn in a trace; `case patterns` / `case export` run them over a stored step graph. All results go through `heuristics.mark`, `line`, `describe`, `by_address`, `finding` and `notes`, which the commands, exports and web page already use — a new method name flows through them without new plumbing.

Altman et al. (arXiv 2306.16424, sec. 3.2) define bipartite as a set of input accounts sending to a set of output accounts, and stack as a bipartite with one more layer; they give no sizes, density or time limits. The archived add-flow-patterns design, decision 7, left both out.

## Goals / Non-Goals

Goals: name a dense block of payments between two sets of addresses within a day, and two such blocks chained through a middle layer, on graphs ChainRecon already draws; say what the block is made of (senders, recipients, middle, value, transactions) so the analyst can check it on the graph.

Non-goals: claiming the senders or recipients share an owner (that is clustering's job, and this change adds no cluster or co-spend link); finding blocks in one address's history (`profile`); `random`; thresholds per chain or per command option; the IBM benchmark.

## Decisions

### 1. Bipartite = (2,2)-core of a 24-hour window

Per symbol, for each window of `WINDOW = 24 h` that starts at a payment's time (a start whose window holds the same payments as the previous start is skipped):

1. Take the window's payments whose sender and recipient are not services (decision 3).
2. Build a bipartite graph whose left vertices are senders and right vertices are recipients; an address that both sends and receives in the window appears once on each side as two vertices.
3. Prune repeatedly: drop a sender with fewer than `BP_LINKS = 2` distinct recipients left, a recipient with fewer than 2 distinct senders left, until nothing changes.
4. Each connected component left with at least `BP_MIN = 3` senders and 3 recipients is a candidate. If an address is on both sides of one component, drop it from both sides and prune again (a block whose members pay each other is a cycle or a stack, not one bipartite).
5. One result per (senders, recipients, symbol); when windows give overlapping candidates for the same symbol, keep the one with the most edges (ties: earliest).

Why the core: "every member is linked to at least two on the other side" is the weakest rule that rules out a fan-out next to a fan-in (a star has leaves of degree 1) and a scatter-gather (its intermediaries are on both sides). Asking for a complete block would miss real blocks where one wallet skipped one recipient.

Alternatives: maximal bicliques (exponential worst case, misses near-complete blocks); clusters from `clusters.py` as the sender set (needs a stored cluster run, and the shape should not depend on it).

Confidence: `medium` when the block is complete (every sender pays every recipient), otherwise `low`.

### 2. Stack = two blocks through a shared middle

After all bipartite candidates of a symbol are known: blocks B1 and B2 form a stack when at least `BP_MIN = 3` addresses are recipients of B1 and senders of B2 (the middle), B2's first payment is no later than `GATHER_LAG = 24 h` after B1's last, and the value B2's middle sends is at least half of what B1 paid into that middle. B1 and B2 are then reported as one `stack` result (senders, middle, recipients) instead of two bipartites. A block takes part in at most one stack (the earliest match). Stacks of more than two layers are reported as overlapping stacks; no longer chains are built. A scatter-gather whose centre, intermediaries and gatherer are sender, middle and recipient of one stack within its time span is part of that stack and is not listed on its own (a 3 × 3 × 3 stack holds nine of them); a scatter-gather that only partly lies in a block — a root paying the block's senders, say — stays a result of its own.

Confidence: `medium`; `high` when every middle address has no payments in the graph other than those of the two blocks (as the exclusive scatter-gather).

Note on step 4 of decision 1: in one 24-hour window B1 and B2 can both fall inside; because each address is split into a sender vertex and a recipient vertex, the middle's incoming and outgoing edges land in different components, so the two blocks stay separate and decision 2 joins them.

### 3. Services out before the search

An address for which the caller's `is_service` is true is removed from the window's payments before pruning, and counted in `skipped` (the existing "N service addresses not checked for patterns" note). Unlike fans, services are not just refused as centres: an exchange hot wallet paid by many senders who also pay each other's deposit addresses would otherwise make blocks of ordinary customers.

### 4. Bounds

Each payment looked at during pruning costs one step of the shared `MAX_STEPS = 200,000` budget already used by cycles and gather-scatter. When the budget is spent, the blocks found so far are returned and `cut` is set (existing note). A trace graph holds at most a few thousand rows; the limit is for step graphs at their caps.

### 5. Output

Result fields, as for the other shapes: `method`, `centre` (null for bipartite; for a stack, null too), `members` (senders, then middle for a stack, then recipients, each in first-payment order), `senders`, `recipients`, `middle` (stack only), `degree` (number of edges in the block, or in both blocks), `first`, `last`, `value` (into the recipients, or into the middle for a stack), `value_out` (stack: out of the middle), `symbol`, `txids` (≤ 50), `tx_count`, `confidence`, `rule`.

Lines:
- `bipartite: 4 senders → 5 recipients, 14 payments in 6 h, 120 ETH — confidence low [heuristic: bipartite]`
- `stack: 3 senders → 4 addresses → 3 recipients in 20 h, 80 ETH in, 78 ETH out — confidence medium [heuristic: stack]`

`RULES` and `heuristics.METHODS` get one entry each; tooltips, case files, findings (`risk = 0`) and the `patterns` export attribute come from the existing helpers. `finding()` uses `members[0]` as its address when there is no centre (already so).

## Risks / Trade-offs

- Several customers of one unlabelled service paying several unlabelled deposit addresses in a day can form a block. → `low` unless complete; the result says what it assumes; no risk points; labelled services are taken out.
- Splitting an address into a sender and a recipient vertex lets a gather-scatter-like middle hide inside one window. → Decision 1 step 4 drops addresses on both sides of one component; decision 2 joins the layers.
- Windows that start at every payment cost O(n²) in the worst case. → Shared step budget and `cut` note; windows with the same payments as the previous are skipped.
- Thresholds are ours. → Printed with each result; the IBM benchmark change will measure them.
