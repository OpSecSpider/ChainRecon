# Design

## Context

See proposal.md — Why. Each fetcher turns a `requests` exception into its own error class with the exception text appended (`f"Etherscan request failed: {e}"`). That text carries the URL: `HTTPError` writes `for url: https://…?apikey=…`, `ConnectionError` and `Timeout` write `Max retries exceeded with url: /path?query`. From there the message flows unchanged into `ChainError`, then into about forty sinks: CLI prints, `/api/*` JSON, `report.collect` `errors`, `investigate` `errors`, `verify` notes, `freeze` entries.

Where secrets live today:

| Secret | Where it travels | In error text? |
|---|---|---|
| `ETHERSCAN_API_KEY` | `apikey` query parameter | yes |
| key inside `CHAINRECON_SOLANA_RPC` (Helius `?api-key=`, QuickNode path) | URL | yes |
| key inside `CHAINRECON_ETH_RPC` (Infura `/v3/KEY`) | URL | yes |
| `TRONGRID_API_KEY`, `TONCENTER_API_KEY`, `TONAPI_KEY`, `TRONSCAN_API_KEY` | HTTP headers | no |
| Telegram bot token | URL path | no: `telegram_notify` swallows errors |

## Goals / Non-Goals

**Goals:**
- No secret in any error text that ChainRecon builds from a failed request, whatever sink shows or saves it.
- Keep errors diagnosable: service name, status code, cause, and public URLs stay.

**Non-Goals:**
- Rewriting case files written before the fix.
- Moving the Etherscan key from the URL to a header: Etherscan's v2 API takes it only as a parameter.
- Redacting secrets the user types into notes or case files themselves.

## Decisions

### Redact where the error is created, not where it is shown
Each of the six places that wrap a `requests` exception (`fetchers/etherscan.py`, `solana.py`, `bitcoin.py`, `tron.py`, `ton.py`, `freeze.py`) passes the text through one helper before raising. Alternative: redact in every sink (CLI, web, reports). Rejected: around forty call sites, and every new output would start leaking again. At the source, every present and future sink receives clean text.

### One helper, `config.redact(text)`, with three rules
`config.py` already reads the environment, including the Windows user-environment fallback, so the helper lives there and reads secrets at call time; tests that patch `config.ETHERSCAN_API_KEY` keep working.
1. **Known key values.** `ETHERSCAN_API_KEY` (from `config` and the environment), `TRONGRID_API_KEY`, `TONCENTER_API_KEY`, `TONAPI_KEY`, `TRONSCAN_API_KEY`, `CHAINRECON_TG_TOKEN`. Each value of 6 characters or more is replaced with `***` wherever it appears. The minimum avoids mangling text with a trivial value.
2. **Key-like query parameters.** The value of `apikey`, `api_key`, `api-key`, `key`, `token` and `access_token` parameters becomes `***` (`apikey=***`). This catches a key that is not configured through the environment.
3. **User-supplied endpoints.** For `CHAINRECON_SOLANA_RPC` and `CHAINRECON_ETH_RPC`, the URL's path plus query, when it is more than `/`, is replaced with `/***` wherever it appears. This covers both the full URL in `HTTPError` text and the bare `url: /path` in `ConnectionError` text.

Alternative: strip every URL from error text. Rejected: errors from mempool.space or toncenter would lose the failing path, which is the most useful part for diagnosis, and those URLs hold no secret.

### Drop the original exception from the chain
The wrapped errors are raised `from None`. Otherwise a traceback (for example an unexpected crash, or Flask debug mode) would print the original `requests` exception, URL included, as "During handling of the above exception…". The redacted message keeps everything needed.

## Risks / Trade-offs

- [A new fetcher wraps a `requests` exception without the helper] → `openspec/docs/security.md` states the rule. A selftest check covers each existing fetcher, and new fetchers follow the same pattern.
- [Rule 2 hides a harmless `key=` value in a public URL] → acceptable: it only shortens an error message.
- [Keys already in reports a user shared] → the security doc tells users to rotate an Etherscan or RPC key that may appear in a case file made before this change.

## Migration Plan

No data migration. The fix takes effect on the next run. Rollback means reverting the helper and its six call sites.
