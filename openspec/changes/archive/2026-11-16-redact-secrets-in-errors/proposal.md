# Proposal

## Why

When a request fails, ChainRecon shows the `requests` error text, and that text contains the request URL. Etherscan takes the API key as the `apikey` URL parameter, and private Solana and Ethereum RPC endpoints carry their key in the URL (Helius `?api-key=…`, QuickNode and Infura in the path). So an ordinary network failure — no internet, a timeout, an HTTP 502 — prints the user's key in the terminal, returns it in the web API's JSON, and writes it into the `errors` section of HTML/JSON case files that victims send to exchanges and police. This was confirmed by reproducing it; it is recorded as a known gap in `openspec/docs/security.md`.

## What Changes

- Error messages built from failed requests to Etherscan, the Solana RPC (`CHAINRECON_SOLANA_RPC`) and the Ethereum RPC used for freeze checks (`CHAINRECON_ETH_RPC`) no longer contain API keys or the secret parts of user-supplied endpoint URLs; secrets are replaced with `***`. The rest of the message (service, status code, cause) is kept so the error stays useful.
- The same redaction applies to every other fetcher's request errors (Bitcoin, Litecoin, Dogecoin, Tron, TON), so a key added to any of them later is covered too.
- Because the fetchers' error text is what reaches the terminal, `/api/*` JSON, case files (`report`, `investigate`) and evidence packs, all these outputs are fixed at once.
- `openspec/docs/security.md`: the "Etherscan key in error text" known gap is removed and the rule is stated instead.

Affected CLI commands: every command that reads chain data (`investigate`, `profile`, `trace`, `report`, `check`, `evidence`, `victims`, `timeline`, `funder`, `freeze`, `crosschain`, `cluster`, `verify`, `assess`, `watch`, `case refresh`). Affected web routes: every `/api/*` route that returns an upstream error. Affected output files: case files (`*.html`, `*.json`, `*.md`) and evidence packs.

No new network host, API key, dependency, or file under `~/.chainrecon`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `network-access`: adds the requirement "Secrets never appear in error output" — API keys and the secret parts of user-supplied endpoint URLs never appear in error messages, terminal output, web API responses, or case and evidence files. Existing requirements are unchanged.

## Impact

- Code: a small redaction helper, used where `fetchers/etherscan.py`, `fetchers/solana.py`, `fetchers/bitcoin.py`, `fetchers/tron.py`, `fetchers/ton.py` and `freeze.py` turn a `requests` exception into their own error.
- Tests: new `selftest.py` checks that simulate HTTP errors and connection failures with secrets in the URL.
- Not affected: request behaviour, retries, caching, and the content of successful results. Case files already written before the fix are not rewritten; a user who shared one should rotate the key (stated in the security doc).
