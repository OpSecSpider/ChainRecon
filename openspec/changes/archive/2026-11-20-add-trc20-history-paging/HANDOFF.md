# Handoff — add-trc20-history-paging

Follow-up to `add-erc20-history-paging`: the same address poisoning (zero-value `transferFrom`, 0.01 USDT dust from look-alikes, fake "USDT" tokens) fills TronGrid's TRC-20 history. Branch `feat/trc20-history-paging` (off `main` 5b421a8), main checkout, no worktree, not merged.

## State (2026-11-20)

All tasks done, one commit per step (find them by message: "propose add-trc20-history-paging", "(task 1.1)" … "(task 3.1)"; 3.2 is the commit that adds this file). `openspec validate add-trc20-history-paging --strict` and `openspec validate --specs --strict` pass; selftest **732 passed, 0 failed** (offline, no API keys, `PYTHONPATH=src .venv/bin/python3 selftest.py`; baseline on `main` 715/0).

- Fetcher: `tron.token_page(address, *, contract=None, fingerprint=None, size=200) -> (items, next_fingerprint)`; `contract_address` only on one-token reads, in the base58 case from `assets.py`; an all-token first request is `{"limit": 200}` as before. `tron.trc20_row` builds rows (None for Approval); `token_transfers` is built on it (section 15 unchanged).
- Reader: `chains._tron_token(address, contract, limit) -> (rows, History)`; one history page = ceil(limit/200) requests; stops on a short request or no cursor (complete), when counting rows reach `limit`, or after `history_pages()` pages with a full last request (cut); a full request with nothing new is a cut. Row key `(transaction_id, contract, from, to, value)`; one-token results filtered again.
- Counting: `_token_counter` unchanged in rule, now compares with `norm_addr(address, chain)` (case-sensitive on Tron; EVM unchanged).
- Store / cut: `transfers` keeps the Tron token `History` (`_READS`, `store.save(history=)`, blocks NULL); `history_cut` answers for Tron token keys (native Tron still None). Trace, graph, exports, report, `tokens` needed no change beyond comments.
- Selftest sections 87–89.

## Merging into `main`

`main` has not moved since the branch point, so the merge is a fast-forward, or `--no-ff` to match earlier changes; no conflicts expected.

## Not done / next

- Not run against live TronGrid; `contract_address` and `fingerprint` checked with stubs only.
- Archived 2026-11-20 at the owner's request: new main spec `tron-token-history` (5 requirements); merged into `main` the same day.
- Follow-ups: native TRX paging past dust; incremental Tron reads by `min_timestamp`; widen the Bybit reference-case window past 2025-02-21.
