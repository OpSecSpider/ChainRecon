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

Anyone can deploy a token with any symbol, put any comment in a TON transfer or
any memo in an XRP payment, issue an XRP Ledger token with any currency code, or
name a TON account. Those strings reach every output:

| Output | Defence | Where |
|---|---|---|
| Web UI | every value goes through `esc()`; links through `safeUrl()` (http/https only); vis-network titles are plain text | `web/index.html` |
| HTML case file, evidence pack | `untrusted.html`; embedded JSON has every `<` written as `<` | `report.py`, `evidence.py`, `casefile.py` (also a Content-Security-Policy meta tag and http/https-only links) |
| Markdown case file, evidence pack, guidance | `untrusted.md` (backslash-escapes `` \`*_[]<>\|~ ``, one line) / `md_code` / `fence`, so text cannot open a link, raw HTML or a table row | `report.py`, `evidence.py`, `investigate.py` |
| CSV | `untrusted.csv`: text starting with `=`, `+`, `-`, `@`, tab, CR or LF (also after leading spaces) gets a leading `'`; the web UI quotes every cell | `export.csv_safe`, `index.html` `downloadCsv` |
| GEXF / GraphML | `untrusted.xml` / `xml_text` (escaped, XML-forbidden characters removed) | `export.py` |
| Terminal | `untrusted.rich` (markup escaped, C0/C1 control codes removed) | `render.py`, `cli.py` (`_t`) |
| PDF | plain text through fpdf2 (no markup); `case export` also draws rectangles and lines, and writes Courier text as Latin-1 | `evidence.py`, `casefile.py` |

URLs from these sources are shown as text, never turned into links.

## Imported label data is attacker-controlled too

`update-labels` imports community datasets (ScamSniffer, GraphSense TagPacks,
eth-labels, wallet-attribution, Ransomwhere) to which anyone can open a pull
request. Treat every name, category and upstream URL in them like chain data:

- `bulk.replace_dataset` strips control codes on import; every output escapes the
  rest through `untrusted.py` (table above).
- A label is a claim, not a verdict. Each row keeps its dataset, upstream, licence
  and strength; `labels why` and reports show them, and strength 1 is marked weak.
- Only the current official list sets `sanctioned`; a community dataset's sanctions
  tag stays a dated claim. Heuristics never become labels.
- A wrong curated label is disputed in `known.json` (no risk until reviewed); a
  wrong imported label can be hidden on this machine (`labels hide`).
- TagPacks are YAML: PyYAML is an optional extra (`[labels]`) and only the safe
  loader is used (`safe_load` / `CSafeLoader`). The TagPacks zip is read in memory,
  never extracted to disk.
- A failed or empty download keeps the previous copy; nothing partial is stored.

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

Every address the user investigates is sent to the chain's API (for Optimism without
a paid Etherscan plan: api.blockscout.com with `BLOCKSCOUT_API_KEY`, else
explorer.optimism.io; for Gnosis: api.blockscout.com only, with that key) and, for labels,
to tonapi and Tronscan. api.chainabuse.com receives the address or domain the user asks about, and `CHAINABUSE_KEY` in the Basic authorization header, only from `chainrecon chainabuse` and the web UI's POST-only check button, at most once a second and within a local monthly budget (default 10); its answers stay in `~/.chainrecon/chainabuse.sqlite` (personal, non-commercial terms: never in `known.json`, label updates or graph exports; case files carry links, not report texts; report texts are inserted into the page as text). CoinGecko receives native coin ids only; DefiLlama
(coins.llama.fi) receives the contracts of tokens the address holds, which
together can point to the wallet, but not the address itself. With *USD: on the date*
DefiLlama's `batchHistorical` receives coin keys and UTC day timestamps (up to 1,000
days a listing, rounded to the day and mixed with the listing's other coins): the
pattern of days can hint at a wallet's activity, but no address, hash or key is sent. `update-labels` sends no address:
it only downloads from raw.githubusercontent.com, github.com / codeload.github.com,
zenodo.org, with `--okx`, www.okx.com / static.okx.com and, with `--opensanctions`,
data.opensanctions.org (public dataset files over https; no address, key or user data
is sent, and an artifact URL pointing elsewhere is refused) and, with `--icij`,
offshoreleaks-data.icij.org (one GET for the public Offshore Leaks archive, with
`If-Modified-Since` once a copy is stored; no address, entity name, key or user data
is sent, a redirect to another host is refused). Matching ICIJ names against entities
runs locally; the ICIJ REST and Reconciliation APIs are not used, because they would
receive the names under investigation. With `--bitcoinheist` it also contacts
archive.ics.uci.edu (one GET for the public BitcoinHeist zip; nothing else is sent,
a redirect to another host is refused, the file is deleted after import). Mining
pool names and coinbase tags from mempool's list are untrusted text: tags are
compared as literal substrings, never compiled as regular expressions, and names
are printed as text (escaped in the web page). This is inherent and documented,
but a change must not add a host that receives addresses without saying so in
its design.

When it reads the history of a Bitcoin P2WSH address that was never spent,
ChainRecon also calls mempool.space's Lightning index
(`/api/v1/lightning/channels/txids`) with the address's funding transaction ids — public data, sent to the host that already
received the address; no address is in that request. It is not called with
`--offline`, nor for Litecoin or Dogecoin.

THORChain's Midgard (`gateway.liquify.com`, or `CHAINRECON_MIDGARD_URL`) receives,
during `trace`, `report`, `investigate` and `crosschain`, only the hashes of transactions
the chain data already shows as THORChain deposits or payouts (to or from a router, or
with a THORChain OP_RETURN memo) — public transactions of THORChain's own vaults, never
the address under investigation. The hash still tells the gateway that someone looked at
that swap. `chainrecon thorchain ADDRESS` sends the address the user typed and says so
before it asks. Midgard's answer (memos, addresses, asset names, refund reasons) is
untrusted text: cut to 200 characters, escaped in HTML and neutralised in CSV, and a
"continue there" command is printed only for an address that validates on its chain.

MAYAChain's Midgard (`midgard.mayachain.info`, or `CHAINRECON_MAYA_MIDGARD_URL`) receives
the same kind of hash: a transaction to or from a MAYAChain router, or a Bitcoin-like memo
transaction that THORChain's Midgard has no record of — so such a hash reaches both
hosts. No address under investigation is sent; `chainrecon mayachain ADDRESS` sends the
address the user typed and says so first. Its answers are treated like THORChain's.

Chainflip's status API (`chainflip-swap.chainflip.io`, or `CHAINRECON_CHAINFLIP_URL`)
receives only the hash of a deposit the chain data already shows as Chainflip's (to a
Vault, through a channel address that passed the funds to a Vault, or a Bitcoin vault
swap) — or the hash, swap id or channel id the user gives `chainrecon chainflip`. It never
receives an address: the command refuses one. The hash still tells the host that someone
looked at that swap. Its answer (addresses, asset names, failure reasons) is untrusted
text: cut, escaped in HTML, neutralised in CSV, and a "continue there" command only for an
address that validates on its chain. The host's rate limit is respected (4 s apart, no
retry, stop after 429); ChainRecon does not bypass Cloudflare.

The XRP Ledger server (xrplcluster.com, or `CHAINRECON_XRPL_URL`) receives the XRP
address under investigation and, during a trace, the addresses the trace reaches
(their histories and `account_info`, which says whether an account requires
destination tags), like every chain API. Nothing else is sent; no key exists. An
X-address is decoded locally: only its classic address is sent, never its tag.
`CHAINRECON_XRPL_URL`'s path and query are kept out of error text. Memos (decoded
from hex, cut to 200 characters, printable characters only), token currency codes
and the delivered-amount note are untrusted text and go through the same defences
as TON comments. An amount is never taken from a payment's `Amount` field, which a
partial payment can inflate; only the metadata's `delivered_amount` counts.

**Known gap:** `--offline` covers transfer histories, freeze checks and prices
(cache only, change `fix-offline-prices`). Balances (`chains.balance`) and
tonapi/Tronscan enrichment still contact the network, so an "offline" run can
still send the address out. See
`openspec/specs/network-access/spec.md`.

## Supply chain

- Third-party front-end code is vendored, not loaded from a CDN:
  `web/vis-network.min.js` is vis-network 9.1.9 from npm (sha256
  `9u46ZWDdK8f84LCBSaMPIRHnglXFu2d+AsZResx3A3k=`). Replacing it requires checking
  the new file against the npm package.
- Dependencies are typer, rich, requests, flask and fpdf2; PyYAML only as the
  optional extra `[labels]`. A new dependency needs
  a reason in the proposal.
- Label data (`labels/known.json`) changes only with a recorded `source` and
  `source_kind`; `chainrecon labels audit` must report no invalid addresses.
