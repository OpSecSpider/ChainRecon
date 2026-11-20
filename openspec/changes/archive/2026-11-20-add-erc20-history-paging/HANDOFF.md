# Handoff — add-erc20-history-paging

Follow-up to `add-evm-history-paging`: address poisoning on token contracts (zero-value `transferFrom` on USDT, fake "USDT" tokens) fills the newest `tokentx` page the same way dust fills `txlist`. Branch `feat/erc20-history-paging` (off `main` 6846ac4), main checkout, no worktree, not merged.

## State (2026-11-20)

All tasks done, one commit per step: proposal e1e5436; 1.1 9946e73; 1.2 dd6b6d1; 2.1 877f759; 2.2 7c8406a; 3.1 a97361f; 4.1 8269037; 4.2 in the commit that adds this file. `openspec validate add-erc20-history-paging --strict` and `openspec validate --specs --strict` pass; selftest **715 passed, 0 failed** (offline, `ETHERSCAN_API_KEY` unset, `PYTHONPATH=src .venv/bin/python3 selftest.py`; baseline on `main` was 678/0).

- Fetcher: `etherscan.get_token_txs(..., *, contract=None, startblock=None, endblock=None)`; `contractaddress` only on one-token reads; an all-token page 1 query is byte-identical to before, so HTTP cache keys stay valid.
- Reader: `chains._evm_list` takes a row builder, a key function and a counting function; native uses `_evm_row`/`_tx_key`, token uses `_token_row` with key `(hash, contract, from, to, value)`. `_evm_token` returns `(rows, History)`.
- Counting: a token row counts when value > 0, `spam.verdict` is None, and the address sent it or value ≥ `spam.dust_threshold(chain, asset)` (stablecoins 1 unit, unknown tokens 0). Zero-value and fake-token rows never count, even with `from` = address. All rows are returned and stored.
- Store: no schema change; token `History` saved under the asset key (contract lower-cased, or `*`) in the version-10 `fetched` columns; `_extend(..., asset_key)` from `newest_block`; `--fresh` / `--offline` as for native. `_READS` keyed by `(chain, address, asset_key)`.
- Cut: `chains.asset_key`, `history_cut(address, chain, asset_key)`, `cut_summary(rec, token=)`, `cut_words`; note "history cut: read N pages (R token transfers, D of them dust or fake tokens) …", numbers only, no token text from the chain. Shown in trace tree, graph node/top level, web banner, GEXF/GraphML/CSV, case files; `report` dropped its native-only gate.
- Holdings: `token_holdings` reads through `transfers(asset=*)` (store reuse); `tokens` prints the cut line. `profile` shows no holdings, so the line is not there (spec/design/proposal say `tokens`).
- Selftest sections 82–86.

## Merging into `main`

`main` has not moved since the branch point (6846ac4 is an ancestor of the branch), so the merge is a fast-forward, or a `--no-ff` merge commit to match earlier changes; no conflicts expected.

## Not done / next

- Not run against live Etherscan; everything is checked with stubbed fetchers.
- Archived 2026-11-20 at the owner's request: `openspec/specs/evm-history/spec.md` gains 8 requirements (15 in all); merged into `main` the same day.
- Follow-up change: TRC-20 paging on Tron (same poisoning pattern, TronGrid cursor).
- Still open from the previous change: widen the Bybit reference-case window past 2025-02-21 and re-freeze it with paging.
