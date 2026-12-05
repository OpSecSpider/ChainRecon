# Design

## Context

Every EVM read goes through `fetchers/etherscan.py:_call(chain, params)`: `txlist`, `txlistinternal`, `tokentx`, `balance`, `getLogs`, `eth_blockNumber`. Callers (`chains.py`, `funder.py`, `bridges.py`, `trace.py`, `tornado.py`) never build URLs. Etherscan errors are raised and never cached; "No transactions found" is an empty list. Figures below are from the live check of 2026-11-27 (proposal table).

## Decisions

### 1. Route inside `_call`, not a new fetcher

Blockscout's `/api` takes the same `module`/`action` parameters and answers `{"status","message","result"}` in the same shape, with extra fields (`L1Fee…`) that ChainRecon ignores. Routing in `_call` keeps one code path for paging, `maybe_full`, `log_pages` and error handling. No `chainid` and no `apikey` are sent to Blockscout; the base URL comes from `config.BLOCKSCOUT_API[chain]`.

### 2. When Blockscout is used

For a chain in `BLOCKSCOUT_API`:

- no `ETHERSCAN_API_KEY` → Blockscout, without asking Etherscan;
- a key → Etherscan first; if it answers "not supported for this chain" (the paid-plan error), that chain switches to Blockscout for the rest of the process, the request is repeated there, and one line goes to stderr ("Etherscan's free plan does not cover optimism; reading it from explorer.optimism.io (Blockscout), no key sent").

A paid plan therefore keeps Etherscan, a free key costs one extra request per run, and no key costs none. The switch is held in a module-level set, not stored: a user who upgrades the plan gets Etherscan on the next run. Other Etherscan failures (HTTP error, rate limit, outage) do not switch: Blockscout is not a general fallback, so a result never silently mixes sources because of a hiccup.

For chains not in `BLOCKSCOUT_API` (bsc, base) nothing changes except the paid-plan message, which adds that no keyless source is available for that chain.

### 3. Page size stays 1,000

Blockscout returns up to 10,000 rows per `txlist` call. ChainRecon keeps asking for `min(limit, MAX_OFFSET)` = 1,000 at most, so a page means the same thing on both sources, `maybe_full` and the history cache behave alike, and the reference-case stubs need no second model. Larger pages would save requests on busy addresses only; not worth a second paging rule now.

### 4. `status: "2"` (internal transactions not processed)

Blockscout indexes internal transactions after blocks; for recent blocks `txlistinternal` answers status 2 with the rows it has. `_call` treats status 2 as a valid answer (not an error), never caches it, and marks it (`data["_incomplete"] = True`); `_history` returns the page as `etherscan.Rows` with `incomplete` set. `_evm_list` and `_evm_forward` then mark the list cut (never `complete`) and `History.indexing`; `cut_note` gives the reason ("the explorer has not finished indexing internal transactions for recent blocks — recent transfers may be missing; read again later") instead of the page-cap text. Such a read is not saved to `transfers.sqlite` at all (implementation, 1.2): storing it as cut would let the incremental read (`_extend`) carry the cut forward from the stored record and would need a new column for the reason. Not storing it means the next read asks the explorer again, from the earlier stored record if there is one. The lag concerns recent blocks only, so this costs a re-read for minutes, not days.

### 5. Cache keys

`blockscout:{chain}:{sorted params}` instead of `{chain}:{sorted params}`. The two sources can disagree for a moment (indexing lag), and the prefix keeps one from answering for the other. Existing Etherscan cache rows are untouched.

### 6. Rate limit and errors

Own `_last_call` timer for Blockscout with `MIN_INTERVAL_BLOCKSCOUT = 0.25`. HTTP 429 (Blockscout's limit answer) is retried up to four times with `1 + try` seconds, like Etherscan's "rate limit" message; then `EtherscanError("Blockscout (explorer.optimism.io) request failed: 429 …")`. Errors name Blockscout and the host; the URL holds no secret, so it stays readable. `EtherscanError` keeps its name (callers catch it), only the text changes.

### 7. Where the source shows

`chainrecon chains` lists the instance. The paid-plan stderr line says which host is used. A case file's sources section (where Etherscan is named for EVM chains) names Blockscout for optimism when it was read there. No new field in JSON output.

### 8. Base and BSC

Base's official instance answers a Cloudflare JS challenge to non-browser clients (checked with curl and a requests user agent); passing it would mean bypassing bot detection, which ChainRecon will not do. BNB Chain has no official Blockscout instance; third-party Etherscan-compatible APIs for it (e.g. NodeReal) need a key. Both are left out; the table makes adding a working instance a one-line change plus a live check.

### 9. Blockscout key (revision after task 2.1)

`config.BLOCKSCOUT_API_KEY = env("BLOCKSCOUT_API_KEY")`, in `SECRET_VARS`. `config.BLOCKSCOUT_PRO = "https://api.blockscout.com/v2/api"` and `config.BLOCKSCOUT_CHAIN_ID = {"optimism": 10}`. `_blockscout` picks the URL per call: with the key, the Pro URL with `chain_id` and `apikey`; without, `BLOCKSCOUT_API[chain]` with neither. Both answer in Etherscan's shape, so everything after the request is shared. The cache key stays `blockscout:{chain}:{params}` without `apikey`/`chain_id`: the same Blockscout data either way.

429 without a key: no retry (the window is ~30 min; retrying only burns time), `EtherscanError("Blockscout (explorer.optimism.io) limit reached: about N min until it resets. A free BLOCKSCOUT_API_KEY (dev.blockscout.com) lifts it.")`, N from `x-ratelimit-reset` (ms, rounded up), omitted when the header is missing or not a number. With a key: retries as in decision 6, interval 0.22 s (5 a second, like Etherscan). HTTP 402 / 401 from the Pro API name the key ("Blockscout refused the key or the chain needs a paid Blockscout plan") without showing it.

### 10. Merging `main` (revision 2026-12-05)

`main` already routes two chains to keyless Etherscan-compatible hosts through `config.KEYLESS_EVM_APIS` (Avalanche → Routescan, XRPL EVM → explorer.xrplevm.org with `blockscout: True`, which picks `gettxinfo` instead of the `proxy` module). This change's `BLOCKSCOUT_API` table and `_blockscout` routing sit next to it, not inside it: `KEYLESS_EVM_APIS` is "always this host, no key"; `BLOCKSCOUT_API` is "Blockscout when Etherscan cannot, Pro API when the key is set". The `blockscout` flag's `gettxinfo` path is reused for Blockscout-served Optimism and Gnosis reads of one transaction if Pro answers `proxy` with an error (checked in 2.1). The MODIFIED "API keys go only to their own service" in this change is rewritten from `main`'s current text plus the Blockscout key, so no scenario added on `main` since c08993c is lost.

### 11. Gnosis

`config.BLOCKSCOUT_CHAIN_ID["gnosis"] = 100`; Gnosis is in `PAID_PLAN_CHAINS` (Etherscan) and has no entry in `BLOCKSCOUT_API` (no keyless instance). `uses_blockscout("gnosis")` is true only with `BLOCKSCOUT_API_KEY`; without it and without a paid Etherscan plan the command stops with "Gnosis needs BLOCKSCOUT_API_KEY (free, dev.blockscout.com) or a paid Etherscan plan". Native symbol `xDAI`, dust and spam rules like the other stablecoin-gas chain (Plasma/Stable), price from the same sources as DAI. Selftests that used Gnosis (100) as the "untraced chain" example (add-avalanche-chain) move to a chain ChainRecon still does not read.

