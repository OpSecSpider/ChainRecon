# Proposal

## Why

Etherscan's free plan does not serve BNB Chain, Optimism and Base. ChainRecon says so (`fix: Etherscan errors are not empty histories`), but a user without a paid plan cannot read those chains at all. Optimism and Base hold a large share of L2 activity, and stolen funds are often bridged there.

Blockscout runs public explorers with an Etherscan-compatible API (`/api?module=account&action=txlist…`) that needs no key. Checked live on 2026-11-27 with the WETH predeploy `0x4200…0006`:

| Chain | Instance | Result |
|---|---|---|
| optimism | optimism.blockscout.com → 301 to **explorer.optimism.io** (the explorer OP Labs links to) | `txlist`, `txlistinternal`, `tokentx`, `balance` answer in Etherscan's format; `offset=10000` returns 10,000 rows; header `x-ratelimit-limit: 10` |
| base | base.blockscout.com | HTTP 403, Cloudflare "Just a moment…" challenge, for `/api` and `/api/v2` alike — unusable from a script |
| bsc | bsc.blockscout.com | HTTP 404; Blockscout has no official BNB Chain instance |

Two differences from Etherscan seen in the check: `txlistinternal` can answer `status: "2"`, "Some internal transactions within this block range have not yet been processed", with rows; and the cap per page is 10,000, not 1,000.

## What Changes

- **Optimism without a paid plan.** When Etherscan cannot serve Optimism (no `ETHERSCAN_API_KEY`, or Etherscan answers that the chain needs a paid plan), the same account and proxy calls go to explorer.optimism.io's Etherscan-compatible API instead. A user with a paid plan keeps Etherscan. The switch happens once per run and is said once on stderr.
- **A table of Blockscout instances** in `config.py` (`BLOCKSCOUT_API`: chain → `/api` URL), holding only optimism now. Base and BSC stay Etherscan-only with today's paid-plan message, which gains one sentence saying no keyless source is available for them. Adding Base later is one line, if its instance stops challenging scripts.
- **Same paging and caps.** Requests still ask for at most 1,000 rows (`etherscan.MAX_OFFSET`), so `_evm_list`, `maybe_full`, `--limit` and `--history-pages` behave exactly as on Etherscan. Blockscout's 10,000 is not used.
- **Unfinished internal lists are not complete.** A `status: "2"` answer returns its rows, but that list is marked cut, with a note that the explorer has not finished indexing internal transactions. It is never cached in `cache.sqlite`.
- **Cache keys name the source.** Blockscout answers are cached under `blockscout:optimism:…`, so an Etherscan answer and a Blockscout answer for the same query never mix.
- **`chainrecon chains`** shows `optimism … (paid Etherscan plan, or keyless Blockscout)`.

Not in scope: Base and BSC (no usable keyless instance, see table); Blockscout's REST `/api/v2`; using Blockscout as a fallback when Etherscan fails for other reasons (outage, rate limit) on chains Etherscan does serve; Blockscout's code (GPL-3.0) — only its public API is called, nothing is copied.

Affected: every command that reads EVM data on `--chain optimism` (`trace`, `profile`, `report`, `case`, `verify`, `poisoning`, `timeline`, `funder`, `step-trace`, `/api/*` routes with `chain=optimism`); `chains` output. Output files: none change in format; a history read from Blockscout says so in its source note.

**Network:** adds explorer.optimism.io (and optimism.blockscout.com, which only redirects to it; ChainRecon calls explorer.optimism.io directly). Reason: the only keyless source for Optimism history. It receives the address under investigation, as Etherscan does today, and only for `--chain optimism`. No API key is sent to it.

**Keys, dependencies, files:** none new. `cache.sqlite` gains rows under a new key prefix; no new file under `~/.chainrecon`.

**Caps:** unchanged. One request at most every 0.25 s to explorer.optimism.io (its header says 10 a window; ChainRecon stays below 5 a second like Etherscan); HTTP 429 is retried up to four times with backoff, then reported as an error, never as an empty history.

## Revision after the live check (2026-11-27, owner's choice)

The first live run (task 2.1) showed explorer.optimism.io allows about **10 keyless requests per ~30 minutes per IP** (`x-ratelimit-limit: 10`, reset 18–25 min, `bypass-429-option: no_bypass`), too few for a trace. Blockscout's multichain API, `https://api.blockscout.com/v2/api?chain_id=10&…&apikey=proapi_…`, is Etherscan-compatible and takes a free key from dev.blockscout.com (no card; 5 requests a second, 100,000 credits a day, about 20 credits a call). Without a key it answers 402. Base (8453) is on paid Blockscout plans only; BNB Chain is not supported. The owner chose to add the key:

- **New optional key `BLOCKSCOUT_API_KEY`.** Set → Optimism (when Blockscout is used, rules above unchanged) goes to api.blockscout.com with `chain_id=10` and the key. Not set → explorer.optimism.io keyless, as before.
- **Keyless 429 is reported at once**, not retried: the error names the host, the minutes until the limit resets (`x-ratelimit-reset`) and suggests the free key. With a key, 429 is retried up to four times as with Etherscan.
- **Network:** adds api.blockscout.com, contacted only with `BLOCKSCOUT_API_KEY` and only for chains in the table. It receives the address under investigation and the key. **Key:** `BLOCKSCOUT_API_KEY`, optional, a secret in `config.SECRET_VARS` (redacted in errors, never in cache keys or case files). Reason: the only way to read Optimism at a usable rate without a paid Etherscan plan.
- Base stays out: its Blockscout access is paid either way.

## Revision 2026-12-05: resume with the key, add Gnosis

The owner added `BLOCKSCOUT_API_KEY` to the shell profile. Checked live the same day with that key: `api.blockscout.com/v2/api?chain_id=10` answers `txlist` in Etherscan's shape (HTTP 200, rows), and `chain_id=100` (Gnosis) answers too (HTTP 200, `"No transactions found"` for an Optimism-only address), so the free key covers both chains. Two additions:

- **Bring the branch up to `main`.** The branch was cut from c08993c; `main` has moved by 336 commits since, among them the keyless Etherscan-compatible table `config.KEYLESS_EVM_APIS` (Avalanche via Routescan, XRPL EVM via its own Blockscout explorer, with a `blockscout` flag). `main` is merged into the branch first; conflicts in `etherscan.py`, `chains.py`, `cli.py`, `selftest.py` and the docs are resolved so both the keyless table and this change's routing hold. The XRPL EVM explorer stays keyless and is not sent the Blockscout key.
- **Gnosis (chain 100) as a new EVM chain, key-only.** Etherscan serves Gnosis on paid plans only, gnosis.blockscout.com redirects to gnosisscan.io and Routescan does not serve chain 100, so there is no keyless source. With `BLOCKSCOUT_API_KEY` Gnosis is read from api.blockscout.com with `chain_id=100`; with a paid Etherscan plan, from Etherscan; with neither, the command stops and names both ways to read it (no empty history). Native coin xDAI (18 decimals, priced as DAI's peg through the usual price sources), tokens through `tokentx` as on other EVM chains, chain listed in `chainrecon chains`, the web UI's chain list and `labels` where existing lists carry Gnosis addresses.

**Network:** no new host (api.blockscout.com is already in this change); Gnosis addresses go to it only with the key. **Keys:** none new. **Caps:** as for Optimism.

## Capabilities

### New Capabilities
None.

### Modified Capabilities
- `network-access`: new requirements "Blockscout for chains outside Etherscan's free plan", "The keyless Blockscout limit is reported at once" and "Chains without a keyless explorer say so"; "API keys go only to their own service" gains `BLOCKSCOUT_API_KEY` and its missing-key scenario excludes chains with a Blockscout source.
- `network-access`: also a new requirement "Gnosis only with a key".
- `evm-history`: a new requirement "An explorer that has not finished indexing does not give a complete history".

## Impact

- Code: `config.py` (`BLOCKSCOUT_API`, `PAID_PLAN_CHAINS` note), `fetchers/etherscan.py` (`_call` routes to Blockscout, `status 2`, cache key prefix, rate limit), `chains.py` (cut note for an unfinished internal list), `cli.py` (`chains`), `selftest.py`.
- Docs: `openspec/docs/architecture.md` ("Chains and their sources", hosts), `openspec/docs/security.md` if it lists hosts, `README.md` (chain table), `ЛОКАЛЬНІ-ЗМІНИ.md`.
