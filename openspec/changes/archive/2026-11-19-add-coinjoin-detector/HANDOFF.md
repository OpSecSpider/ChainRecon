# Handoff — add-coinjoin-detector

Phase-4 item 4.12 of the archived change `2026-11-19-add-open-attribution-sources`. Branch `feat/coinjoin-detector` (off `main` 0cb3222), not merged.

## State (2026-11-19)

All tasks done, one commit per step: proposal d353e8d; 1.1 cedc3a4; 1.2 ccceba4; 2.1 89e7d7b; 2.2 1d8008e; 3.1 84c7330; 3.2 3001f2a; 3.3 d2bfd06; 4.1+4.2 in the commit that adds this file. `openspec validate add-coinjoin-detector --strict` passes; selftest **517 passed, 0 failed** (venv with `.[web,pdf,labels]`).

- Detector: `coinjoin.detect(tx)`, `coinjoin.name`, `known_false()`; constants cited in the module docstring (Dumplings `Constants.cs` fcf00a0, `Scanner.cs` 0addd31).
- Owner decision 2026-11-19 (design.md decision 8): crocs-muni false positives ship as `src/chainrecon/coinjoin_false.json` (commit 24a0cdf, 16-hex prefixes); a listed tx skips that protocol's rule.
- Rows: `kind = "coinjoin"`, `coinjoin`, `confidence`, `denomination`; store `user_version` 8 drops btc rows once.
- Trace: `trace.coinjoin_steps`, `coinjoin_title`, `coinjoin_finding`; graph node `coinjoin:<protocol>:<address>`.
- Cluster: `bitcoin.cluster` now returns `(peers, skipped)`; `render.coinjoin_cluster_note`.
- Found while testing and fixed (design.md, 3.3 note): case-file and profile counterparties, `assess` in/out signals, `offramp`, `poisoning` (a round looked like a dust campaign, +40 risk), `store.sources_of`/`path_exists` ignored `kind`.

## Not done / next

- No per-transfer CSV/JSON export exists in ChainRecon; the spec's "transfer exports" are `chains.transfers` rows (design.md, decision 2 note).
- Known false negatives kept per the published rules: Whirlpool rounds with a P2WSH output (`7e0814e8…`), JoinMarket takers paying the fee from the largest input (`1e513e33…`), Wasabi 2 rounds under 50 inputs (e.g. small kruw rounds).
- Not run against a real `~/.chainrecon` store or live mempool.space history beyond fixture fetching.
- Archived 2026-11-19 at the owner's request: `openspec/specs/coinjoin-detection/spec.md` created (5 requirements, 16 scenarios); merged into `main` the same day.
