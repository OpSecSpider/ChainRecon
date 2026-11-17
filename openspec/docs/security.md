# Security rules

Read this before a change that touches the network, the web server, HTML/CSV/PDF
output, label sources, API keys, or dependencies. The normative requirements are
in `openspec/specs/`; this page explains why they exist.

## What ChainRecon must never do

- Sign, send, or hold funds; ask for, read, or store private keys or seed phrases.
- Run code it downloads, or `eval`/`exec`/`pickle` data from the network. The only
  subprocess calls are the maintainer script `tools/refresh_por.py` (`gh api`) and
  `selftest.py` (runs ChainRecon's own CLI).
- Send an API key to any host but the service it belongs to.
- Show or save an API key in an error. A failed request's error text carries its
  URL, and Etherscan's key and private RPC endpoints' keys are in the URL. So every
  place that turns a `requests` exception into a ChainRecon error passes the text
  through `config.redact()` and raises `from None`; a new fetcher must do the same.
  Case files made before this rule (16 November 2026) may contain an Etherscan or
  private RPC key in their errors section: rotate a key that may have been shared
  in one.
- Recommend installing ChainRecon from PyPI. There is no such package; a
  `chainrecon` package on PyPI would be someone else's.

## Chain data is attacker-controlled

Anyone can deploy a token with any symbol, put any comment in a TON transfer, or
name a TON account. Those strings reach every output:

| Output | Defence | Where |
|---|---|---|
| Web UI | every value goes through `esc()`; links through `safeUrl()` (http/https only); vis-network titles are plain text | `web/index.html` |
| HTML case file, evidence pack | `html.escape`; embedded JSON has every `<` written as `<` | `report.py`, `evidence.py` |
| CSV | text starting with `=`, `+`, `-`, `@`, tab or CR gets a leading `'` | `export.csv_safe`, `index.html` `downloadCsv` |
| GEXF / GraphML | `xml.sax.saxutils.escape` / `quoteattr` | `export.py` |
| Terminal | `rich.markup.escape` for memos, labels and symbols in markup strings | `render.py` (drain report, deposits, holdings) |

**Known gap:** several `cli.py` commands (`investigate`, `label`, `labels why`,
`case show`) print labels and notes inside rich markup without `escape()`. A
tonapi or Tronscan name containing `[…]` can restyle the line or, with
`[link=…]`, turn it into a clickable link. Fix with `rich.markup.escape` when
touching those commands.

New outputs need the same treatment. Spam and counterfeit tokens are recognised
by `spam.verdict()` and never priced as the real asset.

## The local web server

Any web page in the user's browser can send requests to 127.0.0.1. So:

- `chainrecon serve` binds 127.0.0.1 by default and then accepts only the Host
  names `127.0.0.1`, `localhost` and `::1` (no DNS rebinding).
- `/api/*` refuses requests marked cross-site or same-site by `Sec-Fetch-Site`, or
  carrying an `Origin` that is not the server's own.
- A link with `?address=…` fills in the form but does not start an investigation;
  starting one spends the user's API quota and sends the address to third parties.
- `--host 0.0.0.0` exposes an unauthenticated API to the network; documentation
  must not recommend it.

## Privacy

Every address the user investigates is sent to the chain's API and, for prices
and labels, to CoinGecko, tonapi and Tronscan. This is inherent and documented,
but a change must not add a host that receives addresses without saying so in
its design.

**Known gap:** `--offline` covers transfer histories and freeze checks only.
Balances (`chains.balance`), CoinGecko prices and tonapi/Tronscan enrichment still
contact the network, so an "offline" run can still send the address out. See
`openspec/specs/network-access/spec.md`.

## Supply chain

- Third-party front-end code is vendored, not loaded from a CDN:
  `web/vis-network.min.js` is vis-network 9.1.9 from npm (sha256
  `9u46ZWDdK8f84LCBSaMPIRHnglXFu2d+AsZResx3A3k=`). Replacing it requires checking
  the new file against the npm package.
- Dependencies are typer, rich, requests, flask and fpdf2. A new dependency needs
  a reason in the proposal.
- Label data (`labels/known.json`) changes only with a recorded `source` and
  `source_kind`; `chainrecon labels audit` must report no invalid addresses.
