# Tasks

## 1. Recognising THORChain transactions

- [x] 1.1 Routers (decision 2): `tools/refresh_thorchain_routers.py` takes the current routers from THORNode `inbound_addresses` and earlier ones from the contract emitting the memo of sampled Midgard deposits (the gateway keeps no archive state for `?height=`), writes `labels/thorchain_routers.json` with first/last seen and source; curated `bridge` labels "THORChain: Router", entity `thorchain`. Run it once live and commit the file. Verify: selftest — the file loads, every address is 0x+40 hex and unique per chain; `labels why` on the current ETH router names the source.
- [x] 1.2 UTXO memos: OP_RETURN prefix match in `fetchers/bitcoin.py` (Esplora and BlockCypher shapes), `thorchain_marks` table and its writes on fetch; EVM marks from router rows. Verify: selftest — deposit `=:b:…`, `SWAP:`, `s:`, payout `OUT:<hash>`, `REFUND:`, an unrelated OP_RETURN, lower-case prefix; marks survive a re-fetch without duplicates and are read under `--offline`; DOGE null-data output checked against a live BlockCypher transaction (recorded in HANDOFF.md).

## 2. Midgard and swap legs

- [x] 2.1 `fetchers/midgard.py` through `fetchers/http.py`: `?txid=`, `?address=` with `nextPageToken`, base URL from `CHAINRECON_MIDGARD_URL` (added to `ENDPOINT_VARS`), pacing 0.5 s, stop-after-failure per command. Verify: selftest — redaction of a custom URL's path and query in an error; failure stops further requests; no request under `--offline`.
- [x] 2.2 `thorchain.py` legs (decision 3): asset → chain, amounts, THORChain-internal outs dropped, affiliate fee apart, trade/secured assets on THORChain, statuses (success, pending, streaming, refund with reason). Verify: selftest on the captured shapes listed in design decision 7; a malformed destination address gets no "trace on" command; memo and reason cut to 200 characters.
- [x] 2.3 `thorchain_swaps` table and caps (decision 6): final vs pending, both hashes keyed, 64 KB row limit, `--max-swaps` (default 25, max 200), `--fresh`. Verify: selftest — second run makes no request; pending re-asked after 10 min; the 26th swap is said as not looked up with the cap.

## 3. Outputs

- [x] 3.1 `trace` both directions and findings of kind `link` (decisions 4–5). Verify: selftest — stubbed ETH history with a router deposit shows the swap line and the `chainrecon trace bc1q… --chain btc` line; a BTC payout with `OUT:` under `--direction in` shows the source; findings in `report` JSON have no risk score and no label.
- [x] 3.2 `crosschain` section and the new `thorchain ADDRESS_OR_TXHASH` command (`--json`, `--pages`, the line saying the address is sent to Midgard). Verify: selftest — hash vs address detection for 0x/BTC/thor1 inputs; "more swaps exist" at the page cap; `--offline` answer from cache or said.
- [x] 3.3 Case files and evidence packs: "Cross-chain links" section in HTML/Markdown/JSON; untrusted text escaped in HTML and neutralised in CSV. Verify: selftest — a memo with `<script>` and a leading `=` stays inert.

## 4. Live, docs, checks

- [x] 4.1 Live on the owner's machine: `thorchain` by a cited Bybit-exploiter address or swap hash from a public post-mortem (sources in HANDOFF.md), `trace` through one ETH→BTC swap, `--offline` re-run with 0 Midgard requests; request counts and times in HANDOFF.md.
- [x] 4.2 Docs: README (command, what is sent to Liquify, `CHAINRECON_MIDGARD_URL`, Tron/Solana not covered), `openspec/docs/architecture.md` (host row, tables, caps), `openspec/docs/security.md` (what is sent), `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian.
- [x] 4.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, 0 failed), `openspec validate add-thorchain-swaps --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive and merge `feat/thorchain-swaps` into `main` when the owner asks.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
