# Design

## Context

Transfer rows (`chains.transfers`, stored in `transfers.sqlite`) carry `from`, `to`, `value`, `symbol`, `timestamp`, `hash` and, for rows that are not payments, a `kind` (`heuristics.NOT_PAYMENTS`). `profile` and `investigate` read an address's whole stored history. `trace._expand` / `build_graph` read each expanded address's rows once through `chains.flows` and draw the top `--branching` counterparties; cycles in the walk are cut by `seen` ("already visited (cycle)") without saying anything about them. Step graphs saved in a case (spec case-graphs) hold their transfers with `timestamp`. Heuristic results are dicts marked by `heuristics.mark` (`kind = "heuristic"`, `method`) and never reach the label database (address-labels "Attributions and heuristics stay apart"); case files list them in one place.

Sources checked on 2026-12-02:

- Altman et al., "Realistic Synthetic Financial Transactions for Anti-Money Laundering Models" (NeurIPS 2023 Datasets and Benchmarks, arXiv 2306.16424), sec. 3.2: the eight laundering patterns of IBM AML-Data — fan-out and fan-in (a vertex with edges to/from at least k ≥ 2 different vertices), gather-scatter (fan-in and fan-out of the same vertex), scatter-gather (a fan-out of v and a fan-in of u through the same intermediate vertices), cycle (edges that start and end at one vertex, visiting others at most once), random (a cycle that does not return), bipartite (a set of input accounts to a set of output accounts), stack (bipartite with one more layer). The paper gives no degree or time thresholds for generating them; its feature preprocessor uses a six-hour window for scatter-gather and one day for other graph features (app. D).
- github.com/IBM/AML-Data: code Apache-2.0, data CDLA-Sharing-1.0; the repository holds only the README. The data files (HI/LI × Small/Medium/Large) are on Kaggle (`ealtman2019/ibm-transactions-for-anti-money-laundering-aml`, login required) and IBM Box. Their column layout and the patterns-file format could not be read without downloading; the benchmark tool pins them when the owner has a file (task 3.1).

## Goals / Non-Goals

Goals: name the five layering shapes when they appear around an address or on a drawn graph, as leads with their evidence; keep them out of labels, risk and trace decisions; test the detector on synthetic rows and, by hand, against IBM AML-Data.

Non-goals: bipartite, stack and random (decision 7); new reads to look for patterns beyond what a command already reads; a pattern view in step-by-step mode of the web page (decision 5); scoring an address by its patterns; tuning thresholds per chain.

## Decisions

### 1. One pure function over rows

`patterns.detect(rows, *, centres=None, graph=False) -> {"patterns": [...], "skipped_services": int, "cut": bool}`. Input: any iterable of transfer rows; it keeps payments (`heuristics.is_payment`) with a positive value and a timestamp, groups by `symbol` (a pattern never mixes assets) and normalises addresses per chain as `chains.norm_addr` does. `centres` limits the centre of fan-out, fan-in and gather-scatter to those addresses (the profiled address; the expanded addresses of a trace). `graph=True` also looks for `scatter-gather` and `cycle`, which need rows of more than one address. No network, no store, no labels inside the function: the caller passes a `is_service(address)` callable (decision 3), so selftest and the IBM benchmark run it on plain rows.

Each result: `{"method", "centre" (or null), "members" [ordered addresses], "degree", "first", "last" (unix seconds), "value", "symbol", "txids" (at most 50, plus "tx_count"), "confidence"}`, marked with `heuristics.mark`.

### 2. Shapes and thresholds

Thresholds are ours (the paper sets none); constants at the top of the module, printed with each result's description:

- **fan-out** — one address pays at least `MIN_DEGREE = 5` distinct addresses within any `WINDOW = 24 h`. The densest window is reported (most distinct recipients; ties: earliest). Confidence `medium` when the payments are of similar size (coefficient of variation ≤ 0.25) or at least 10 recipients; otherwise `low`.
- **fan-in** — mirror image: at least 5 distinct senders into one address within 24 h; same confidence rule.
- **gather-scatter** — a fan-in into an address and a fan-out from it, the fan-out starting no later than 24 h after the fan-in's last payment and its value at least half the fan-in's. Reported instead of the two separate results. Confidence `medium`.
- **scatter-gather** (graph only) — a fan-out of v (≥ 3 recipients, decision 6) and a fan-in of u ≠ v where at least 3 of v's recipients pay u within 24 h after receiving from v. Intermediaries in `members`. Confidence `medium`, `high` when every intermediary received from v and paid u exactly once and nothing else in the graph.
- **cycle** (graph only) — a path v → … → v of 2 to `MAX_CYCLE = 6` distinct addresses where each payment is later than the one before (time-respecting) and the whole loop lasts at most `CYCLE_WINDOW = 7 days`. One result per set of members (the earliest loop); two-address loops whose payments are both under 1% of the larger are dropped as dust. Confidence `medium`, `low` for two-address loops (refunds and exchanges of change are common).

Fan thresholds are lower for scatter-gather (3) because the second half of the shape is the signal.

Alternatives: windows and degrees per command option — rejected for now, one fixed set is easier to explain in a case file; adding options later does not change the output shape.

### 3. Services are never a centre

An address whose shown label type is `exchange`, `mixer`, `bridge`, `dex` or `service`, or which is a THORChain/MAYAChain/Chainflip vault or router, or a member of a stored custodial-mixer cluster, is not the centre of fan-out, fan-in or gather-scatter, nor `u`/`v` of a scatter-gather; cycles through such an address are dropped (funds paid into an exchange and withdrawn again are not a loop of one owner). The count of skipped centres is returned and shown once ("3 service addresses not checked: fanning in and out is their business"). Unknown, scam and sanctioned addresses are checked.

### 4. Where it runs, and what it reads

Nothing reads more than the command already does:

- `profile`, `investigate`, `/api/profile`: `detect(history, centres={address})` over the history they read. Shown as one line per result under the profile (after the dead-end lines), with `heuristic: <method>`.
- `trace` / `/api/trace`, both directions: the walk runs inside `chains.recording()`, a context variable through which `chains.flows` hands back the rows it read per address (implemented so; tests that stub `chains.transfers` keep working, and Flask's threads do not share it). Afterwards `patterns.of_graph` runs once over the expanded addresses' rows: fans with the expanded addresses as centres, then `detect(graph=True)`; for `scatter-gather` and `cycle` only rows whose both ends are drawn nodes count, so the shape is visible on the drawing. The tree gets a "Flow patterns" block after the tree; the graph JSON gets `patterns`; findings get one entry per result with `risk = 0`. The walk itself, and which nodes are drawn, do not change.
- `case patterns NAME [--graph N]` and `case export`: `detect(graph_transfers, centres=all drawn addresses, graph=True)` per step graph. `case export` adds a "Flow patterns" section per graph to JSON/HTML/PDF. `case patterns` prints the same to the terminal. No network (like the rest of `case export`).

`report` uses trace findings, so its case files get the patterns with no separate run.

### 5. Web page

Auto trace: nodes that are the centre or a member of a pattern get a tooltip line per pattern ("heuristic: fan-out, 12 recipients in 3 h, medium") and the trace's info panel lists the patterns; no new colours or shapes on the graph. Step-by-step mode: not in this change — the transfers live in the page, and a route that takes them would be the first POST of the local server; the saved graph gets patterns through `case patterns` / `case export`.

### 6. Values and dust

Values are summed per symbol as stored (no USD threshold, no price read). Rows hidden as noise by step-trace (`fake_token`, `lookalike`, `dust`) are excluded from patterns: address-poisoning dust is itself a fan-out of tiny payments and would otherwise make every poisoner's victim list a "fan-out". The noise classification of `steptrace` (the one `/api/transfers` uses) is reused, not copied.

### 7. Shapes left out

`random` (funds pass through a chain of fresh wallets without returning) is what every trace path already shows. `bipartite` and `stack` need to decide which set of senders belongs together, which on a chain is the clustering problem; ChainRecon's clusters already cover the input side. They can be added later; the benchmark reports them as "not detected" rather than missed.

### 8. IBM AML-Data benchmark

`tools/aml_patterns_benchmark.py TRANS.csv PATTERNS.txt [--limit N]` maps each IBM transaction to a row (account = bank id + account id; the amount paid in its currency as `value` and `symbol`; time as `timestamp`), runs `detect(..., graph=True)` and prints per IBM pattern type: attempts, attempts with at least one matching result of the same shape (recall), and results that touch no laundering transaction. The background of IBM's data is synthetic too and fully labelled, so the last count is a real false-positive count for bank-like data, not for chains. Small datasets only by default (`HI-Small`, 5 M rows) and streamed per day so memory stays under the size of one day's rows. The file format is pinned from the downloaded file in task 3.1; until then the tool's parser is not written against a guess. The data is not committed (CDLA-Sharing-1.0 would require shipping its licence and terms with it, and the files are hundreds of MB), and selftest never reads it.

### 9. Bounds

The function is linear in rows for fans (sliding window per address and symbol) and bounded for graphs: cycle search is a time-ordered DFS limited to `MAX_CYCLE` hops and 200,000 steps, scatter-gather to 100 recipients per centre; past a limit it stops, sets `cut = true`, and the output says "pattern search cut at …". A trace graph is at most a few thousand rows, so the limits are for step graphs at their maximum caps and for the benchmark.

## Risks / Trade-offs

- Legitimate fans (payroll, airdrops, a person spreading funds over own wallets, a cold wallet topping up hot wallets of an unlabelled service) look the same as layering. → Every result is a lead with its method and description; no risk points; services with a label are skipped.
- Thresholds set by us, not from data. → Printed with each result; the IBM benchmark gives the first numbers, recorded in HANDOFF.md.
- Missing timestamps (some old rows) drop rows from the search. → Counted and said when any row was dropped.
- Trace shows only the top `--branching` counterparties while patterns use all rows read. → Fans are about the expanded address and say their full degree; graph shapes use only drawn nodes, so what is said can be seen.
