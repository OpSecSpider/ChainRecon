# Tasks

## 1. Reader

- [x] 1.1 `fetchers/etherscan.py`: `get_token_txs(address, chain, limit, sort="desc", *, contract=None, startblock=None, endblock=None)` through `_history("tokentx", …)` with optional `contractaddress` (decision 2). Verify: selftest with stubbed `requests.get` — an all-token page 1 query equals today's; a one-token query carries `contractaddress`; page 2 carries `endblock`.
- [x] 1.2 `chains._evm_list` takes a row builder and a key function (native: `_evm_row`/`_tx_key`; token: `_token_row`, key `(hash, contract, from, to, value)`) and a counting function; token counting per decision 3; `_evm_token` returns `(rows, History)`, one-token reads pass `contract` (decisions 3, 4). Verify: selftest "poisoned USDT" (one-token read: `contractaddress` sent, 3 pages, 30 recipients in `flows`, not cut; all-token read keeps zero-value and fake rows, counted as dust), "endless spam" (5 calls, cut 5/5000/5000), "busy token wallet" (one call), "old stub" (short all-token page, no keywords); native sections 72–81 unchanged.

## 2. Store and modes

- [x] 2.1 `chains.transfers`: token reads save their `History` under the asset key; stale token records with `newest_block` extend via `_extend(asset_key)` with `startblock`; `--offline`/`--fresh` as for native; `_READS` keyed by `(chain, address, asset_key)`; `history_cut(address, chain, asset_key)` answers token keys (decision 7). Verify: selftest with a temp store — offline after a cut token read (same rows, same cut, zero calls), aged record (first call `startblock = newest_block`, old and new rows), `FORCE_FRESH` (no `startblock`); a native record of the same address is not affected.
- [x] 2.2 `token_holdings` reads through `transfers(asset=*)` (store reuse); `tokens` prints a cut line when that read was cut (decision 7; `profile` shows no holdings, so the line is on `tokens`). Verify: selftest holdings after a stubbed cut all-token read: same holdings as before for an uncut history, the `tokens` output (CliRunner) has the cut line for a cut one.

## 3. Output

- [x] 3.1 `cut_summary`/`cut_note` with a token wording; `trace.history_cut` passes the asset key; `report` drops the native-only gate (decisions 6, 8). Verify: selftest `trace --asset usdt` tree text contains "history cut: read 5 pages (5000 token transfers, 5000 of them dust or fake tokens)", graph node and top-level `history_cut`, GEXF/CSV attribute, report JSON "History cut" entry; a junk symbol with a link is absent from all of them; native trace output unchanged.

## 4. Checks and docs

- [x] 4.1 `openspec/docs/architecture.md` ("Resource limits": token lists paged, `contractaddress`, same cap), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs say token histories page and how a cut is shown.
- [ ] 4.2 Full checks: `python3 selftest.py` (offline, no API keys, 0 failed) and `openspec validate add-erc20-history-paging --strict`; HANDOFF.md in the change folder. Verify: both pass.

## Workflow follow-up

- Archive the change and sync the spec; merge `feat/erc20-history-paging` into `main` when the owner asks.
- Follow-up change: TRC-20 paging on Tron (same poisoning pattern, TronGrid cursor).
