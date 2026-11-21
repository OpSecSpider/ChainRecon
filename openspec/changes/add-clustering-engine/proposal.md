# Proposal

## Why

`chainrecon cluster ADDRESS` on Bitcoin, Litecoin and Dogecoin lists the addresses that co-signed inputs with the given address in its own history (`fetchers/bitcoin.cluster`): one hop of common-input ownership, recomputed from the network on every run, with no cap reported and nothing stored. Checked against the code on 2026-11-21:

- **One hop is not a cluster.** Common-input ownership is transitive: if A co-spends with B and B with C, all three are one owner's. A wallet that rotates addresses (every modern wallet) shows only its neighbours of the first transaction; the cluster an investigator needs is the closure.
- **Nothing is kept.** Each run reads the history again (up to 500 transactions, 20 Esplora calls) and forgets the result, so a cluster cannot be grown in steps, compared later or used by other commands.
- **No bound is stated.** The closure of an exchange's hot wallet is millions of addresses. "Resource limits" in `openspec/docs/architecture.md` asks that cluster growth be bounded by addresses and by fetches per run, that a cluster which hit a cap be marked incomplete with its method and confidence, and that clusters be cached in SQLite and grown from where they stopped.

Phase-4 item 4.6 asks for a clustering engine with method and confidence per cluster under those limits. Clusters are what 4.7 (entities and clusters in the graph panel) and multi-hop risk exposure (after 4.8) build on.

## What Changes

- **Transitive common-input clustering on UTXO chains.** `cluster ADDRESS` (btc, ltc, doge) grows the cluster breadth-first from the address: it reads a member's history, adds every address that co-signed inputs with it in an ordinary (non-CoinJoin) transaction, and reads the new members next. Each member records the transaction that linked it, its distance from the seed and whether its history was read in full.
- **Caps, reported.** `--max-addresses` (default 500, maximum 10,000) and `--max-reads` (member histories read per run: default 25 on btc and ltc, 5 on doge because of BlockCypher's ~100 requests an hour; maximum 500). Each history read keeps the existing depth (500 transactions on Esplora, 200 on BlockCypher). Reaching a cap stops growth and says so: "stopped at 500 addresses" or "stopped after 25 histories read — 312 members not read yet; run again to grow".
- **Services are not expanded.** A member whose shown label is an exchange, service, mixer, DEX or bridge (or whose cluster passes 2,000 addresses — design.md) is kept but its history is not read: the cluster is marked "reaches <label> (exchange) — not expanded" and incomplete. An exchange's cluster is never grown in full.
- **Method and confidence per cluster.** Method `common-input` (heuristic, as today). Confidence `high` when every link came from an ordinary transaction on Bitcoin; `medium` when a link came from a transaction with 20 or more distinct input addresses that the CoinJoin detector did not recognise, or on Litecoin and Dogecoin, where CoinJoins are not detected. The output gives the reason.
- **Stored and grown.** Clusters are kept in `~/.chainrecon/transfers.sqlite` (new tables `clusters`, `cluster_members`) with the method, the parameters, the time of each read and the stop reason. The next `cluster` on any member of a stored cluster shows it with its date and continues from the members not yet read, within the run's caps. When growth reaches a member of another stored cluster of the same chain and method, the two are merged. `--fresh` re-reads every member's history within the caps; `--offline` shows the stored cluster only and never reads.
- **Output.**
  - Terminal: a summary line (method, confidence, size, complete or the stop reason, as of when), the members (first 50 by distance; `--show N`), the labelled members and any member with a risk category as leads ("a member's label does not label the cluster"), the CoinJoin transactions skipped, and the heuristic caveat. `--json` prints the cluster. `store clusters` lists stored clusters; `store info` counts them; `store clear` deletes them with the transfers.
  - Web: `GET /api/cluster?chain=&address=&grow=0|1` returns the cluster as JSON (`kind: heuristic`, `method`, `confidence`, `complete`, `stop_reason`, members page of 200 with `offset`). The side panel's Overview of a UTXO address shows the stored cluster's size and confidence, or a *Find cluster* button (one request, at most 5 member histories read).
- **Never a label, never risk.** A cluster gives no member a label, a type or risk points, and the shown label of every member stays its own (address-labels: "Attributions and heuristics stay apart"). The output lists members' own labels and risk categories as leads only.

EVM `cluster` (gas funding, `gascluster.py`) is unchanged: one hop, not stored.

Not in scope: the change-address heuristic and other UTXO heuristics (later, as separate methods with their own confidence); transitive or stored gas-funding clusters on EVM; GraphSense `is_cluster_definer` and propagating any tag to a cluster; clusters in the trace tree, the step graph's nodes, case files or exports (4.7); exposure of a cluster to risky members as a score (after 4.7); custodial mixer seeds (4.14).

Affected: CLI `cluster` (UTXO path; new options `--max-addresses`, `--max-reads`, `--show`, `--json`), new `store clusters`, `store info`, `store clear`; web route `/api/cluster` (new) and the side panel Overview; no output files.

**Network, keys, dependencies, files:** no new host, key or dependency — the histories come from the explorers `cluster` already reads (mempool.space, litecoinspace.org, BlockCypher), through the same cache and throttle. New tables `clusters` and `cluster_members` in the existing `~/.chainrecon/transfers.sqlite`: the cluster must survive between runs to be grown instead of recomputed (Resource limits).

**Caps** (Resource limits): `--max-addresses` 500 (max 10,000), `--max-reads` 25 / doge 5 (max 500), history depth per member 500 / doge 200 transactions (unchanged), service members not expanded, a cluster over 2,000 addresses stops growing as a probable service. Web `/api/cluster?grow=1` reads at most 5 member histories a request with the default address cap and cannot raise them; its members are paged 200 at a time. Reaching any cap is reported in the terminal, JSON and the panel the same way, and the cluster is marked incomplete. Cache: per cluster the method, parameters, seed, times and stop reason; per member its cluster, distance, linking transaction and when its history was read. `--offline` reads only that; `--fresh` re-reads histories within the caps.

## Capabilities

### New Capabilities
- `address-clusters`: transitive common-input clusters on UTXO chains — growth, caps and how reaching them is reported, services not expanded, method and confidence, storage and incremental growth, merging, `--offline` / `--fresh`, terminal, JSON and web output, and that a cluster is never a label or risk.

### Modified Capabilities
- `coinjoin-detection`: "Common-input clustering skips CoinJoins" — the skip applies to every member read during growth, and the count is for the whole cluster.

## Impact

- Code: new `src/chainrecon/cluster.py` (growth, caps, confidence, merging), `store.py` (tables, read/write, stats, clear), `fetchers/bitcoin.py` (co-input links per transaction for one address, reused by the old `cluster()`), `cli.py` (`cluster` UTXO path, `store clusters`, `store info`), `render.py` (cluster report), `webapp.py` (`/api/cluster`), `web/index.html` (Overview line and button), `selftest.py`.
- Docs: `openspec/docs/architecture.md` (cluster module, tables, caps), `README.md` (`cluster` section: transitive, caps, what a cluster claims), `ЛОКАЛЬНІ-ЗМІНИ.md`.
