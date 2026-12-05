# HANDOFF — add-blockscout-fallback

Branch `feat/blockscout-fallback` off `main` c08993c.

## Proposal (2026-11-27)

Live check of public Blockscout instances (WETH predeploy `0x4200…0006`, no key):

- optimism.blockscout.com → 301 → explorer.optimism.io: `txlist`, `txlistinternal`, `tokentx`, `balance` in Etherscan's format. `offset=10000` gave 10,000 rows. `txlistinternal` answered `status: "2"` ("Some internal transactions within this block range have not yet been processed") with rows. Invalid address → `status 0`, "Invalid address format". Empty → `status 0`, "No transactions found". Header `x-ratelimit-limit: 10`.
- base.blockscout.com: 403 Cloudflare challenge for `/api` and `/api/v2` (curl and requests UA). Not usable.
- bsc.blockscout.com: 404, no official instance.

Scope therefore: Optimism only; Base and BSC keep the paid-plan error with a note. Awaiting owner approval.
Approved by the owner 2026-11-27 ("Так, починай").

## 1.1 Routing (2026-11-27)

`config.BLOCKSCOUT_API = {"optimism": "https://explorer.optimism.io/api"}`. `etherscan._call` → `_blockscout` when `uses_blockscout(chain)` (no key, or chain in `_switched`); Etherscan's "not supported for this chain" on a chain in the table → `_switch` (one stderr line) and the same request to Blockscout. `_blockscout`: params as given (no apikey/chainid), own 0.25 s interval, HTTP 429 and "rate limit" retried `RETRIES`=4 times, errors "Blockscout (explorer.optimism.io) …", cache key `blockscout:{chain}:…`; status "2" returned with `_incomplete`, never cached (used in 1.2). `source_name(chain)` for notes. Paid-plan error for bsc/base adds "No keyless source is available". New selftest section 187 (12 checks). Selftest 1620/0.

## 1.2 Status 2 (2026-11-27)

`etherscan.Rows(list)` with `incomplete` from `_history`; `_evm_list` / `_evm_forward` set `info["indexing"]`, cut and not complete; `History.indexing` (native, token, oldest-first); `cut_summary` carries `indexing`, `cut_note` gives the indexing reason. `chains.transfers` does not save a read with `indexing` (design decision 4 rewritten: not stored rather than stored cut, so `_extend` cannot carry the cut forward and no new column is needed). New selftest section 188 (8 checks, incl. ≤ 1,000 rows per request on Blockscout with `--limit 5000`). Selftest 1628/0.

## 2.1 Live check — blocked on the keyless limit (2026-11-27)

`profile 0x4200…0010 --chain optimism` without a key (temporary CHAINRECON_HOME, requests counted): the first request already got HTTP 429; 5 requests (1 + 4 retries), 11 s, 0 requests with apikey/chainid. Headers: `x-ratelimit-limit: 10`, `x-ratelimit-remaining: 0`, `x-ratelimit-reset: 1077434` (ms, ≈18 min; ≈25 min after the proposal probes), `bypass-429-option: no_bypass`. So explorer.optimism.io allows about 10 keyless requests per ~30 min per IP — far below Blockscout's documented instance default (300/min). A trace needs dozens of requests.

Blockscout's multichain API (docs.blockscout.com/devs/migrate-from-etherscan, /rate-limits): `https://api.blockscout.com/v2/api?chain_id=…&module=account&action=txlist…&apikey=proapi_…`, Etherscan-compatible. Free key at dev.blockscout.com (no card): 5 RPS, 100K credits/day (≈20 credits a call, ≈5,000 calls/day). Without a key: `{"error":"Proceed with API key or make a X402 payment to continue"}` (402). `/api/json/featured-chains` (keyless): 8453 Base, 137, 324, 300, 84532 are Builder/Pro/Business only — Base is not on the free tier. Docs list BNB Chain (56) as not supported. OP Mainnet (10) supported.

Awaiting the owner's decision on scope: optional free `BLOCKSCOUT_API_KEY` → api.blockscout.com for Optimism (keyless explorer.optimism.io kept for small lookups, 429 reported at once with its reset time), or keyless only, or drop.

Owner's choice 2026-11-27: add an optional `BLOCKSCOUT_API_KEY` (proposal revised, design decision 9, task 1.3).

## 1.3 Blockscout key (2026-11-27)

`config.BLOCKSCOUT_API_KEY` (in `SECRET_VARS` and `redact`), `BLOCKSCOUT_PRO = https://api.blockscout.com/v2/api`, `BLOCKSCOUT_CHAIN_ID = {"optimism": 10}`. `_blockscout_url` picks Pro with the key, the public instance without. Keyed: `chain_id` + `apikey` added after the cache key is built (key `blockscout:{chain}:…` without either), interval 0.22 s, 429 retried 4×, 401/402/403 → "refused the request (HTTP n): check BLOCKSCOUT_API_KEY, or {chain} needs a paid Blockscout plan". Keyless 429 → one request, error with the minutes from `x-ratelimit-reset` and the key hint. Selftest 187 updated (keyless 429 ×2 checks), new section 189 (9 checks). Selftest 1638/0.

Live check 2.1 needs the owner's free key from dev.blockscout.com, exported as `BLOCKSCOUT_API_KEY` in the shell profile.

## 3.1 Docs (2026-11-27)

`chainrecon chains` names Blockscout for optimism; README (key table, export line, chain table), architecture.md (sources table row, switch/cache note), security.md (where addresses go), ЛОКАЛЬНІ-ЗМІНИ.md section. Done before 2.1/2.2, which wait for the owner's Blockscout key. Selftest 1638/0.

## Paused (2026-11-27)

Owner will add `BLOCKSCOUT_API_KEY` to ~/.zshrc later. Open: 2.1, 2.2 (live, with that key via zsh -ic), 3.2, then archive + merge on the owner's word. Branch is clean.

## Resumed (2026-12-05)

Owner added `BLOCKSCOUT_API_KEY` (and CHAINABUSE_KEY, ROUTESCAN_KEY) to ~/.zshrc and asked to write the key-gated work up as tasks. Live probe with the key: api.blockscout.com `chain_id=10` txlist 200 with rows; `chain_id=100` 200 "No transactions found" for an OP address — the free key covers Optimism and Gnosis. Proposal revised: merge `main` first (336 commits behind; 7 files conflict in a dry merge), add Gnosis (tasks 1.4, 1.5, 2.3; design 10, 11; network-access "Gnosis only with a key"). Waiting for the owner's go.
Owner's go 2026-12-05 (picked this change first of the four proposed).

## 1.4 Merge main (2026-12-05)

`main` 35df8a5 merged. Conflicts: `etherscan.py` (module doc; `_call` checks `KEYLESS_EVM_APIS` first, then `uses_blockscout`; `Rows` kept beside `OPEN_END`; `source_name` from both — keyless API name, Blockscout host, else Etherscan), `chains.py` (main's native-token list for Celo/Stable/Polygon/Optimism/Mantle now carries `indexing` too), `cli.py` (`chains`: main's keyless/shared-quota rows plus the Blockscout note), `selftest.py` (branch sections 187–189 → 325–327 after main's 324, variable suffixes renamed), README, architecture.md, security.md, ЛОКАЛЬНІ-ЗМІНИ.md (branch section moved to the end). Also: the paid-plan switch line now names the host actually used ("api.blockscout.com … with BLOCKSCOUT_API_KEY" when the key is set; it said "explorer.optimism.io … no key sent" before). network-access MODIFIED "API keys go only to their own service" rewritten from main's text (Avalanche scenario kept, XRPL EVM explorer gets no Blockscout key). Selftest 327: +3 checks (xrplevm, avalanche with the Blockscout key set; switch line). Selftest offline without keys 2830/0; validate --strict passes.

## 1.5 Gnosis (2026-12-05)

Live probe with the key: api.blockscout.com `chain_id=100` answers txlist, txlistinternal, tokentx (also with `contractaddress`) and balance in Etherscan's shape for the xDAI bridge 0x7301…0AA6. Code: `config.CHAINS["gnosis"] = 100`, in `PAID_PLAN_CHAINS`, `BLOCKSCOUT_CHAIN_ID["gnosis"] = 100`, not in `BLOCKSCOUT_API`. `etherscan.has_blockscout` (keyless instance, or the key and a chain id); `uses_blockscout` uses it; no Etherscan key and no Blockscout key → `_no_source` stop before any request; free Etherscan key's paid-plan answer without the Blockscout key → the same stop. Tables: SYMBOL XDAI, gnosisscan.io links, dust 3, `_NATIVE` XDAI/xDAI, DefiLlama/CoinGecko `xdai`, eth-labels 100 → gnosis (untraced example now Fantom 250), label-page regex, wallet-attribution `gnosis`/`xdai`, OpenSanctions XDAI, web UI option and links, `chainrecon chains` note, report `data_source` names Blockscout when it is used. Selftest: old Gnosis-as-untraced checks moved to Fantom; new section 328 (12 checks). Docs: README key table/chain table/limits/roadmap, architecture, security, ЛОКАЛЬНІ-ЗМІНИ. Selftest 2842/0; validate --strict.

## 2.1 / 2.3 / 2.2 live (2026-12-05, owner's keys via zsh -ic; requests counted per host, keys checked in every URL and in the output)

Optimism, Blockscout key only (no Etherscan key):
- `profile 0x4200…0010`: 10 requests to api.blockscout.com + 1 CoinGecko, 22.7 s; 6,766 transfers, Okcoin and Binance reserve counterparties labelled.
- `trace 0x4200…0010 --depth 2 --branching 3`: first run stopped on a read timeout (30 s) of `txlistinternal` for 0x3a6a…6b87; the same query answered in 6.5 s a minute later (status 2). Fixed: Blockscout read timeouts asked again twice (commit 5a20d5f). Re-run: 16 requests (rest cached), 102 s, tree with "history incomplete" notes (status 2) on four nodes, flow patterns.
- `funder 0x2ce9…8299`: 2 requests, 7.5 s; funded by an OKX deposit address.
- Both keys: `profile 0x4200…0016`: 1 Etherscan request (paid-plan answer), the switch line once ("reading it from api.blockscout.com (Blockscout), with BLOCKSCOUT_API_KEY"), 6 Blockscout requests.
- No keys: `profile 0x4200…0015`: explorer.optimism.io did not answer 429 this time but timed out three times (9 requests, 94 s). The keyless timeout error now names the free key (selftest 328).
- `get_tx` found live: api.blockscout.com has no `proxy` module ("Unknown module", HTTP 400), so a transaction by hash on Optimism/Gnosis-from-Blockscout uses `transaction gettxinfo` (5a20d5f).

Gnosis, Blockscout key only:
- `profile 0x7301…0AA6` (xDAI bridge): 8 requests to api.blockscout.com + 1 CoinGecko, 7.4 s; 5,027 transfers, XDAI balance and amounts.
- `tokens`: 1 Blockscout + 1 DefiLlama request; DAI, USDC, USDT priced ($50.0K), 36 spam/counterfeit hidden, 15 without a DefiLlama price.
- `trace --depth 2 --branching 3`: 10 requests, 8.6 s; history-cut notes, fan-in pattern.
- `get_tx` by hash: 2 requests (txlist + gettxinfo), sender/receiver/input/value read.
- Seen, not this change: the zero address carries the label `maker_FAUCET` (an imported dataset), so burns show as a 🔷 service.

2.2 paging (`--fresh tokens 0x4200…0006 --chain optimism --limit 2500`): 5 pages of 1,000 `tokentx` rows, each narrowing `endblock` below the previous page; 4,636 rows of which 4,603 dust or fake tokens, so the counted limit was not reached and the read stopped at `--history-pages` 5 with the "history cut … raise --history-pages" note — Etherscan's paging rules unchanged on Blockscout.

No request anywhere carried a key for another service; no key in any output.

## 3.2 Full checks (2026-12-05)

Selftest offline without keys 2846/0; `openspec validate add-blockscout-fallback --strict` valid; `openspec validate --specs --strict` 35/35. All tasks done. Next: archive and sync specs, merge into `main` on the owner's word.

