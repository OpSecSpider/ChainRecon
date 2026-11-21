# Design

## Context

- `fetchers/bitcoin.cluster(address, chain)` reads `raw_txs(address)` (Esplora: 25 transactions a call, up to 500; BlockCypher: 50 a call, up to 200) and counts every other input address of each transaction the address signed an input of, skipping recognised CoinJoins on Bitcoin. `cli.cluster` prints the table and the caveat. Nothing is stored; the HTTP cache (`fetchers/http.py`, 1 hour) is the only reuse.
- `heuristics.METHODS["common-input"]` already describes the method; `heuristics.mark()` marks results.
- `coinjoin.detect(tx)` recognises Whirlpool, Wasabi 1/2 and JoinMarket rounds on Bitcoin (spec coinjoin-detection); Litecoin and Dogecoin are not checked.
- `store.py` owns `~/.chainrecon/transfers.sqlite` (tables `transfers`, `fetched`, `deadends`); `store clear` empties them; `chains.OFFLINE` / `http.FRESH` are the global modes.
- `labels.lookup()` gives the shown label and type; `risk.categories()` gives risk categories (4.8).
- `gascluster.py` (EVM, gas funding) is one hop and is not touched here.

## Goals / Non-Goals

**Goals:** the transitive common-input cluster of a UTXO address, grown in bounded steps across runs, stored with how it was computed, with a stated confidence and an honest "incomplete" whenever a cap or a service stopped it; usable from the terminal, as JSON and from the web panel.

**Non-Goals:** other heuristics (change address, peeling chains, address reuse across chains); EVM clusters; labelling or scoring through clusters; showing clusters in traces, step graphs, case files or exports (4.7).

## Decisions

### 1. Growth: breadth-first closure, one member history at a time

```
frontier = [seed]                      # members not read yet, by distance then by link count
while frontier and reads < max_reads and size < max_addresses:
    m = frontier.pop()
    if stop_member(m): mark m "not expanded (<reason>)"; continue
    for tx in raw_txs(m):              # existing depth: 500 / doge 200
        ins = distinct input addresses of tx
        if m not in ins or len(ins) < 2: continue
        if chain == btc and coinjoin.detect(tx): skipped += 1; continue
        for a in ins - members: add a (distance d(m)+1, via tx, wide = len(ins) >= 20)
    m.read_at = now; m.cut = history longer than the depth
```

Order: smaller distance first, then members seen in more linking transactions — the closest, best-supported part of the cluster is read before its fringe. The membership itself does not depend on the order (closure), only which members are still unread when a cap is hit.

Alternative considered: a fixed hop limit (`--hops`). Rejected: hops say nothing about cost (one hop of an exchange is thousands of addresses) and the architecture asks for address and fetch caps.

### 2. Caps and how they are reported

| Bound | Default | Maximum | Option |
|---|---|---|---|
| Addresses in the cluster | 500 | 10,000 | `--max-addresses` |
| Member histories read per run | 25 (doge 5) | 500 | `--max-reads` |
| Transactions per member history | 500 (doge 200) | unchanged | — |
| Probable-service size | 2,000 | fixed | — |
| Web `/api/cluster?grow=1` | 5 reads, 500 addresses | cannot raise | — |

Doge's default is 5 because BlockCypher's free tier is ~100 requests an hour and one history takes up to 4. Reaching a cap stops growth and sets `stop_reason`:

- `max-addresses`: "stopped at 500 addresses" — members beyond the cap are not added, so the cluster is a lower bound.
- `max-reads`: "stopped after 25 histories read — 312 members not read yet; run again to grow".
- `service`: "reaches Binance (exchange) — not expanded" (decision 3).
- `probable-service`: "over 2,000 addresses — probably a service's wallet; not grown further".
- `history-cut`: per member, "history longer than 500 transactions — older co-spends not read"; the cluster is incomplete if any member is cut.
- `offline`: "offline — stored cluster only".

`complete` is true only when the frontier is empty and no member is cut, not expanded or left out. The same reason text is shown in the terminal, returned in JSON and shown in the panel; a partial cluster is never shown without it.

### 3. Members that are not expanded

A member is added but its history is not read when its shown label (`labels.lookup`, not disputed, not heuristic) has type `exchange`, `service`, `mixer`, `dex` or `bridge`, or its entity is such a service. Reason: co-spending with an exchange hot wallet means the address *is* the exchange's (deposit sweep), and reading on would pull in the exchange's whole wallet. A sanctioned, scam or unknown label does not stop growth — the investigator wants that cluster.

The seed itself is always read once, even if labelled (the investigator asked for it); its labelled type is stated.

### 4. Confidence

- `high`: Bitcoin, every link from a transaction with fewer than 20 distinct input addresses, no CoinJoin among the links (they are skipped anyway).
- `medium`: any link from a transaction with 20 or more distinct input addresses not recognised as a CoinJoin (an unrecognised mixing round or a PayJoin-like construction would merge strangers; exchanges' consolidations also look like this), or the chain is Litecoin or Dogecoin (no CoinJoin detection). The reason is listed: "medium — 3 links from wide transactions (≥ 20 inputs)" / "medium — CoinJoins are not detected on Litecoin".

There is no `low`: a link the rules do not trust is not made at all (CoinJoin). PayJoin cannot be recognised from the chain; the README caveat says so.

### 5. Storage

In `transfers.sqlite` (same file as the data the cluster is computed from; `store clear` clears both):

```sql
CREATE TABLE clusters (
  id INTEGER PRIMARY KEY, chain TEXT, method TEXT, seed TEXT,
  created_at INTEGER, updated_at INTEGER, params TEXT,      -- JSON: caps and depth used
  complete INTEGER, stop_reason TEXT, confidence TEXT, confidence_reason TEXT,
  coinjoins_skipped INTEGER, wide_links INTEGER);
CREATE TABLE cluster_members (
  chain TEXT, method TEXT, address TEXT, cluster_id INTEGER,
  distance INTEGER, via_tx TEXT, links INTEGER, wide INTEGER,
  read_at INTEGER, cut INTEGER, not_expanded TEXT,
  PRIMARY KEY (chain, method, address));
CREATE INDEX ix_cluster_members ON cluster_members(cluster_id, distance);
```

An address belongs to at most one cluster per chain and method (closure). Growth that adds an address already in cluster B while growing cluster A merges B into A: B's members move to A in one transaction (the join keeps its distance in A; every other member of B gets the length of the path found through the join and B's seed, d_A(join) + d_B(join) + d_B(member) — an upper bound, not always the shortest, since links between members are not stored), B's counts are added, B's row is deleted, and the output says "merged with a stored cluster of 140 addresses (seed …)". The merged cluster is complete only if both were.

Incremental growth: the next `cluster` on any member loads the cluster and continues from the members with `read_at` NULL. A member already read is not read again unless `--fresh` (then every member is re-read, within `--max-reads`, from the closest). Addresses can be reused, so a cluster read long ago can miss newer co-spends: the summary always says "as of <oldest read date>".

Largest structure in memory: the cluster's member map (≤ `--max-addresses`, 10,000 entries of address, distance, flags) plus one member's history (≤ 500 transactions). Members are written per read, so an interrupted run (Ctrl-C, rate limit) keeps what it has and the next run continues.

### 6. Modes

- `--offline`: load and show the stored cluster; read nothing; `stop_reason` shown as stored plus "offline". No stored cluster → "offline: no stored cluster for this address", exit 0.
- `--fresh`: as decision 5; also bypasses the HTTP cache (`http.FRESH`).
- A seed the explorer rejects (invalid or unknown address) on its first read is an error and stores nothing; the CLI leaves address checks to the explorer, as before, while `/api/cluster` validates first (HTTP 400).
- A rate limit (429 after retries) or a network error during growth stops the run, keeps what was stored and reports "stopped: <host> rate limit — run again later to grow"; it is not shown as complete.

### 7. Output

Terminal (`render.cluster_report`):

```
Cluster of bc1q… — heuristic: common-input — confidence high
  412 addresses · 25 of 412 histories read · as of 2026-11-21
  incomplete: stopped after 25 histories read — 387 members not read yet; run again to grow
  skipped 2 CoinJoin transactions (heuristic: coinjoin)

  Labelled members (their own labels; a member's label does not label the cluster)
    bc1q…  Binance (exchange) — not expanded
  Members with risk categories (leads)
    1A…    OFAC SDN (sanctioned) — sanctions
  Members (closest 50 of 412; --show N)
    address  distance  via tx  links  read
```

`--json`: `{kind: "heuristic", method, description, chain, seed, size, confidence, confidence_reason, complete, stop_reason, reads, unread, coinjoins_skipped, created_at, updated_at, merged_from, members: [{address, distance, via_tx, links, wide, read_at, cut, not_expanded, label, type, risk_categories}]}`. All chain-derived and label text goes through `untrusted` in every renderer.

`store clusters` (not `cluster list`, which would be read as an address): one line per stored cluster — chain, seed, size, confidence, complete or reason, updated.

Web: `GET /api/cluster?chain=&address=&grow=0|1&offset=` — `grow=0` returns the stored cluster or `{"cluster": null}`; `grow=1` grows one run with at most 5 member histories read and the default address cap (live check 2026-11-21: a busy member's 500-transaction history took ~77 s from mempool.space, so 25 reads would hold a request for half an hour) and returns the result; `members` paged 200 by `offset`; 400 for a non-UTXO chain or invalid address. The side panel Overview of a btc/ltc/doge node shows "Cluster: 412 addresses (heuristic: common-input, high) — incomplete: …" when stored, otherwise a *Find cluster* button; *Grow* when incomplete and readable. Listing the members in the panel and adding them to the graph is 4.7.

### 8. Never a label, never risk

Unchanged principle (address-labels "Attributions and heuristics stay apart", add-open-attribution-sources decision 13): nothing from a cluster goes into the label database; `labels.lookup`, `risk_score` and `assess` of a member do not read the cluster tables. The cluster output may say "a member is OFAC-listed" — that is a lead for the investigator, not a score.

## Risks / Trade-offs

- **False merges** (PayJoin, unrecognised CoinJoins, shared custodial wallets) make one wrong link join two owners, and the closure spreads it. Mitigation: confidence `medium` for wide links, service members not expanded, the 2,000-address stop, and the distance and `via_tx` of every member so a wrong link can be found. A per-link "cut here" is not in this change.
- **Esplora load**: 25 reads × up to 20 calls = 500 requests a run at the existing throttle (a few minutes). The progress line shows reads done; Ctrl-C keeps what was stored.
- **Stale clusters**: shown with their date; `--fresh` re-reads.

## Migration

New tables are created on open (`CREATE TABLE IF NOT EXISTS`); older stores gain them on first use. The old one-hop output is replaced by the cluster report; the co-signer count per address stays as `links`.
