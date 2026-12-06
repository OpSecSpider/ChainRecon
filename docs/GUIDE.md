# ChainRecon — the full guide

> This is the complete reference. For a short introduction, see the [README](../README.md).

[![selftest](https://github.com/OpSecSpider/ChainRecon/actions/workflows/selftest.yml/badge.svg)](https://github.com/OpSecSpider/ChainRecon/actions/workflows/selftest.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](../pyproject.toml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue)](../LICENSE)

**Open-source OSINT toolkit for crypto investigations.** Give it a suspicious
address: ChainRecon reads the public on-chain history, labels known entities
(exchanges, mixers, bridges, sanctioned and phishing wallets), scores risk with
the reason for every point, and maps where the money went — on Ethereum and the
EVM chains, Bitcoin, Litecoin, Dogecoin, Bitcoin Cash, Tron, Solana, TON and the XRP Ledger.

It is built for the case that actually happens: *someone's crypto was stolen,
here is the wallet — where did the money go, and where can it still be stopped?*
It runs on your machine as a terminal tool and as a local web app with an
interactive fund-flow graph. Nothing you investigate is uploaded anywhere.

![ChainRecon web UI: the fund-flow graph of the Bybit exploiter's address, with its Overview panel](screenshots/graph-overview.png)

## Highlights

- **One-command investigation** — `investigate` follows the money, finds where
  it ended up, saves a case file and tells a victim what to do next.
- **Drain check and evidence packs** — `check` says whether a wallet was
  drained and by whom; `evidence` turns it into a PDF for the exchange or the
  police.
- **Forward and backward tracing** — hop by hop, stopping at identifiable
  entities; step-by-step tracing in the web UI.
- **Cash-out detection** — exchange deposit addresses by behaviour, OKX's signed
  deposit list, TON deposit memos that name one exchange account.
- **Stablecoin freezes** — whether USDT/USDC at an address is frozen and who can
  freeze it.
- **Address poisoning** — look-alike addresses planted in a wallet's history,
  from the victim's side and the attacker's.
- **Clustering** — common-input ownership on Bitcoin, Litecoin, Dogecoin and Bitcoin Cash
  (stored and grown across runs), gas-funding siblings on EVM chains.
- **Labels with provenance** — curated seed, exchange proof-of-reserves lists,
  OFAC and other sanctions lists, ScamSniffer, GraphSense, Ransomwhere; every
  label names its source, licence, date and strength.
- **Watch and alerts** — a loud alert the moment watched funds head for an
  exchange, optionally to Telegram.
- **Reports and exports** — self-contained HTML case files, Markdown, JSON,
  GEXF (Gephi), GraphML (yEd, Cytoscape), CSV (Maltego); a whole case with its
  step graphs as HTML, JSON and PDF (`case export`).
- **Victim reports on request** — `chainabuse` asks Chainabuse (TRM Labs) about
  one address with your own key and keeps the answer on your machine.
- **Self-verification** — `verify` re-derives totals and checks them against
  the chain.

## Contents

- [Quick start](#quick-start)
- [API keys and your privacy](#api-keys-and-your-privacy)
- [Supported chains](#supported-chains)
- [If your crypto was stolen — start here](#if-your-crypto-was-stolen--start-here)
- [Was my wallet drained?](#was-my-wallet-drained)
- [Web UI](#web-ui)
- [Commands](#commands)
- [Capabilities in depth](#capabilities-in-depth)
- [Labels and sources](#labels-and-sources)
- [Reports and verification](#reports-and-verification)
- [Honest limitations](#honest-limitations)
- [Project layout](#project-layout)
- [Usage policy and wrong labels](#usage-policy-and-wrong-labels)
- [Contributing](#contributing)

---

## Quick start

ChainRecon is not published on PyPI: install it from a clone of this
repository. A package named `chainrecon` on PyPI, if one ever appears, is not
this project.

```bash
git clone https://github.com/OpSecSpider/ChainRecon.git
cd ChainRecon
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[web]"
python selftest.py                 # offline checks, no API keys needed
```

Python 3.10 or newer. `[web]` also installs Flask for the web UI and fpdf2 for
PDF evidence packs; leave it off for the terminal tool alone (`[pdf]` adds only
the PDF part, `[labels]` adds PyYAML for the GraphSense import).

Then:

```bash
chainrecon investigate 0xADDRESS --chain eth   # the whole investigation in one command
chainrecon serve                               # web UI at http://127.0.0.1:8000
```

### API keys — what's actually required

| | Needed? | How to get it |
|---|---|---|
| **EVM chains** (Ethereum, BSC, Polygon, Arbitrum, Optimism, Base, Linea, Mantle, Sonic, Unichain, Celo, Abstract, Berachain, World Chain, Sei, HyperEVM, Monad, Plasma, Stable) | **Required** (Optimism: see next row) | Free key at [etherscan.io/myapikey](https://etherscan.io/myapikey) covers Ethereum, Polygon, Arbitrum, Mantle, Sonic, Unichain, Abstract, Berachain, World Chain, Sei, HyperEVM, Monad, Plasma and Stable. Linea and Celo are free too, but every free key shares one daily allowance per chain there, and it is often spent within hours of Etherscan's 00:00 UTC reset. BSC and Base need a paid Etherscan plan; Optimism too, or Blockscout (next row). In both cases ChainRecon says so instead of showing an empty wallet. |
| **Gnosis** | **`BLOCKSCOUT_API_KEY` or a paid Etherscan plan** | No keyless source: read from api.blockscout.com (`chain_id=100`) with the same free Blockscout key as Optimism. Without either, ChainRecon stops and says so before sending any request. |
| **Optimism** without a paid Etherscan plan | Recommended | Read from Blockscout instead. With a free key from [dev.blockscout.com](https://dev.blockscout.com) (`BLOCKSCOUT_API_KEY`; 5 requests a second, 100,000 credits a day) it goes to api.blockscout.com. Without it, the public explorer.optimism.io allows only about 10 requests per half hour — enough for a balance, not for a trace; ChainRecon says when the limit is reached and when it resets. |
| **Avalanche C-Chain** | **Not required** | Read from Routescan's keyless Etherscan-compatible API (Etherscan serves Avalanche on paid plans only). Routescan allows 2 requests a second and 10,000 a day per IP without a key; when the day's allowance is spent ChainRecon says so instead of showing an empty wallet. |
| **XRPL EVM** | **Not required** | History from the chain's own Blockscout explorer (explorer.xrplevm.org), keyless, about 300 requests a minute per IP; ChainRecon sends 4 a second at most. The balance comes from the chain's JSON-RPC (rpc.xrplevm.org), and moves on the chain's Cosmos side (IBC transfers, bank sends, fees) from its Cosmos REST API (cosmos-api.xrplevm.org) and payouts without a transaction from its CometBFT RPC (cosmos-rpc.xrplevm.org), all keyless; ChainRecon sends 2 requests a second to each at most. |
| **Bitcoin, Litecoin, Dogecoin, Bitcoin Cash, Tron, Solana, TON, XRP** | **Not required** | Work out of the box via public endpoints. Bitcoin Cash reads Haskoin's public server, which publishes no rate (too fast gets 429, which ChainRecon waits out) and is also Haskoin's test bench, so it may be restarting now and then. Dogecoin reads BlockCypher's free tier, about 100 requests an hour, so it reads the latest 200 transactions of an address. XRP reads xrplcluster.com, whose quota allows about 1,400 transactions a minute: ChainRecon reads 200 a page, 9 seconds apart. |

```bash
export ETHERSCAN_API_KEY=xxxx           # required for EVM chains only
export BLOCKSCOUT_API_KEY=proapi_xxxx   # optional: Optimism and Gnosis without a paid Etherscan plan
```

On Windows (PowerShell):

```powershell
$env:ETHERSCAN_API_KEY = "xxxx"                            # this window only
[Environment]::SetEnvironmentVariable("ETHERSCAN_API_KEY", "xxxx", "User")   # permanently
```

**About the keyless chains:** Bitcoin, Tron, Solana and TON work with no signup at
all, but their free public endpoints are **rate-limited**. ChainRecon handles
this for you — it caches every response, spaces requests out, and retries with
backoff when a limit is hit. For deep traces you can raise the ceiling with your
own credentials (all optional):

```bash
export TRONGRID_API_KEY=xxxx            # optional: higher TronGrid quota
export CHAINRECON_SOLANA_RPC=https://…  # optional: your own Solana RPC — 1,000 txs of history instead of 50
export TONCENTER_API_KEY=xxxx          # optional: toncenter allows ~1 request/s without it
export TONAPI_KEY=xxxx                 # optional: faster tonapi name lookups on TON
export TRONSCAN_API_KEY=xxxx           # optional: Tron exchange and scam tags from Tronscan
export CHAINABUSE_KEY=xxxx             # optional: victim reports from Chainabuse, asked only by `chainrecon chainabuse` (10 calls a month)
export CHAINRECON_XRPL_URL=https://…   # optional: your own rippled/Clio server — 1,000 txs a page, no spacing
export CHAINRECON_HASKOIN_URL=https://… # optional: your own haskoin-store for Bitcoin Cash, e.g. http://host:3000/bch
```

(In PowerShell: `$env:TRONGRID_API_KEY = "xxxx"` and so on.)

**Solana history depth.** Solana has no "transfers of an address" call: every
transaction is a separate request, and the public endpoint sustains about one
a second. So on it ChainRecon reads the latest **50** transactions of each
address (about a minute); with your own endpoint (a free Helius or QuickNode
key) it reads up to **1,000**, in parallel. `CHAINRECON_SOLANA_MAX_TXS` sets
the number either way.

## API keys and your privacy

ChainRecon ships with **no API keys**. Cloning or installing it gives you the
code and the curated label files, nothing that belongs to anyone else's
account. Every key is **your own**, read only from an environment variable
when a command needs it:

| Variable | Service it goes to | Needed for |
|---|---|---|
| `ETHERSCAN_API_KEY` | api.etherscan.io | EVM chains (free key) |
| `BLOCKSCOUT_API_KEY` | api.blockscout.com | Optimism and Gnosis without a paid Etherscan plan (optional) |
| `TRONGRID_API_KEY` | api.trongrid.io | a higher Tron quota (optional) |
| `TRONSCAN_API_KEY` | apilist.tronscanapi.com | Tron exchange and scam tags (optional) |
| `TONCENTER_API_KEY`, `TONAPI_KEY` | toncenter.com, tonapi.io | faster TON reads and names (optional) |
| `CHAINABUSE_KEY` | api.chainabuse.com | `chainrecon chainabuse` (optional, 10 calls a month free) |
| `CHAINRECON_TG_TOKEN` | api.telegram.org | `watch run --telegram` (optional) |

How your keys stay yours:

- **Set them in your shell profile** (`~/.zshrc`, `~/.bashrc`) or your OS's
  user environment, never in a file inside the repository. `.gitignore`
  already excludes `.env`, `.env.*`, key files and every local database, so
  a stray file is not committed by accident.
- **Each key goes only to the service that issued it** (the table above), in
  a header or the parameter that service asks for. Keys are never written to
  the cache, `transfers.sqlite`, `chainabuse.sqlite`, case files, reports or
  exports, and an error message shows `***` in place of a key or of the
  secret part of a custom RPC URL.
- **Your data stays in `~/.chainrecon`** (or `CHAINRECON_HOME`), outside the
  repository: the cache, stored histories, imported labels, cases, notes and
  Chainabuse answers. Reports go to `~/chainrecon-reports`. None of it is in
  git, so publishing or sharing a clone shares none of it.
- **The web UI listens on 127.0.0.1 only** and refuses API requests from other
  sites, so a web page you visit cannot spend your quota. Do not run
  `chainrecon serve --host 0.0.0.0`: the API has no login.
- **What leaves your machine** is the address you investigate, sent to the
  chain's API and, for labels, to tonapi and Tronscan; price lookups send coin
  ids and token contracts, never the address. `openspec/docs/security.md`
  lists every host and what it receives.

If a key ever ends up in a commit, revoke it at the service and create a new
one: removing it from git does not undo the exposure.

## Supported chains

| Chain | `--chain` | Data source | Model |
|---|---|---|---|
| Ethereum, BSC, Polygon, Arbitrum, Optimism, Base | `eth` `bsc` `polygon` `arbitrum` `optimism` `base` | Etherscan v2 (BSC, Base: paid plan); Optimism: Etherscan paid plan or Blockscout | account |
| Linea (ETH), Mantle (MNT), Sonic (S), Unichain (ETH), Celo (CELO) | `linea` `mantle` `sonic` `unichain` `celo` | Etherscan v2 (Linea, Celo: shared daily free quota) | account |
| Abstract (ETH), Berachain (BERA), World Chain (ETH), Sei (SEI), HyperEVM (HYPE), Monad (MON), Plasma (XPL), Stable (USDT0) | `abstract` `berachain` `worldchain` `sei` `hyperevm` `monad` `plasma` `stable` | Etherscan v2 (EVM side only: no Sei `sei1…` or HyperCore balances) | account |
| Avalanche C-Chain (AVAX) | `avalanche` | Routescan, Etherscan-compatible API, no key (powered by [Routescan.io](https://routescan.io) APIs; C-Chain only, not the X- or P-Chain) | account |
| XRPL EVM (XRP) | `xrplevm` | the chain's Blockscout explorer (explorer.xrplevm.org, Etherscan-compatible API, no key); balance from rpc.xrplevm.org; the Cosmos side (`ethm1…`: IBC transfers, bank sends, fees) from cosmos-api.xrplevm.org and end-block payouts from cosmos-rpc.xrplevm.org, no key | account |
| Gnosis (XDAI) | `gnosis` | Blockscout's multichain API (api.blockscout.com, `chain_id=100`) with `BLOCKSCOUT_API_KEY`, or Etherscan v2 on a paid plan | account |
| Bitcoin | `btc` | mempool.space | UTXO |
| Litecoin | `ltc` | litecoinspace.org | UTXO |
| Dogecoin | `doge` | BlockCypher | UTXO |
| Bitcoin Cash | `bch` | Haskoin (api.haskoin.com, open source, MIT; no key) | UTXO |
| Tron (TRX + USDT-TRC20) | `tron` | TronGrid | account |
| Solana (SOL + SPL) | `sol` | public JSON-RPC | account |
| TON (TON + jettons, e.g. USDT) | `ton` | toncenter v3 | account |
| XRP Ledger (XRP + issued tokens, e.g. RLUSD) | `xrp` | XRPL JSON-RPC at xrplcluster.com | account |

Every network is normalized to the same transfer shape, so `profile`, `trace`,
`funder`, `report` and the web graph behave identically everywhere. The UTXO
chains additionally unlock common-input `cluster`. Tron matters for everyday
victim cases — most romance / "pig butchering" scams move USDT-TRC20 because
fees are near zero. TON matters for the same reason: USDT on TON is built into
Telegram's wallet, so scams that start in a Telegram chat often end there. TON
addresses are accepted in any form (`UQ…`, `EQ…` or raw `0:…`) and shown as
wallets show them (`UQ…`); jetton transfers are reported between the owners'
wallets. XRP accounts are accepted as classic `r…` addresses or X-addresses
(the account plus a destination tag); see [XRP Ledger](#xrp-ledger) below.

## If your crypto was stolen — start here

```bash
chainrecon investigate 0xADDRESS_THE_FUNDS_WENT_TO
```

One command. It follows the money, works out where it ended up, saves a case
file you can send to an exchange or attach to a police report, and then explains
**in plain language what to do next** — which exchange to contact, where to file,
how to keep watching the money, and how to avoid the "recovery services" that
target victims a second time.

It is also honest with you: most stolen crypto is not recovered, and what
matters is speed and whether the funds touch a regulated exchange. The tool
gives you evidence and timing — it cannot move funds or name a person by itself.

**Stolen USDT or USDC?** Check at once whether it is still sitting at the
thief's address — Tether and Circle can freeze it there, and only there:
`chainrecon freeze THEIR_ADDRESS --chain tron`. `investigate` does this too
and puts it first.

**Sent money to an address that looked right?** That is usually address
poisoning — see [below](#address-poisoning). Check your own wallet with
`chainrecon poisoning YOUR_ADDRESS`.

## Was my wallet drained?

```bash
chainrecon check YOUR_ADDRESS --chain ton
```

For someone who just found their wallet empty. `check` reads the wallet's
history and answers in plain language:

- **drained or not** — several signed transfers moving everything (tokens, NFTs,
  then the coin) to one new address within minutes, leaving the wallet empty:
  a program holding your key did that, not you;
- **a mass drain?** — whether the same address emptied other wallets in the same
  hour (leaked keys from a shared service or tool, not a scam aimed at you);
- **is the key still in use?** — money that arrived after the drain and was
  taken too;
- **where the money went next** — exchange deposits with the memo that names the
  account (see [Exchange deposits with a memo](#exchange-deposits-with-a-memo));
- **what to do now** — what is still on the wallet worth moving (on TON: real
  jetton balances and NFTs from trusted collections, not airdropped spam), and
  who to report to.

It also names any payment the wallet made to an address on a phishing or
sanctions list (ScamSniffer's phishing blacklist and OFAC's, downloaded with
`chainrecon update-labels`). A fake site or a signed token approval takes money
in one transfer, so there is no burst to find, but the destination gives it
away.

The web UI has the same check as **Was I drained?** in its **Checks** menu.

### An evidence pack for the exchange and the police

```bash
chainrecon evidence YOUR_ADDRESS --chain ton --lang en   # for the exchange
chainrecon evidence YOUR_ADDRESS --chain ton --lang ru   # for a police report (Russian)
```

Turns the check into a document to send: a summary of the theft, every
transfer out of the wallet with its explorer link, the path to the exchange
deposit and its memo with the hash of each hop, a precise request to the
exchange (freeze the account behind the memo, preserve KYC, login and
withdrawal records) and to the police (request them through the exchange's
law-enforcement channel), and how it was established — so anyone can check it.
Name, contact and signature are left blank to fill in. Saved as a printable
**PDF** (A4, every transaction a clickable link), plus HTML, Markdown and JSON;
the **Was I drained?** view has PDF and HTML downloads in both languages.

The PDF needs the `pdf` extra (part of `web`): `pip install -e ".[pdf]"`.
It uses a system font with Cyrillic — Arial or Segoe UI on Windows and macOS,
DejaVu, Liberation or Noto Sans on Linux — or the `.ttf` named by
`CHAINRECON_PDF_FONT`. Without them the pack is still saved, as HTML to print.

## Web UI

```bash
chainrecon serve            # then open http://127.0.0.1:8000
```

| Transfers, sortable, with USD | Assessment: the verdict and what it rests on | Dark theme |
|---|---|---|
| ![Transfers tab](screenshots/transfers.png) | ![Assessment view](screenshots/assessment.png) | ![Dark theme](screenshots/graph-dark.png) |

Paste an address, pick a chain, and get an interactive fund-flow
graph: nodes coloured by what they are, arrows showing where value went, click a
node for its full profile, click a transfer line to open it on the block
explorer. A side panel shows the profile, the label's entity, first-funder
chain, off-ramp check, the address's cluster and whether USDT/USDC at the
address is frozen. Tabs add the assessment, the timeline and the list of who sent
funds here; the **Checks ▾** menu next to them opens the victim's checks — address
poisoning (look-alikes planted in the wallet's history, and payments lured by this
address) and **Was I drained?**. In the **Export ▾** menu, **Case file** downloads the same one-page
HTML report `chainrecon report` writes; **Gephi**, **GraphML** and **CSV**
download the graph for Gephi (with its layout and colours), yEd or Cytoscape,
and Maltego — each address with its entity, stored cluster and risk, and the
counterparties the trace left out as one "+N recipients" node. The page's address is a link to the investigation
(`/?address=…&chain=…&direction=…&depth=…&tab=check`), ready to bookmark or
send. Everything runs on your machine — nothing is uploaded anywhere.

The toolbar is one row: address, chain, asset, mode, **Investigate**, then **⚙** —
the trace settings (direction, depth, grouping). The ⚙ button names whatever differs
from the defaults (→ out, depth 3, no groups), e.g. "⚙ ← in · depth 4", so a setting
from a link is never hidden. **File ▾** holds *Save investigation*, *Open* and *From a
case…*; **Export ▾** holds *Case file*, *Gephi*, *GraphML* and *CSV*. Menus work from
the keyboard (Enter or Space opens, arrows move, Escape closes). On the graph, **Fit**
and **Undo** (↶) sit above the zoom buttons; **Legend** in the bottom-left corner lists
the node colours, and a "◇ N flow patterns" chip there unfolds the patterns found. The
line "4 addresses · 3 transfers · …" is at the end of the tab row.

The page is light by default; the ☾ button in the header switches to a dark theme
(☀ switches back). The browser remembers the choice, and switching keeps the graph,
the selected node and the side panel as they are. Exported files keep their own
colours.

**Step by step.** Switch the mode from *Auto trace* to *Step by step* and the graph
starts with the address alone. Click a node and open its **Transfers** tab: newest
first or grouped by counterparty, filtered by direction, with dust, look-alike
addresses and fake tokens hidden (and counted; one switch shows them). Tick the
transfers or counterparties you want — or *Add all outgoing / incoming* — and only
those join the graph; **Undo** (↶ on the graph) takes the last addition back. An auto-trace graph can
be continued the same way. Parallel transfers between two addresses are one arrow
labelled with the total and count; an arrow of one transaction opens it on the
explorer, an arrow of several lists them in the panel. Click a column header in
**Transfers** to sort by date (newest or oldest first), amount or USD — a second click
reverses it; the counterparty view sorts by transfers, total, USD or the latest transfer.
The whole list is sorted, not just the page shown. USD is at today's price, so within one
asset it orders like the amount; switch **USD: on the date** to value each transfer at
its asset's price on that UTC day (DefiLlama; ≈ marks a price found further from
midnight or of low confidence) and sort by that. Day prices are kept in `cache.sqlite`,
so a listing is priced once and then offline; one listing sends at most 10 requests
(`CHAINRECON_HIST_PRICE_REQUESTS`, 1–50) and says how many days were left unpriced —
ask again to price the next ones. When the history read was cut, oldest first says it is
the oldest of the transfers read. Exchanges, mixers, bridges and
addresses with a cut history load their transfers only when you ask. A graph holds at
most 300 addresses and 3000 transfers (an addition that would pass that is refused
whole). Add a note to any address, then **File ▸ Save investigation** to download
`chainrecon-steps_<chain>_<address>.json`; **Open** draws it again later without
fetching anything (a file that is malformed or over the limits is refused). The page
warns before you close it with unsaved steps or notes.

**Axelar legs on the page.** A transfer to or from an Axelar address (XRP Ledger
multisig, ITS) shows under its counterparty where the funds went or came from on the
other chain and what Axelarscan says about it — as far as `chainrecon trace` or an
earlier lookup stored it; listing transfers makes no Axelar request. A row not read
yet offers *Look up the Axelar leg*, and *Look up this page's Axelar legs* does up to
50 rows at a time (about 2 s each: one transaction read and up to three Axelarscan
requests, all stored). *continue there* opens the other side (another chain ChainRecon
reads) as a filled-in step-by-step investigation in a new tab; press Investigate to
start it. In *Auto trace*, an arrow into or from Axelar lists the same lines in the
panel, from the store only, so the trace stays fast; legs not read yet are named
with where to look them up. Lookup caps (Axelar, THORChain, Chainflip) count per
request in `serve`, as per command on the command line.

**Overview: flows, counterparties, panel width.** The *Profile* card counts incoming
and outgoing transfers with what was received and sent (USD at today's price when
known). Dust stays in the totals and is counted; fake tokens, look-alikes,
self-transfers and CoinJoin rows are left out and named. Token totals come only from
token rows already stored — trace a token first; Overview never starts a token read. The
*Counterparties (direct)* card is a ring: received on the left, sent on the right,
split by who the other side is — sanctioned, scam / hack, mixer, exchange, bridge /
swap, mining, other service, unlabelled, no counterparty. Click a segment or a legend
row to list its counterparties; click one to open its Overview. On Bitcoin-family
chains an unlabelled counterparty in a stored cluster with a labelled member counts
under that member's category, marked "via cluster (heuristic)". This is direct
exposure only (who the address paid or was paid by), read from the same rows as the
profile; it makes no extra request. Drag the panel's left edge (or focus it and use
←/→) to make it wider or narrower — up to 60% of the window; the width is kept in
the browser, and a double-click on the edge resets it.

**Indirect exposure (heuristic).** Under the ring, *Look further (indirect)* (hops
1–3, default 2) follows the unlabelled counterparties to the next labelled one and
draws the answer as an inner ring under the *Unlabelled* segment. Money sent is
followed forward through what each intermediary sent *after* it received from the
address; money received backward through what it got *before* it paid the address.
At each hop the amount is shared pro rata among those transfers — a model, not a
fact; each reached counterparty shows the path that carried most of its share. Labelled
counterparties end a path. The rest is *unresolved* with its reason: hop limit, read
budget, not stored (offline), too small (under 1% of the unlabelled value), busy
address (1 000+ transfers or a cut read — likely an unlabelled service), not seen
moving on, loop, read error. It reads one history per intermediary, store first, at
most 25 per request (`CHAINRECON_EXPOSURE_READS`, 1–200); on paced sources the first
run takes minutes (18 Bitcoin reads ≈ 3 min), a repeat comes from the store in
seconds. `chainrecon exposure ADDRESS --indirect` prints the same; `--json` gives the
route's answer.

**Summary nodes.** When one step adds more than 20 new counterparties in one
direction, the 20 largest are drawn and the rest become one dashed node,
"+N addresses". Click it to see them, tick some and **Expand chosen** (or **Expand
all**); **Undo** takes an expansion back like any step. The auto trace follows the
largest three counterparties of each address; the ones it left out appear as
"+N more recipients" (or senders), and **Load them** lists them so you can add the
ones that matter. For a large case, raise the limits when you start the server:

```bash
chainrecon serve --graph-nodes 600 --graph-transfers 8000 --graph-fanout 30
```

(ranges 50–1000 addresses, 100–10000 transfers, 5–100 per summary).

**Entities and clusters on the graph.** Hover a node to see the entity its label names
and, on Bitcoin, Litecoin, Dogecoin and Bitcoin Cash, the common-input cluster stored for it (`cluster`).
**Group by entity** (under ⚙) draws seven Binance deposit addresses as one node, "Binance · 7
addresses", with their arrows joined; **Group by cluster** does the same for addresses of
one stored cluster, drawn dashed and marked *heuristic*. Click a group for its addresses
and **Ungroup**. These facts come from this machine's label database and clusters —
nothing is fetched — and they are never saved into the investigation file.

The web UI exists so non-technical victims can use the tool at all: a form and
a picture, instead of command-line flags.

## Commands

```bash
# The one-command investigation (recommended starting point)
chainrecon investigate 0xADDRESS --chain eth

# What is this address? (local label DB, works offline)
chainrecon label 0x28c6c06298d514db089934071355e5743bf21d60
chainrecon chainabuse 0x…               # victim reports from Chainabuse (CHAINABUSE_KEY; 10 calls a month, answers kept)

# Balance, activity window, risk, top counterparties — on any chain
chainrecon profile 0xADDRESS --chain eth
chainrecon profile bc1qADDRESS --chain btc

# Who it deals with, by category; --indirect follows unlabelled counterparties
# (pro rata, up to --hops 1–3) to the next labelled one — heuristic, one read each
chainrecon exposure 0xADDRESS --chain eth --indirect --hops 2

# Follow the money, hop by hop, as a coloured tree
chainrecon trace 0xADDRESS --depth 4 --branching 3

# Trace backwards instead: where did this wallet's funds come FROM?
chainrecon trace 0xADDRESS --direction in

# Trace a token rather than the native coin (most thefts are stablecoins)
chainrecon trace 0xADDRESS --asset usdt --depth 4

# Save the traced graph: Gephi (with its layout and colours), yEd / Cytoscape, Maltego / Neo4j
chainrecon trace 0xADDRESS --depth 4 --export case.gexf
chainrecon trace 0xADDRESS --depth 4 --export case.graphml
chainrecon trace 0xADDRESS --depth 4 --export case.csv
```

In Gephi's import dialog untick **Auto-scale** (under *More options*): it
stretches the positions without the node sizes, and the addresses shrink to
dots under their own edges. Don't run a layout either — the file already has
one.

```bash
# Token holdings, valued in USD
chainrecon tokens 0xADDRESS

# Is the site the victim used a known phishing site? (offline, after update-labels)
chainrecon domain check https://claim-x.app/airdrop opensea.xyz

# Who bootstrapped this wallet's first gas? Follow it toward a KYC point
chainrecon funder 0xADDRESS --hops 6

# Is the USDT/USDC at this address frozen by Tether/Circle — and who can freeze it?
chainrecon freeze TADDRESS --chain tron

# Address poisoning: look-alike addresses planted in a wallet's history
chainrecon poisoning TADDRESS --chain tron

# Is this an exchange deposit address (i.e. the cash-out point)?
chainrecon offramp 0xADDRESS

# Bitcoin, Litecoin, Dogecoin: the wallets owned by the same person (stored; run again to grow)
chainrecon cluster bc1qADDRESS
chainrecon mixers show blender          # a custodial mixer's published addresses and cluster

# Tornado Cash: possible withdrawals of an address's deposits (heuristic; sync the pools once first)
chainrecon tornado sync
chainrecon tornado link 0xADDRESS

# Who fed this wallet? In a mass theft, that's the victim list → CSV
chainrecon victims bc1qADDRESS --chain btc --depth 1 -o victims.csv

# When did the money move? Spots automated sweeps vs ordinary use
chainrecon timeline bc1qADDRESS --chain btc

# Follow funds across chains: THORChain/MAYAChain/Chainflip swaps (their own records), then bridges
chainrecon crosschain 0xADDRESS --window 48

# Ask THORChain's or MAYAChain's Midgard about one swap (hash) or one address (the address is sent)
chainrecon thorchain 0xTXHASH
chainrecon thorchain bc1qADDRESS --pages 4 --json
chainrecon mayachain bc1qTXHASH

# Ask Chainflip's status API about one swap: a deposit hash, a swap id or a channel id (never an address)
chainrecon chainflip 0xDEPOSITHASH
chainrecon chainflip 2126115 --json

# Watch addresses; alert loudly the moment funds head for an exchange
chainrecon watch add TADDRESS --chain tron --note "my stolen USDT"
chainrecon watch run --interval 300     # or --once for cron / Task Scheduler

# An investigation kept as a file: addresses, roles, notes, snapshots
chainrecon case new mycase --note "what happened"

# Full investigation as a case file to send: one HTML page (plus Markdown + JSON)
chainrecon report 0xADDRESS --depth 3

# Re-derive an address's totals and check them against the chain
chainrecon verify bc1qADDRESS --chain btc

# Refresh label lists (OFAC sanctions, ScamSniffer, GraphSense, …)
chainrecon update-labels
chainrecon update-labels --okx                 # + OKX's ~300k signed deposit addresses (~80 MB once)
chainrecon update-labels --opensanctions       # + OpenSanctions lists (CC BY-NC 4.0, see below)
chainrecon update-labels --icij                # + ICIJ Offshore Leaks names (~73 MB, see below)
chainrecon update-labels --bitcoinheist        # + BitcoinHeist ransomware addresses (~116 MB once, see below)
chainrecon update-labels --etherscan-derived   # + labels copied from Etherscan (off by default, see below)

# Where a label comes from, and who is behind it
chainrecon labels why 0xADDRESS

# Known hacks: the curated incident catalogue and the addresses tied to each
chainrecon hacks list
chainrecon hacks show bybit-2025
chainrecon labels entity binance --limit 20

# Launch the web UI / list chains
chainrecon serve
chainrecon chains
```

Example trace output:

```
🔴 0x098B716B…3E2f96  [Ronin Bridge Exploiter (Lazarus)]
├── ──33568.15 ETH (1 tx) ≈$63.8M──▶ 🔴 0x35fb6f6d…26d4b1  [OFAC SDN (sanctioned)]
│   └── ↳ trail ends here (identifiable entity — subpoena / off-chain)
└── ──25127.51 ETH (1 tx) ≈$47.7M──▶ ⚪ 0xf7b31119…5cf1be
    └── ──4100.00 ETH (41 tx) ≈$7.8M──▶ 🟣 Tornado Cash: 0.1 ETH
        └── ↳ trail ends here (identifiable entity — subpoena / off-chain)
```

Legend: 🟢 exchange · 🟣 mixer · 🔴 sanctioned/scam · 🌉 bridge · ⚪ unknown

---

## Capabilities in depth

### Tracing (forward and backward)

`trace` follows the largest transfers recursively and stops at identifiable
entities — that's the OSINT handoff point. `--direction out` (default) answers
"where did the money go"; `--direction in` answers "where did this wallet's
money come from", which is how you vet a suspicious address or find a victim's
source of funds. Forward — where stolen money went; backward — how a wallet was
funded in the first place, which is how you tie an anonymous wallet to
something identifiable.

### Cases — an investigation kept as a file

An investigation rarely fits one address. `case` keeps the addresses (any
chain, each with a role: victim, suspect, intermediary, exchange, mixer, bridge
or other), a log of notes, and the last snapshot of each address. `refresh`
reads them all again and says what changed: a balance that went down, new
activity since the last look.

```bash
chainrecon case new ronin --note "Ronin bridge exploit, March 2022"
chainrecon case add ronin 0x098b…2f96 --chain eth --role suspect --note "exploiter"
chainrecon case note ronin "asked Binance for KYC on the first-gas withdrawal"
chainrecon case refresh ronin        # what moved since the last refresh
chainrecon case show ronin           # addresses, current labels, last snapshot, the log
chainrecon case add-graph ronin chainrecon-steps_eth_0x098b.json --title "first hops"
chainrecon case drop-graph ronin 1   # graph numbers stay with their graphs
```

`case add-graph` keeps a step graph saved from the web UI with the case (checked
first, at most 20 per case); in the web UI, **File ▸ From a case…** opens it again. The web
server only reads cases, it never writes them.

```bash
chainrecon case export ronin                       # ronin-case.html, .json (+ .pdf with the pdf extra)
chainrecon case export ronin --graph 2 --group entity
chainrecon case export ronin --graph 1 --format graphml   # one step graph for Gephi, yEd, Maltego
chainrecon case patterns ronin                     # flow patterns in the step graphs (leads, not labels)
```

`case export` turns the case into a file to hand over: its addresses with label,
entity, cluster and risk, its notes, and each step graph drawn with its summaries
(and groups with `--group`), the notes on addresses and the transfers (up to 1000 per
graph in the HTML and PDF; all of them in the JSON). It fetches nothing; the file says
on which date the labels are this machine's.

A case is one JSON file in `~/.chainrecon/cases/`. Every `case` command also
takes a path to a `.json` file, so handing a case to a colleague is sending the
file.

### Watch & alerts — catching the cash-out

The only window to freeze stolen funds is the moment they reach an exchange
deposit. Victims can't monitor a chain 24/7. `watch` keeps a list of addresses,
detects new activity and raises a **loud HIGH alert** the instant funds move
toward an exchange (directly, or to a detected deposit address); quieter notices
for other movement. It only alerts on activity *after* an address is added, and
never double-alerts.

It works on every supported chain and watches the native coin **and the
stablecoins** (USDT, USDC) — on Tron, stolen money is almost always USDT.
Counterfeit "USDT" and zero/dust transfers from address poisoners do not
alert; they are summed up in one line per address with a warning never to copy
those senders. Each check reads fresh data.

```bash
chainrecon watch add TADDRESS --chain tron --note "victim funds"
chainrecon watch list
chainrecon watch run --interval 300     # continuous
chainrecon watch run --once             # single check, for scheduled tasks
```

Optional Telegram alerts: set `CHAINRECON_TG_TOKEN` and `CHAINRECON_TG_CHAT`,
then pass `--telegram`. Each alert carries the chain, amount, asset and a link
to the transaction.

### Stablecoin freezes

Tether and Circle can freeze USDT and USDC at any address. For a victim of a
stablecoin theft that is the one lever that actually stops the money — while it
is still there. `chainrecon freeze` reads the issuers' own contracts (USDT's
`isBlackListed`, USDC's `isBlacklisted`, balances; token-account state on
Solana) on Ethereum, Tron and Solana, and answers three things: how much is
there, whether it is already frozen, and if not, who can freeze it:

- **Tether** freezes USDT at the request of law enforcement, often before a
  court case — so the route is the police, quickly
  ([policy](https://tether.to/en/legal/?tab=law-enforcement-requests)).
- **Circle** freezes USDC only on a legal order such as a court order
  ([terms](https://www.circle.com/legal/usdc-terms)), which takes longer.

No API key is needed: Ethereum is read through a public node (set
`CHAINRECON_ETH_RPC` to use your own). `investigate` runs the check on the
address the money went to and makes it the first step; the web UI shows it in
the side panel; a freeze also counts in the assessment. A check that fails is
reported as unknown, never as "not frozen". Other chains carry bridged or
third-party versions of these tokens that the issuers cannot freeze in the same
way, so they are not checked.

### Address poisoning

Wallets show addresses shortened — `TDDD34…rCr9Ps`. A poisoner generates an
address with the same first and last characters and plants it in the victim's
history with a zero-value transfer, a speck of dust or a counterfeit token. The
next time the victim copies "the address I paid last time", they copy the
attacker's. It is common on Tron and Ethereum, and it needs no hacking at all.

`chainrecon poisoning` looks at it from both ends:

- **Your wallet:** pairs of addresses in your history that share their visible
  characters, which one arrived later with bait, and — the part that matters —
  whether you then sent real money to it.
- **The address your money went to:** who paid it real money right after it
  lured them, and which address it was imitating, read from the payer's own
  history. `investigate` and the assessment run this automatically.

Tested on a documented Tron case from August 2026: from the victim's wallet it
finds the 2,527,862 USDT sent to `TDDDHi…rCr9Ps`, a look-alike of
`TDDD34…rCr9Ps`, an address the wallet had paid 8.4M USDT in all. From the
attacker's side it finds the same payment and two more victims of $2.4M and
$2.0M, each lured by a look-alike created three to twelve minutes earlier, and
for all three it names the address that was imitated.

Look-alikes come in three strengths. Matching several characters at both ends is
reported on sight. So is one that copies only the ending, as long as the shared
ending is long enough to be no accident (6 characters on Tron and Solana, 7 on
bech32 Bitcoin, 8 on hex) — one of the three victims above was caught that way,
by `…E1doqb`. Cheap look-alikes that match one or two characters at each end
happen by chance, so they are reported only when they arrived as bait after the
real address was in use.

### Off-ramp detection

Laundered funds reaching an exchange land on a per-user *deposit address* —
there are millions, so none appear in any label list. `offramp` spots them by
behaviour: an address forwarding most of its outgoing value to a labelled
exchange is almost certainly a deposit address, i.e. the cash-out point where
that exchange holds the depositor's KYC. `trace` applies the same heuristic
automatically, turning an anonymous intermediary into "→ Binance deposit (KYC
point)". It works on every supported chain; on Tron and Solana, where deposits
are usually swept as stablecoins, it checks USDT and USDC as well as the native
coin.

#### Exchange deposits with a memo

A TON exchange takes all customers' deposits into one hot wallet and tells them
apart by the transfer comment, the *memo*. The memo is the lead: it names one
account at the exchange, which holds that customer's KYC. `trace`, `profile`,
the web UI and the HTML report show every deposit an address made to an
exchange with its memo:

```
├── ──1280.0000 TON (1 tx)──▶ 🟢 UQCA1BI4QR…la6Yug  [KuCoin hot wallet (memo required)]
│   └── ↳ deposit memo 2093842166 — names one account at KuCoin, which holds its KYC
```

In the fragment-api case this found the attacker's KuCoin account directly, and
the account of the exchange service he cashed out through (its relay deposits
under one memo every time).

#### Bitcoin Cash

`--chain bch` reads Bitcoin Cash from Haskoin (api.haskoin.com) with no key.

- **One spelling.** Bitcoin Cash addresses are written in CashAddr
  (`bitcoincash:q…`/`p…`), and the same coins can be shown as a legacy `1…`/`3…`
  address. ChainRecon accepts both, and the bare `q…` without the prefix, checks
  the checksum, and uses the prefixed CashAddr everywhere: output, stored history,
  labels. A legacy address without `--chain bch` is a Bitcoin address, since the
  two look identical. Shortened addresses leave out the `bitcoincash:` prefix.
- **History** is read newest first, 100 full transactions a call, up to the
  50,000th transaction (Haskoin will not page further; the output says so).
- **Before the split.** Bitcoin Cash shares Bitcoin's history up to block
  478,558 (1 August 2017); `profile` says when transfers read are that old.
  Spends to old pay-to-pubkey outputs have no address, so such a wallet does not
  reconcile in `verify`, as on Bitcoin.
- **CoinJoins.** A CashFusion round is recognised by the marker every fusion
  writes (an OP_RETURN starting `FUZ\0`, then the 32-byte session hash):
  CoinJoin `cashfusion`, confidence `high`. Equal-amount joins match the generic
  `equal-output` rule (`medium`). A trace stops at the round ("CoinJoin
  (CashFusion, 1 tx) — trail obscured"), a cluster skips its inputs, and nothing
  gets a label or risk from it. A CashShuffle round where each player spends one
  coin is probably not recognised.
  **Not read:** CashTokens; an output carrying tokens counts with its BCH value.
- **THORChain** pools BCH: a BCH deposit with a swap memo and a payout to BCH
  are THORChain's record, with `chainrecon trace bitcoincash:… --chain bch`.
- **Labels:** Binance's 42 BCH reserve wallets ship with ChainRecon; OFAC's BCH
  list, GraphSense, OpenSanctions and OKX's signed BCH addresses are kept after
  `update-labels`.

#### XRP Ledger

Exchanges on the XRP Ledger take every customer's deposits on one shared
account and tell customers apart by the **destination tag**. An account that
*requires* destination tags (a flag on the ledger) is such a shared deposit
account; the tag is the lead, the same way a TON memo is:

```
├── ──480.0000 XRP (1 tx)──▶ ⚪ rEb8TK3gBg…8DuaLh
│   ├── ↳ destination tag 568854578 — identifies the depositor at the service, which holds its KYC
│   └── ↳ shared deposit account (requires destination tags) — likely a service; not followed: its other deposits are other customers'
```

The trace stops there, the graph marks the account as terminal, and the tag
goes into the case JSON and the report, ready for a request to the service.
`profile` says when an account requires tags, and an X-address's tag is shown
as the customer you asked about.

What else differs on XRP:

- **Delivered amounts only.** A payment's `Amount` is not what arrived: with
  the partial-payment flag it can promise a million XRP and deliver a drop (a
  known fake-deposit trick). ChainRecon counts only `delivered_amount` and marks
  partial payments. Failed transactions move nothing but their fee.
- **Tokens** are an issuer plus a currency code (`rMxCK….524C5553…` is RLUSD).
  Only RLUSD from Ripple's issuer is priced; any other token shows its issuer
  and no USD value, and an "RLUSD" from another issuer is flagged as counterfeit.
- **DEX and AMM trades** show as "XRP Ledger DEX trade" rows on the account and
  are not followed: the other side is the order book, not an owner.
- **Funder = activator.** An account exists only once a payment of at least
  the reserve creates it; `funder` names that payment ("activated by"), and the
  walk back often ends at an exchange.
- **Reserve.** 1 XRP (plus 0.2 per trust line, offer or other object) is
  locked by the ledger. `profile` shows reserved and spendable; `verify`
  reconciles the balance with what the history's metadata records (transfers,
  fees, escrows, offers) — CONSISTENT, since the ledger publishes no gross
  totals — and says the reserve is locked, not missing.
- **History** is read newest first, 200 transactions a page 9 seconds apart on
  xrplcluster.com (about 40 seconds for the default 5 pages), 1,000 a page on
  your own server (`CHAINRECON_XRPL_URL`). If the cluster's quota is spent,
  ChainRecon waits as long as it asks (up to 90 s) and says so.
- **THORChain** pays out to XRP and takes XRP in with a memo; both are shown as
  THORChain's record, with `chainrecon trace r… --chain xrp` for a payout.
- **Labels:** Binance's 32 XRP reserve wallets ship with ChainRecon; the OFAC,
  GraphSense and OpenSanctions lists keep their XRP addresses after
  `update-labels`.

#### Deposit addresses, labelled outright

OKX signs every address that holds customer funds — over 300,000, nearly all of
them per-customer deposit addresses — and publishes the list with its proof of
reserves. `chainrecon update-labels --okx` downloads the latest one into
`~/.chainrecon/` (about 18 MB once imported). With it, funds landing on an OKX
deposit address are identified the moment they arrive, before OKX sweeps them
onward — which is when a freeze request still has something to freeze. Without
it, `offramp` only recognises a deposit address after it has forwarded the
money. Rows without OKX's signature are ignored, and every address is checked
before it is stored. Only networks ChainRecon reads are kept (in the November
2026 file: Tron, Dogecoin, Ethereum, Solana, Avalanche, Bitcoin, Base, TON,
Arbitrum, Optimism, Polygon, Litecoin, XRP, Linea — about 567,000 addresses);
the import says how many rows it skipped on other networks (Aptos, Filecoin,
Sui… about 112,000), so a network OKX renames shows up as a jump in that number.

### First-funder (deanonymization)

`funder` follows a wallet's funding link backward: whoever sent its first gas,
then whoever funded that funder. A fresh laundering wallet must be bootstrapped
from somewhere, and the chain frequently terminates at an exchange withdrawal —
an identification point. A core primitive for tying "unrelated" wallets to one
controller. On EVM chains, Tron and TON the history is read from its start, so
the first funding of a years-old, busy wallet is found too; Bitcoin and Solana
explorers list newest first, so there it is the earliest of the latest 200
transfers. On EVM chains a first funding sent by a contract (a mixer or bridge
withdrawal, an internal transaction) counts and is flagged.

### Victim lists and timing analysis

Two things a graph shows but can't hand you as evidence.

`victims` walks the money backwards from a consolidation wallet and lists every
address that fed it — amounts, transaction counts, first/last seen, explorer
links — and writes it to **CSV**. After a mass drain that list *is* the set of
victims, in the form an exchange's compliance team or a police report can
actually use.

`timeline` answers *when*. It buckets activity into a histogram and finds the
tightest window containing most of the transfers. This separates a theft from
ordinary wallet use: hundreds of transfers inside minutes is an automated tool
spending keys it already holds, whereas a real owner's activity is spread over
months. The tool says so in plain language rather than leaving you to eyeball it.

```bash
chainrecon victims  bc1qADDRESS --chain btc --depth 2 -o victims.csv
chainrecon timeline bc1qADDRESS --chain btc --buckets 24
```

A worked example — 1,169 swept addresses, 1,082.58 BTC, with the commands to
reproduce it — is in [`cases/coldcard-2026`](../cases/coldcard-2026). A TON one — 200
wallets emptied after a seed leak, followed to a KuCoin deposit memo — is in
[`cases/fragment-api-ton-2026`](../cases/fragment-api-ton-2026).

**Dust is filtered by default.** Addresses that become publicly known get spammed
with tiny transfers, which otherwise bury the transactions that matter and can
flip the timing verdict entirely. Each chain has a dust threshold; override with
`--min-value`, or keep everything with `--include-dust`. Bitcoin history is
paged rather than read one page deep, so an old sweep isn't hidden behind recent
spam.

**On TON, only payments count.** A drainer's collector also receives notes
people send the attacker, dust from look-alike addresses, and gas refunds and
notices from jetton wallets and NFT items. None of those senders are victims,
and `victims` leaves them out. It also counts the NFTs (Telegram usernames,
numbers, domains) each wallet lost — a victim who lost only NFTs is listed too,
with an `nfts` column in the CSV. Failed (aborted) NFT transfers are not counted.

### UTXO clustering (common-input ownership)

The UTXO model of Bitcoin, Litecoin, Dogecoin and Bitcoin Cash enables the strongest
clustering heuristic in blockchain forensics: if several addresses sign the
inputs of one transaction, one party almost certainly controls all of them. The
relation is transitive, so `cluster` follows it: it reads the address's
history, adds every co-signer, reads theirs, and so on, closest members first.

```bash
chainrecon cluster bc1qADDRESS                       # grow the cluster (25 histories a run)
chainrecon cluster bc1qADDRESS --max-reads 100 --max-addresses 2000
chainrecon cluster bc1qADDRESS --json                # every member with distance, via tx, label
chainrecon --offline cluster bc1qADDRESS             # the stored cluster only, no network
chainrecon store clusters                            # stored clusters
```

- **Bounded.** At most `--max-addresses` members (default 500, up to 10,000) and
  `--max-reads` member histories a run (default 25, Dogecoin 5, up to 500); each
  history is the newest 500 transactions (Dogecoin 200). A busy member's history
  takes about a minute from mempool.space, so a run can take a while; Ctrl-C keeps
  what was read.
- **Stored and grown.** Clusters are kept in `~/.chainrecon/transfers.sqlite`; the
  next run on any member continues from the members not read yet. Two stored
  clusters that meet are merged. `--fresh` re-reads members closest first; the
  report says how old the oldest read is.
- **Never complete by accident.** A run that stops says why: "stopped after 25
  histories read — 312 members not read yet", "stopped at 500 addresses", "reaches
  Binance (exchange) — not expanded" (a member labelled exchange, service, mixer,
  DEX or bridge is kept but not read: co-spending with an exchange wallet makes the
  address the exchange's), "over 2,000 addresses — probably a service's wallet",
  or a member's history longer than what was read.
- **Confidence.** `high` on Bitcoin and Bitcoin Cash when every link came from a
  transaction with fewer than 20 input addresses; `medium` when a link came from a
  wider transaction that is not a recognised CoinJoin, and always on Litecoin and
  Dogecoin (CoinJoins are not detected there). Recognised CoinJoin rounds
  (CashFusion included) link nothing.
- **A lead, not proof.** One wrong link — a PayJoin (indistinguishable on chain),
  an unrecognised CoinJoin, a shared custodial wallet — joins two owners, and the
  closure spreads it; every member shows the transaction that linked it so a
  surprising one can be checked. A cluster never gives any address a label or risk
  points. Members' own labels and risk categories are listed as leads.
- **Web.** The side panel of a Bitcoin, Litecoin, Dogecoin or Bitcoin Cash address shows the
  stored cluster (size, confidence, complete or why not) or *Find cluster*; each
  click reads at most 5 member histories (`GET /api/cluster`).

### Custodial mixers (Blender.io, Sinbad, ChipMixer, Bitcoin Fog)

A custodial mixer takes coins into its own wallets and pays out other coins, so a
trail that reaches it ends there. ChainRecon ships a curated record for four of
them, each with how and when it ended (OFAC designation, seizure, the operator's
arrest) and the documents it rests on:

```bash
chainrecon mixers list                     # the mixers, their published addresses, stored clusters
chainrecon mixers show blender             # sources, published addresses, the stored cluster
chainrecon mixers grow blender             # grow its cluster from all published addresses (heuristic)
chainrecon mixers grow blender --max-reads 100 --max-addresses 5000
```

- **Published addresses only.** A mixer's seeds are the addresses a cited source
  attributes to it: the OFAC SDN entries of Blender.io (45) and Sinbad (2), read
  from the sanctions lists `update-labels --opensanctions` imported on this machine
  (never shipped in the repository), and addresses printed in a court or
  government document. None of the documents checked for ChipMixer and Bitcoin
  Fog (the FBI affidavit against ChipMixer's alleged operator, the complaint and
  an opinion in the Bitcoin Fog case) prints one of the service's own addresses,
  so they have none; `mixers show` lists what was checked.
- **`mixer` risk category.** A published address of Blender.io or Sinbad shows its
  entity as the mixer and gets `mixer` (90) beside `sanctions` (100); the type
  stays `sanctioned`.
- **The cluster is a heuristic.** `mixers grow` grows one common-input cluster from
  all the seeds, seeds first, 25 histories a run (up to 500) and 2,000 addresses
  (up to 10,000); the next run continues. Mixer wallets often have long histories,
  so expect "history longer than 500 transactions" and an incomplete cluster. An
  exchange met on the way is not expanded. A member that is not a published
  address is shown as a lead — "probably a Blender.io wallet (heuristic:
  mixer-cluster, medium, 2 hops from an OFAC-listed address via …)" — under
  `label`, `profile`, in trace findings and in the web panel; it never gets a
  label, a type or risk points, and the trace goes on through it.
- **Ordinary clusters stop there.** `cluster ADDRESS` never takes in a mixer's
  wallet: it says "reaches Blender.io (mixer; heuristic cluster) — not expanded".
- **What it claims.** That an address probably held the mixer's coins — not that
  anyone who sent to it did something wrong.

### Tornado Cash: possible deposit ↔ withdrawal pairings (heuristic)

Tornado Cash breaks the on-chain link between a deposit and a withdrawal, so a
trail that reaches a pool ends there. Users often leak the link anyway, and
ChainRecon can list the withdrawals that probably pay out a deposit, or the
deposits a withdrawal probably came from. Ethereum's 0.1, 1, 10 and 100 ETH
pools only.

```bash
chainrecon tornado sync                    # read the pools' events into the local store (resumable)
chainrecon tornado status                  # what is stored per pool
chainrecon tornado link 0xADDRESS          # its deposits and withdrawals with candidates
chainrecon tornado link 0xTXHASH --window 7 --max-candidates 20
chainrecon tornado link 0xADDRESS --read-histories 5   # read 5 recipients' histories first
```

- **Sync once, then extend.** `tornado sync` reads every pool's `Deposit` and
  `Withdrawal` events with your Etherscan key (`getLogs`), and the depositors from
  the routers' `EncryptedNote` events, into `transfers.sqlite`. About 600,000 events
  (November 2026); Etherscan answers these pages slowly (about 1.7 s each), so the
  first download is about a thousand requests and 25 minutes, and the tables take
  about 325 MB. A run makes at
  most 500 requests (`--max-requests`, up to 5,000), prints where it stopped and the
  next run continues; Ctrl-C keeps what was stored. Later runs read only new blocks.
  Nothing else — `trace`, `profile`, `link`, the web — reads pool events from the network.
  A store synced with an older ChainRecon is rebuilt into the smaller layout the first
  time it is opened (one line on stderr, a few seconds, nothing downloaded again); older
  versions cannot open it afterwards.
- **Methods.** Each candidate names the methods that matched, with their evidence,
  and a confidence:
  - `tornado-address-match` (high): the depositor received the withdrawal
    (Tutela §6.1).
  - `tornado-gas-price` (medium): the deposit and the withdrawal (no relayer) paid
    the same gas price and nothing else in the pool near them did; before London
    (block 12,965,000) only, because after it Etherscan logs the effective price,
    not one the user chose (Tutela §6.2).
  - `tornado-linked-addresses` (medium with 3+ transfers, low with 1–2): the depositor
    and the recipient moved funds between each other outside Tornado, in stored
    histories (Tutela §6.3, UZH IV-C).
  - `tornado-multi-denomination` (medium): one address made 3+ deposits over 2+ pools
    within a day, and one address withdrew exactly the same mix within a day after
    them (Tutela §6.4).
  - `tornado-fifo` (low): first-in, first-out order in the pool (UZH IV-D); it only
    ranks. With nothing else, the output says "no linking evidence".
  Where the papers set no parameter (what counts as a unique gas price, the FIFO
  window), ChainRecon's own choice is named. Neither paper reports precision.
- **Caps.** Up to 10 candidates per deposit or withdrawal (`--max-candidates`, up
  to 50), within 30 days (`--window`, up to 365), at most 1,000 events scored each
  (the output says how many were left out). `link` makes no request unless
  `--read-histories N` (up to 25) asks it to read the address's and the best N
  other sides' histories first.
- **Where you see them.** A trace that pays into a pool shows "deposited 10 ETH into
  Tornado Cash: 10 ETH; 1 candidate withdrawal (heuristic)" with up to three
  candidates, and still stops at the pool. `profile` lists the address's deposits
  and withdrawals. In the web panel, an Ethereum address with pool events gets a
  *Tornado Cash (heuristic)* card; *Add to graph* draws a candidate on a step
  graph as a dashed purple arrow, kept in the saved investigation file.
- **What it claims.** That a withdrawal possibly pays out a deposit — not that one
  person made both, and nothing about why. A candidate never becomes a label, a
  type or risk points. Linking is a guess about someone's privacy: check it, and
  do not publish it as a fact. Tornado Cash was removed from the OFAC SDN list on
  2025-03-21; its pools are labelled `mixer`.

### EVM clustering (gas funding)

```bash
chainrecon cluster 0xADDRESS            # Ethereum; --chain bsc / polygon / … for others
```

A new EVM wallet can't send anything until someone gives it coin for gas, so its
first funder is whoever set it up. `cluster` lists the wallets that share this
one's first funder (*siblings*) and the wallets this one funded first
(*children*). Siblings funded the same day with similar amounts — what a script
spinning up wallets looks like — make a strong link. A first funding from an
exchange, mixer, bridge or any contract (an internal transaction) links
nothing: those fund countless unrelated wallets, and the tool says so instead
of listing strangers.

On the Ronin bridge exploiter this finds the 18 laundering wallets it set up
with 1,000–3,300 ETH each in April 2022; from any one of them, its 17 siblings.

### Flow patterns: fan-out, fan-in, cycles (heuristic)

```bash
chainrecon profile ADDRESS --chain btc      # the address's own fans
chainrecon trace ADDRESS --chain eth        # fans of every expanded address, cycles and blocks on the drawing
chainrecon case patterns my-case            # the same over a case's saved step graphs
```

Layering has shapes. ChainRecon names seven of them, with the definitions of
IBM's AML-Data paper (Altman et al., NeurIPS 2023) and thresholds of its own,
printed with each result:

| Pattern | What it means here |
|---|---|
| `fan-out` | one address pays at least 5 different addresses within 24 hours |
| `fan-in` | at least 5 different addresses pay one address within 24 hours |
| `gather-scatter` | a fan-in, then within 24 hours a fan-out of at least half its value |
| `scatter-gather` | at least 3 recipients of one address pay one other address within 24 hours of receiving |
| `cycle` | payments in time order come back to their first sender through 2–6 addresses within 7 days |
| `bipartite` | at least 3 senders pay at least 3 other addresses within 24 hours, each sender paying at least 2 of them and each recipient paid by at least 2 of the senders |
| `stack` | two such blocks in a row: at least 3 recipients of the first are senders of the second, which starts within 24 hours and moves at least half the value |

Each comes with its addresses, time span, value, transactions and a confidence
(`low`, `medium`, `high`). On the DMM Bitcoin hack address `trace` shows
"fan-out: 10 recipients in 1 min, 4,502.89 BTC". The trace tree gets a *Flow
patterns* block, the web page lists them under the graph and in node tooltips,
case files and reports have a *Flow patterns* part, and graph exports a
`patterns` node attribute (CSV: `from_patterns`, `to_patterns`).

They are leads, not findings about an owner. Payroll, airdrops, a shop, refunds
and someone moving coins between their own wallets look the same. A pattern
never gives an address a label or risk points and never changes where a trace
goes. An exchange, mixer, bridge, DEX or other service with a label is never the
centre of a pattern, since fanning in and out is its business; the output says
how many were skipped. Nothing extra is read: patterns come from the transfers
the command has already read, without noise rows (dust, fake tokens) or CoinJoin
rounds. Scatter-gathers, cycles, bipartite blocks and stacks in a trace use only
the drawn addresses, so what is named can be seen on the graph. A stack is shown
instead of its two blocks and of the scatter-gathers that run through its middle.

### Cross-chain tracing (bridges)

When funds cross a bridge the trail ends at the bridge contract and reappears on
another chain, with no free deterministic link between the two. `crosschain`
uses a behavioural heuristic that catches many real cases: launderers frequently
bridge to the *same address* they control on the destination chain, so after a
transfer into a known bridge the tool searches every other supported chain for
an inbound transfer to that address of a similar amount (bridges take a fee)
within a time window. Matches are reported with amount and delay — a strong
**lead, not proof**. Recognised bridges: Wormhole, the canonical Optimism /
Arbitrum / Base bridges, the L1 bridges of Linea, Mantle, Unichain, Celo,
Sonic and World Chain, the ZK Stack shared bridge (Abstract, zkSync Era and
other ZK Stack chains), HyperEVM's HYPE system address (from each project's
own documentation), Axelar's Gateway, Interchain Token Service and Gas Service
on 14 EVM chains, its Solana programs and its XRP Ledger account (from Axelar's
own deployment list; see [Axelar](#axelar-xrp-ledger--xrpl-evm-and-other-chains)), Across, Synapse and Celer cBridge (extend the `"bridge"`
entries in `labels/known.json`). Berachain, Sei, Monad, Plasma and Stable
document only third-party bridges (LayerZero, CCIP, Wormhole…); Avalanche's
docs name only the bridged `.e` tokens, not the Avalanche Bridge's addresses,
so no Avalanche bridge is labelled.

On Celo and Stable the native coin is also an ERC-20 token (CELO at
0x471E…a438, USDT0 at 0x779D…3736). A move made by a contract through that
token shows only as a token transfer, so native history there reads the
token's transfers too and keeps each move once, compared at the token's
precision (USDT0 events carry 6 decimals, native values 18); `tokens` does
not list the coin a second time.

Polygon's POL is also a token at the system contract 0x…1010. A `transfer()`
call on that contract with the POL as transaction value shows in the native
lists as two halves (sender → 0x…1010, then 0x…1010 → receiver), so the trail
used to stop at the contract. Native history on Polygon reads the contract's
token transfers too and puts the real move (sender → receiver) in place of the
two halves. On Abstract every ETH move is also an event of the L2BaseToken
0x…800a; the native lists already hold every move, so that contract is just
left out of `tokens`. Native histories stored before this fix keep the halves
until read again with `--refresh`; `tokens` leaves the coin contracts out of
stored rows at once.

On XRPL EVM, XRP bridged in by Axelar is minted by the chain's bank module: the
explorer lists it only as a transfer of the token 0xEeee…EEeE from the zero
address, with no native transaction. Native history there reads that token's
transfers too, and a mint inside Axelar's ITS `execute` (or a burn when bridging
out) is shown as coming from (or going to) Axelar's ITS, so the trail stops at the
bridge; a mint made by anything else stays "minted by the chain". A plain XRP
send makes no token row, so nothing is counted twice.

### THORChain swaps (cross-chain links)

THORChain swaps coins between chains through its own vaults: a deposit on one
chain (on Ethereum, BNB Chain and Base through the THORChain router; on
Bitcoin, Litecoin, Dogecoin and Bitcoin Cash straight to a vault with the memo in an
OP_RETURN output) and a payout by THORChain's vault on another. THORChain
records both legs, and its indexer Midgard serves that record. ChainRecon reads
it, so the other side of a swap is a **link, not a guess**:

```
├── ──15.92 ETH (1 tx)──▶ 🌉 THORChain: Router
│   ├── ↳ THORChain swap: 15.92 ETH → 0.43816827 BTC to bc1q… on btc, tx D2CF6930ED87… (success)
│   ├──   continue there: chainrecon trace bc1q… --chain btc
│   └── ↳ THORChain router — the swaps are shown on the edge above; …
```

- **What is recognised, and from what.** A transfer to or from a THORChain
  router (the shipped list `labels/thorchain_routers.json`: three Ethereum
  routers since 2021, one on BNB Chain, two on Base; they also show as the
  label "THORChain: Router"), or a Bitcoin, Litecoin, Dogecoin or Bitcoin Cash transaction
  whose OP_RETURN starts with a THORChain memo (`=:`, `SWAP:`, `s:` … for
  deposits; `OUT:`, `REFUND:` for payouts). The same memo marks an XRP payment
  (its `Memos` field), a Tron transaction (its note, `raw_data.data`: TRX and
  USDT) and a Solana transaction (an `spl-memo` instruction; THORChain pools only
  SOL there). MAYAChain (below) uses the same memos.
- **Tron USDT payouts and the vault list.** A USDT payout reaches the receiver
  only as a TRC-20 transfer, which carries no note. So a USDT transfer to or from
  a THORChain vault in the shipped list `labels/thorchain_vaults.json` is read
  once from TronGrid (`gettransactionbyid`, only the hash is sent; counted
  against `--max-swaps`, so a busy receiver may need a higher cap) and marked by
  its memo. The list holds the Tron and
  Solana vaults THORNode lists now and earlier ones found as the signer of
  sampled payouts; they also show as the label "THORChain: Vault". A transfer to
  a vault without a THORChain memo is not a deposit. A USDT payout from a vault
  missing from the list is not recognised; TRX and SOL payouts always are (by
  memo). Maintainers refresh the list with
  `python tools/refresh_thorchain_vaults.py --write` (old vaults are kept).
- **Solana hashes keep their case.** Midgard finds a Solana signature only as
  written (base58); hex hashes are sent upper-case.
- **What is sent, and where.** Only the hashes of transactions recognised that
  way, to THORChain's Midgard at `gateway.liquify.com` (keyless; Liquify states
  50,000 requests a day per IP). No address under investigation and no key.
  `chainrecon thorchain ADDRESS` sends that address, because you ask about it,
  and says so. `CHAINRECON_MIDGARD_URL` points ChainRecon at another Midgard
  (your own node, or another public one); its path and query are kept out of
  error text like an API key.
- **`trace`** shows each swap under the edge into the router or vault, with
  the command to go on on the other chain; the trace itself stays on its chain,
  and a vault is not followed (its history is everyone's swaps). With
  `--direction in`, a payout edge shows where the swap came from. **`report`**
  and **`investigate`** list the swaps under "Cross-chain links" (case JSON
  `cross_chain_links`); no address gets a label or risk points from a swap.
  **`crosschain`** lists the address's swaps before the bridge-timing guesses.
- **Statuses.** `success`, `pending` (no payout yet, or a streaming swap still
  paying out), refunds with Midgard's reason, trade or secured assets that stay
  on THORChain at a `thor1…` address, and payouts on chains ChainRecon does not
  read (Avalanche, Cosmos…) are said as such; a payout on XRP gets a `trace … --chain xrp` command.
- **Limits.** At most 25 Midgard lookups per command (`--max-swaps`, up to
  200); the rest are said as not looked up. Finished swaps are kept in
  `transfers.sqlite` and never asked again; pending ones after 10 minutes.
  `--offline` uses what is stored; `--fresh` asks again. A Midgard failure is
  said on the line and stops further Midgard requests in that command — never
  shown as "no swap".
- Check the payout transaction on the destination chain before relying on it:
  Midgard is THORChain's record, served by a third-party gateway.

**MAYAChain**, a THORChain fork with its own vaults and its own Midgard, is
read the same way, and its swaps are shown as MAYAChain's record
(`MAYAChain swap: 0.0016706 BTC → 0.05953971 ETH to 0x… on eth, …`):

- Its routers on Ethereum and Arbitrum (one each since 2023 and 2024, in the
  same shipped list, label "MAYAChain: Router") mark its EVM deposits and
  payouts; only MAYAChain's Midgard is asked about those.
- A Bitcoin, Litecoin or Dogecoin memo does not say which protocol wrote it.
  ChainRecon asks THORChain's Midgard first and MAYAChain's only when THORChain
  has no record; when neither knows it, the line says so for both. A THORChain
  failure is said as such and is not passed on to MAYAChain.
- What is sent: the same transaction hashes, to `midgard.mayachain.info`
  (MAYAChain's own public Midgard, keyless); `CHAINRECON_MAYA_MIDGARD_URL`
  replaces it. `chainrecon mayachain ADDRESS_OR_TXHASH` asks MAYAChain only
  (and sends the address when you give one, saying so); `chainrecon thorchain`
  asks THORChain only.
- Funds that stay on MAYAChain (trade assets, CACAO, MAYA at a `maya1…`
  address) are said as such; payouts on chains ChainRecon does not read (Zcash,
  Dash, Cardano, RUNE on THORChain) carry that note and no trace command.
  The `--max-swaps` cap counts transactions across both protocols.

**Chainflip** writes no memos; its marks are its vaults and its deposit
addresses, and its swaps are shown as Chainflip's record from its status API
(`Chainflip swap: 5000 USDT → 0.08550786 BTC to bc1q… on btc, tx 403e9d4c291d… (completed)`):

- **What is recognised.** A transfer to a Chainflip Vault (Ethereum, Arbitrum,
  BNB Chain, Tron; shipped list `labels/chainflip_vaults.json`, label
  "Chainflip: Vault"); a transfer into an address that the trace already
  reads and that passes the funds on to a Vault (a deposit channel — Chainflip
  reuses these addresses for many users, so the trace does not follow them);
  a Bitcoin transaction whose second output is an OP_RETURN starting with
  Chainflip's version byte (a vault swap). A transfer from a Vault — including
  a Bitcoin vault — is a Chainflip payout.
- **Payouts are one-sided.** Chainflip's status API knows swaps by their
  deposit, not by the payout transaction, so a recipient's trace says "Chainflip
  payout — the source swap cannot be looked up by payout hash" and sends
  nothing. The trace forward from the sender is where the link is.
- **Bitcoin vaults rotate** every Chainflip epoch (about 2.5 days). The list
  holds the vaults since 2026-09-25 (19 epochs), walked back from a recent payout
  (`tools/refresh_chainflip_vaults.py`); a payout or channel sweep through an
  older vault is not recognised. Deposits to EVM and Tron Vaults and Bitcoin
  vault swaps are unaffected.
- **Vault-swap addresses.** Each epoch also has several Taproot addresses that
  Bitcoin vault swaps are paid into and that are spent alone or together with
  the vault. The list holds them too (kind `btc-vault-swap`, 56 addresses for the 19
  epochs, 2–5 each, each naming its vault), so a payout spending only one of them is a Chainflip
  payout and the address is not followed; `labels why` says "Bitcoin vault-swap
  address of one Chainflip epoch (beside vault …)".
- **What is sent.** Only the hash of a deposit recognised that way, to
  `chainflip-swap.chainflip.io` (the backend of Chainflip's own SDK; keyless).
  Never an address — the API has no address search — and never a key.
  `CHAINRECON_CHAINFLIP_URL` replaces the host (its path and query are kept out
  of error text). `chainrecon chainflip HASH|SWAP_ID|CHANNEL_ID` asks about one
  swap and refuses an address.
- **Slow on purpose.** The host rate-limits hard (a burst of about 45 requests
  was blocked for about 12 minutes), so requests are spaced 4 seconds apart
  (`CHAINRECON_CHAINFLIP_PACE`, at least 1). After a rate limit or failure
  Chainflip is not asked again in that command, each remaining swap says "not
  looked up (rate-limited)", and THORChain and MAYAChain lookups go on.
  Lookups count toward the same `--max-swaps`; finished swaps are kept and not
  asked again; `--offline` and `--fresh` work as for THORChain.
- Not covered: Solana as a deposit chain (a payout to Solana is shown and
  gets a trace command), Polkadot and Assethub legs (named, not read).

### Axelar (XRP Ledger ↔ XRPL EVM and other chains)

XRP moves between the XRP Ledger and XRPL EVM through Axelar, and from XRPL EVM
on to other chains. Unlike a lock-and-mint bridge seen only from one side, an
Axelar transfer names its receiver in the source transaction itself, so
ChainRecon reads the other side from chain data, with no indexer:

- **XRP Ledger → another chain.** A Payment to Axelar's account
  `rfmS3zqrQrka8wVyhXifEeyTwe8AMz2Yhw` carries memos `type=interchain_transfer`,
  `destination_chain`, `destination_address` and `gas_fee_amount`. The trace shows
  the amount sent, the fee, what is left for the receiver, and the receiver:

  ```
  ──16.4999 XRP (2 tx)──▶ 🌉 rfmS3zqrQr…Mz2Yhw  [Axelar (XRP Ledger multisig)]
     ↳ Axelar: 12 XRP sent, fee 0.2 XRP, about 11.8 XRP expected there →
       0xd2f641d990a132f5c20a0beacdd989c4a7030e14 on XRPL EVM — receiver named by the sender
       continue there: chainrecon trace 0xd2f641d990a132f5c20a0beacdd989c4a7030e14 --chain xrplevm
  ```
- **An EVM chain → another chain.** A call to Axelar's Interchain Token Service
  (ITS, 0xB5FB…9e3C on every chain) `interchainTransfer` names the destination chain
  and address in its input (an `r…` account for the XRP Ledger, base58 for Solana).
- **Arrivals.** With `--direction in`, ITS `execute` on an EVM chain carries
  Axelar's message, which names the source chain and the sender; the trace offers
  `trace <sender> --chain <chain> --direction in`. On the XRP Ledger a payout from
  Axelar's account names only Axelar's hub message (`message_id`), not the sender;
  Axelarscan names it (below).

These are links named by the sender, not heuristics and not labels: no address
gets risk points from them.

**Axelarscan's record of both legs.** For every leg the trace shows, ChainRecon
also asks Axelarscan (api.axelarscan.io, Axelar's own indexer, keyless) for the
messages of that transaction and follows the hop through the Axelar hub, at most
3 requests a leg. A second line under the leg says what Axelar's record shows:

```
   ↳ Axelar: 12 XRP sent, fee 0.2 XRP, about 11.8 XRP expected there → 0xd2f6…0e14 on XRPL EVM …
     Axelarscan: arrived on XRPL EVM in 0x589ca5…302430, 11.8 XRP
   ↳ 103× Axelar payouts, 0.602 XRP — the XRP Ledger does not name the sender …
     Axelarscan: 50 of 103 looked up — 50 arrived (0.3 XRP), 53 not looked up (cap of 50; …);
     sent by 0x16a4e49030e2d07d1d58590533651b761841f316 on XRPL EVM
     continue there: chainrecon trace 0x16a4e49030e2d07d1d58590533651b761841f316 --chain xrplevm --direction in
```

The line says arrived (where, in which transaction, how much), failed, still on its
way (with Axelar's status), or "not found on Axelarscan", which is not a sign that
the transfer did not arrive. For a payout on the XRP Ledger, the sender Axelarscan
names gives the `--direction in` command. Where Axelarscan names another receiver,
sender or amount than the chain data, both are shown and the trace keeps the chain
data. Only transaction hashes and Axelar message ids the trace already found are
sent, never an address search. Answers that are final (arrived, failed) are stored
for good; "on its way" and "not found" are asked again after an hour; `--offline`
uses only what is stored. At most 50 legs are looked up per command, apart from the
50 transaction reads; a new run looks up the next ones. Only transactions to or from an Axelar address are read again (one
transaction each, from the chain's own history host); XRP Ledger memos come with
the history read itself. At most 50 such reads per command; the rest are said to be
not looked up, and since every leg read is stored, running the command again
reads the next 50. Many transfers to the same receiver are shown as one line
with their count and sums. Axelar's addresses come from its own deployment list
(axelar-contract-deployments `mainnet.json`, MIT), refreshed by
`tools/refresh_axelar.py`. Other Axelar messages (contract calls) and transfers
made through a token contract instead of ITS are not read. The web page shows the
same legs in its step-by-step listing and on auto-trace arrows (see
[Step by step](#web-ui)).

### XRPL EVM's Cosmos side (IBC transfers, bank sends)

XRPL EVM is a Cosmos EVM chain: the same key is a 0x account and an `ethm1…`
account, and coins also move as Cosmos messages that the EVM explorer does not
list. For every XRPL EVM address ChainRecon also reads the Cosmos transactions of
its `ethm1…` spelling from the chain's Cosmos REST API (cosmos-api.xrplevm.org,
keyless) and puts them into the same history:

- **bank sends** between two accounts are ordinary transfers between their 0x
  spellings, and a trace follows them;
- **IBC transfers out and in** are transfers to or from the account on the other
  chain as the transfer event names it (`osmo1…`), with the channel and the other
  chain's id read from the channel itself. The trace shows them as a link
  (`IBC: 11.737 XRP → osmo102vq…w7pl on Osmosis (osmosis-1) over channel-3; fee
  0.063 XRP`) and stops there: ChainRecon does not read Osmosis or any other
  Cosmos chain. A refund of a timed-out transfer comes back from the channel's
  escrow account, which is labelled `IBC escrow (channel-N → chain id)`;
- **fees** of transactions the account signed count in `verify` but are no
  counterparty;
- **staking rewards, stakes and governance deposits** — the coins a staking,
  distribution or governance message moves between the account and a module
  account — count in `verify` and are listed, but the module (labelled, e.g.
  `XRPL EVM distribution module (staking rewards)`) is no counterparty to follow.
  Votes and validator edits move nothing but their fee. On XRPL EVM validators
  stake the `poa` token, so delegations move no XRP; rewards are paid in XRP.

Transactions made only of EVM messages (`MsgEthereumTx`, any version) are skipped
(the explorer has them). Some coins arrive without any transaction: a governance
deposit's refund, an undelegation's coins at maturity, a community-pool spend. The
chain pays them in a block's end events, so ChainRecon also asks the chain's
CometBFT RPC (cosmos-rpc.xrplevm.org, keyless) for the blocks whose end events move
coins to or from the `ethm1…` account and reads those blocks. Each such transfer is
a row like the ones above (`gov-deposit`, `stake`, `reward` by the module that paid,
else a plain transfer), with `block:<height>` in place of a transaction hash; the
page and the step trace link it to the block on explorer.xrplevm.org. At most 100
blocks are read per address and command; the rest, and blocks the answering node no
longer holds, are said to be unread and read by `chainrecon --fresh` or a run after
24 hours. Only if the block events could not be read does `verify` still name the
deposits and undelegations whose payout is missing, with their count and amount.

Other IBC tokens (ATOM, INJ…) are listed by `tokens` under their base denom, without
a price. Each address reads at most 10 pages of 100 transactions per query and
command; the reads are stored, so a later run asks only for newer ones, and
`--offline` uses what is stored. Both the REST API and the RPC answer from more than
one node, and on 2026-12-04 one of them lacked everything older than about block 3.2
million (42 of an account's 55 transactions, 27 of its 38 payout blocks). So each
search first asks for its total a few times, keeps the largest, and asks a page
again while it comes back short of that total; a stored read whose total fell short
is read again in full.

### Assets & USD values

The tracer follows the chain's native coin by default. `--asset` switches to a
token — most thefts and scams move stablecoins, so this is usually what you
want:

```bash
chainrecon trace 0xADDRESS --asset usdt                   # USDT on Ethereum
chainrecon trace TADDRESS  --chain tron --asset usdt      # USDT-TRC20 on Tron
chainrecon trace UQADDRESS --chain ton  --asset usdt      # USDT on TON
chainrecon tokens TADDRESS --chain tron
```

Token contracts differ per chain, so the registry is chain-aware: `usdt` on Tron
resolves to `TR7NHqje…jLj6t`, on Ethereum to `0xdac17f95…31ec7`. Known symbols
are `usdt`, `usdc`, `dai`, `weth`, `wbtc` on EVM, `usdt`, `usdc` on
Tron/Solana and `usdt` on TON; you can also pass any contract address directly.

Matching is by **exact contract**, which matters: attackers routinely airdrop
fake tokens named "USDT" to poison wallets, and those are ignored rather than
traced. Native coins and tokens are also kept strictly separate — summing TRX
with USDT would be meaningless.

Amounts carry approximate USD values: stablecoins pinned to $1, native coins
priced by CoinGecko, tokens by DefiLlama (`coins.llama.fi`, no key; it receives
the token contracts, never the address). Prices are cached in `cache.sqlite` for
an hour; `tokens` asks for up to 100 token contracts per request and prices at
most 2,000 tokens per command. A token price is the quoted market price, not
what the amount could be sold for: a large airdrop of a thinly traded token can
show a large value. With `--offline` no price is requested: a cached price is used,
whatever its age (`tokens` gives the oldest date), otherwise USD shows as `—`.
USD on a transfer's date (Transfers tab, on request) comes from DefiLlama's
`batchHistorical`, which receives coin keys (`coingecko:ethereum`, `ethereum:<contract>`)
and UTC day timestamps only — never an address or hash.
If a price is missing the output says why (not fetched offline, the source has
no price, the lookup failed, over the cap), and the `tokens` total becomes
"Total (priced tokens)". A missing price is never counted as 0.
Only the real stablecoin contract gets the $1 — a token anyone minted and called
"USDT" is worth nothing.

`tokens` hides spam and counterfeit tokens and leaves them out of the total: a
"USDT" that is not the real contract; a token named after the chain's own coin
("BNB" on BSC, "POL" or "MATIC" on Polygon, "ETH" on an Ethereum L2, "TON" on
TON…), except the few contracts that are the coin itself (CELO on Celo, USDT0 on
Stable, POL's system contract on Polygon, the base-token contract on Abstract,
legacy ETH on Optimism and MNT on Mantle); a name that is a phishing link
("GRAM AT GRAMEVENT.ORG", "USDT - usdtunloсk.соm" with Cyrillic letters in the
domain), and on TON anything the indexer flags as a scam. `--all` lists them
with the reason.

Holdings are the net of the transfers read (in − out per token). When nothing is
left to show, `tokens` says why: no token transfer was found; or N transfers of K
tokens were read but none leaves a positive balance in that part (what came in
was sent on, or came in before it — typical of busy exchange wallets); or the
chain has no tokens (Bitcoin, Litecoin, Dogecoin — `profile` and `trace` read
the coin). On Bitcoin Cash it says CashTokens are not read.

`tokens` reads the latest 1,000 token transfers that count (`--limit` changes
it). When the history is longer, a warning above the holdings says how many
were read and back to which date, so a balance from the part read is not taken
for the whole; when pages ran out first (`--history-pages`), the history-cut
line says so instead.

### Caching & rate limits

Every API response is cached in SQLite under `~/.chainrecon/`, so re-running a
trace — or revisiting an address within one trace — costs no requests. Non-EVM
fetchers additionally throttle per host and retry with exponential backoff on
HTTP 429, so free endpoints degrade gracefully instead of erroring out.

Transfers already read are kept in `~/.chainrecon/transfers.sqlite` and reused for
24 hours, and with `--offline`. Token transfers keep the token's name and, on TON,
the indexer's scam flag (once per token contract), so a token whose name is a
phishing link or bait is hidden the same way whether its history came from the
network or from the store. A store written by an older ChainRecon keeps its rows;
its token histories are read again from the newest transfers on the next online
run, which fills the names (until then, `--offline` judges those tokens by symbol).

---

## Labels and sources

ChainRecon ships a curated seed set (major exchanges, Tornado Cash, bridges,
notable hacks). `update-labels` pulls public lists and merges them into the
local DB in `~/.chainrecon/`:

- **ScamSniffer's phishing blacklist** — about 2,500 EVM addresses of
  phishing sites and wallet drainers, kept by a security team whose lists
  wallets such as Rabby and Phantom use. Labelled `scam`. ScamSniffer stopped
  updating this address file in February 2024 (it now publishes domains, see
  below); the entries are still imported and `labels why` says the list is
  frozen.
- **The OFAC SDN list** — sanctioned addresses on every chain ChainRecon
  traces (Bitcoin, Ethereum and EVM chains, Tron, Litecoin, Solana, USDT/USDC
  on any of them); addresses on other chains (Monero, Zcash, …) are counted
  and skipped. Labelled `sanctioned`; it wins where both lists name an address.
- **GraphSense public TagPacks** (MIT) — about 500,000 attribution tags
  (mostly Bitcoin: exchanges, mining pools, ransomware, sextortion, hacks),
  each citing its own source URL and confidence. Needs PyYAML:
  `pip install -e ".[labels]"`; without it `update-labels` skips them and says
  so. Downloads a ~14 MB archive and adds ~150 MB to the local database.
  Low-confidence tags and CoinJoin participants are stored as heuristics and
  never shown as labels; a sanctions tag here never makes an address
  `sanctioned` (only the current OFAC list does) but names the SDN entity.
- **eth-labels** (MIT repository; github.com/dawsbot/eth-labels; **only with
  `--etherscan-derived`**, see below) — about
  100,000 EVM account labels on Ethereum, BNB Chain, Arbitrum, Optimism and
  Base, scraped from the label clouds of Etherscan-family explorers. Each
  label carries no source of its own, so all are **weak** (strength 1): any
  stronger source wins, and `labels why` shows the strength. Only slugs that
  name a category set a type (phishing/hacks/exploits → `scam`, Tornado Cash →
  `mixer`, exchange, DEX, bridge); service names stay `unknown` with their
  name, and OFAC tags never make an address `sanctioned`. Downloaded,
  never shipped (~12 MB).
- **wallet-attribution** (github.com/prettydeath/wallet-attribution; code MIT,
  each row keeps its upstream's licence) — an aggregator. Only its rows from
  upstreams ChainRecon does not import itself are kept (about 11,000: DefiLlama
  exchange proof-of-reserves wallets, Forta, older Etherscan
  dumps, cex-list); a row citing GraphSense, eth-labels, OFAC or Ransomwhere, even merged
  with another source, is skipped, so the same evidence is never counted
  twice. Each label names its upstream; `high` rows are strength 2, `medium`
  strength 1. Stablecoin freezes are skipped (a freeze is not a label), and a
  `sanctioned` category never makes an address `sanctioned`. ~17 MB download.
- **Ransomwhere** (CC BY 4.0; Zenodo record 13999026, ransomwhe.re) — about
  11,000 Bitcoin addresses that received ransomware payments, reported by
  victims and researchers, each with its ransomware family (`Ransomware:
  Locky`; `Unlabeled` when nobody named it). Crowdsourced, so **weak**
  (strength 1), type `scam` for now. The dataset has not changed since
  October 2024. ~6 MB download from zenodo.org.
- **mempool mining pools** (MIT; github.com/mempool/mining-pools) — the list
  mempool.space names block miners by: 173 pools, about 220 payout addresses
  labelled `<Pool> mining pool` (type `service`, category `miner`, **weak**:
  community-maintained), and the pools' coinbase tags, which name the miner of a
  block reward (see below). An address listed under two pools gets no label.
  36 KB from raw.githubusercontent.com.
- **BitcoinHeist** (`--bitcoinheist`, off by default; CC BY 4.0) — 20,849 Bitcoin
  addresses of ransomware families (CryptoWall, CryptoLocker, Cerber, Locky, …)
  seen 2009–2018, collected from the Montreal, Princeton and Padua studies in
  Akcora et al., "BitcoinHeist: Topological Data Analysis for Ransomware Detection
  on the Bitcoin Blockchain" (UCI Machine Learning Repository, dataset 526, DOI
  10.24432/C5BG8V). About 6,600 of them are also in Ransomwhere and GraphSense.
  The studies grew their lists by clustering, so the labels are **weak**
  (strength 1), `Ransomware: <Family>` with the study as upstream; they give the
  `ransomware` risk category. The dataset is frozen, so it is downloaded only when
  you ask (116 MB from archive.ics.uci.edu; the zip is not kept); a plain
  `update-labels` keeps it, `update-labels --bitcoinheist --drop` removes it. Cite
  the paper and UCI if you publish these labels.

**Block rewards.** A coinbase transaction — newly mined coins — has no sender.
On Bitcoin, Litecoin, Dogecoin and Bitcoin Cash ChainRecon shows one that pays
the address as "Block reward (<pool>)", naming the pool by the tag in the
coinbase script or, on Bitcoin only, by its payout address ("unknown miner"
otherwise). The pool list is Bitcoin's; pools that mine other chains too
(F2Pool, ViaBTC, AntPool, …) write the same tag there, other pools are "unknown
miner". Block rewards count as received in `verify` and in
balances but are never a counterparty, a graph node or a funder: `profile` lists
them per pool, `funder` says "newly mined coins (block reward, <pool>)" and the
trail starts there.

**Inputs and outputs without an address.** Some scripts have no address: an old
pay-to-pubkey (P2PK) output, a bare multisig, a nonstandard script, or an
OP_RETURN that carries value. On Bitcoin, Litecoin and Bitcoin Cash ChainRecon
keeps them as rows to or from `script:p2pk`, `script:multisig`,
`script:op_return` or `script:nonstandard`. These rows count in balances and
`verify`, and a transaction's shares and fee are worked out over all its inputs
and outputs. They are never a counterparty, a graph node, a cluster member or a
funder. `profile` lists them under "Without an address" (for example "From P2PK
outputs"), the web side panel names them the same way, and when an address's
first coins came from such an output, `funder` says so and stops there.

Each download replaces that list's previous copy, so an address taken off a
list loses its label too. A download that fails, comes back empty or cannot
be read stores nothing: the previous copy stays, and `update-labels` says how
many addresses it holds and when it was imported. For every list it prints the
count, the licence and how many entries were skipped and why, or the error. The
lists are fetched on your machine rather than shipped with ChainRecon
(ScamSniffer's is GPL-licensed, and OFAC's changes often); run `update-labels`
now and then. The curated seed wins on conflicts, so richer names survive. Add
sources in `labels/labels.py` → `SOURCES`.

### Phishing domains (websites, not addresses)

Victims usually name a website, not an address: "I connected my wallet on
claim-x.app". `update-labels` also downloads two lists of phishing websites:

- **MetaMask's eth-phishing-detect list** (github.com/MetaMask/eth-phishing-detect,
  `src/config.json`; about 121,000 blocked domains and pages, 59 allowed sites,
  8 well-known sites watched for look-alikes; updated several times a day;
  licence DBAD 1.2 — thanks to MetaMask and its contributors). About 3.6 MB.
- **ScamSniffer's domain blocklist** (github.com/scamsniffer/scam-database,
  `blacklist/domains.json`; about 363,000 crypto-phishing hosts, many of them
  drainer pages on free hosting such as `*.pages.dev` and `*.vercel.app`; updated
  daily and **published with a 7-day delay**; licence GPL-3.0 — thanks to
  ScamSniffer). About 9 MB. Only about 10,000 hosts are on both lists.

Both are downloaded on your machine (about 23 MB in the local database together),
never shipped. Each is checked and replaced on its own: a failed or truncated
download keeps that list's previous copy and does not touch the other.

```bash
chainrecon domain check https://login.claim-x.app/airdrop opensea.xyz
chainrecon domain check claim-x.app --json     # both lists, and per answer which matched, when, which entry
```

Answers come from your local copies, by MetaMask's own rules, and no domain is
sent anywhere. Every answer names the list(s) behind it and their download date:

- **known phishing domain** — the site or a parent domain is on a blocklist
  (`login.claim-x.app` matches `claim-x.app`), naming each list that has it;
  **known phishing page** — a listed page such as `sites.google.com/view/…`;
- **looks like opensea.io** — the name without its ending is one letter away from
  a site MetaMask watches (`opensea.xyz`, `opensee.io`), or is that site spelt with
  Cyrillic look-alike letters. A possible impersonation, not a listing;
- **allowlisted** — MetaMask allows it (this wins over a blocked parent on
  MetaMask's own list);
- **disputed** — MetaMask allows it but ScamSniffer lists it (on 27 November 2026:
  `metamask.com`, `opensea.app`, `imtoken.metamask.tools`). Both are shown; check the
  site yourself. A disputed domain never hides a token;
- **not on the lists** — which proves nothing: new phishing sites appear every
  day, and ScamSniffer's public list is a week behind.

The same check runs where ChainRecon meets a website: a token whose name is a link
(`tokens --all`: "link in its name (usdtunlock.com) — known phishing domain")
— a blocked site in a token name hides the token as junk even when its ending is
one the link rule does not know — and the notes of a case (`case show` and
`case export` list "Domains in notes" with their verdicts, as text, never as links).

A listed domain is a fact about a website, with its source and date. It never
labels an address and never changes a risk score: the wallet that received a
link-bait token is usually the target, not the sender. If a domain is listed
wrongly, report it to the list that has it: MetaMask/eth-phishing-detect (its
history shows why an entry was added: `git log -S example.com -- src/config.json`),
or ScamSniffer with an issue titled `[Legitimate Site Blocked] <domain>` at
github.com/scamsniffer/scam-database (its JSON is generated, so pull requests are
overwritten). The fix arrives with the next `update-labels`.

**Sanctions are current, not historical.** Only the latest OFAC download makes an
address `sanctioned`. GraphSense, eth-labels and wallet-attribution keep old
copies of sanctions tags (Tornado Cash left the SDN list on 21 March 2025);
such a tag never sets the type or the risk, and `labels why` shows it as a
note: "listed by OFAC per graphsense-tagpacks, 2022-08-08; not on the current
list". A Tornado Cash pool stays a mixer.

**Labels copied from Etherscan are opt-in.** Etherscan's terms (etherscan.io/terms,
last updated 13 August 2026) forbid reproducing its public labels and name tags
without its consent and scraping its pages, and eth-labels, GraphSense's
`etherscan-*` packs and wallet-attribution's `etherscan-labels` rows are copies
of exactly that. By default `update-labels` leaves them out: eth-labels is not
downloaded (a copy stored earlier is removed), and GraphSense and
wallet-attribution skip those tags and rows and say how many (about 9,400 and
7,000 in November 2026). `chainrecon update-labels --etherscan-derived` imports
them, after quoting the terms; they stay on your machine — do not
redistribute them. Forta rows inside wallet-attribution are partly
Etherscan-derived too, but the aggregator does not say which, so they are kept.

**Provenance.** One address can be known to several lists. The label shown comes
from the strongest source (curated seed, then the official list, then
self-published sets, then the rest by strength); `chainrecon labels why ADDRESS`
lists every source that knows it, the shown one first, each with its dataset,
the upstream it cites (or "no upstream source cited"), licence, import and
upstream dates, confidence, strength and kind. Weak (strength 1) sources are
marked, and heuristic rows are listed as "heuristic — not a label".

### Hack incidents (a curated catalogue)

ChainRecon ships its own short catalogue of hacks, `labels/hacks.json`: 13
incidents as of 27 November 2026 (Binance 2026, Coldcard 2026, Bybit 2025,
WazirX 2024, DMM Bitcoin 2024, Stake.com, Alphapo, CoinsPaid and Atomic Wallet
2023, Harmony and Ronin 2022, Bitfinex 2016, Mt. Gox 2011). Each record was
written for ChainRecon from law-enforcement notices (FBI, IC3, DOJ, Japan's NPA),
court documents and the victim's or vendor's own statement, and lists them. No
third-party hacks list is downloaded or copied: the ones checked either forbid
reuse (DefiLlama's terms) or state no terms and cite no sources.

```bash
chainrecon hacks list                       # newest first: date, victim, chains, loss as stated, address counts
chainrecon hacks list --chain btc --since 2023
chainrecon hacks show ronin-2022            # sources, attribution, addresses by chain (at most 1,000 rows)
chainrecon hacks show "mt gox" --json
```

**What a record claims.** The date, the victim, the loss as a named source states
it ("401,347 ETH … ($1.46 billion), per Bybit"), how it happened in a sentence,
and who attributes it to whom ("attributed to DPRK (TraderTraitor) by FBI PSA
I-022625-PSA"). Charges are written as allegations. Nothing says an address "is
the hacker".

**Addresses come two ways:**

- **cited** — the address is listed in a primary document the record names: 967
  addresses from four FBI notices (Binance 2026, Harmony, Bybit, Stake), all
  checksum-checked, plus `known.json` entries marked with the incident (the
  OFAC-listed Ronin exploiter, the Coldcard sweep addresses);
- **linked by name** — an imported hack label (GraphSense, wallet-attribution)
  whose name matches the incident, such as GraphSense "Ronin bridge exploiter 4"
  or "Bitfinex hack". Worked out on your machine each time, never stored, and
  marked "not checked against a post-mortem". A name that fits two incidents is
  linked to neither and counted as ambiguous. The FBI's Lazarus list is never
  linked by name, since it names one actor behind many incidents.

Incidents appear in `labels why ADDRESS` (an `incident` line with the incident,
its date and how the address is tied to it), in `case show` and `case export`
("Incidents touched": each incident the case's addresses or step-graph addresses
belong to, with the addresses that tie it, at most 50), and in the reference
cases.

**What labels an address and what stays context.** An address that a
law-enforcement or court document lists for an incident (today the FBI notices
for Binance 2026, Bybit 2025, Harmony 2022 and Stake.com 2023: 967 addresses) gets
a label from the built-in dataset `hacks-le`, for example "Bybit hack (2025-02-21)
— operated by or closely connected to TraderTraitor (FBI)", type `scam`, with the
notice's page as its source. It ranks with the official lists, after the FBI's
Lazarus list: a sanctions row or a `known.json` entry of the same address is still
the label shown. Whatever label is shown, such an address has the risk categories
`hack` and, when the notice attributes the theft to North Korea, `dprk` (risk
100), so `profile`, `investigate` and `report` flag every payment to or from it,
however small. `labels why` marks the incident line "labelled (law-enforcement
source)" and `hacks show` marks those rows "cited · labels".

Everything else about an incident is context and never labels an address or
changes a risk score: name links, `known.json` entries that name an incident, and
addresses listed by a victim or vendor (or in a block marked `"labels": false`).
Nothing is downloaded for these labels: they come from the shipped `hacks.json`.
To drop one on your machine, run `chainrecon labels hide ADDRESS --dataset
hacks-le`. Coverage is small: an address with no incident may still come from a
hack.

**To add or correct an incident**, open an issue with the primary sources: a
law-enforcement or court document, or the victim's or vendor's own statement.
Research blogs can support a record but cannot be its only source. Every fact in
a record carries its URL, and every cited address must appear in the document
named for its block.

### Entities

A label says *what* an address is; its entity says *who* runs it.
`update-labels` stores GraphSense's actors (from the ActorPack in the TagPacks
archive it already downloads) and ChainRecon ships a few curated records under
current names (HTX for GraphSense's `huobi`, MEXC for `mxc`). An address's entity
comes only from the source of the label shown — a curated entry, an exchange's own
list, a GraphSense tag's actor, or a wallet-attribution name that matches exactly
one entity — and `labels why` says which, lists the entity every other source
names, and warns when they disagree. Knowing the entity never labels an address
or adds risk. Contact lines ("…which holds its KYC", evidence packs, case files)
use the entity's name. `chainrecon labels entity QUERY [--chain C] [--limit 50]
[--json]` finds an entity by id, name or website and counts the addresses known
for it on this machine per chain and source (at most 1000 listed); the web UI's
side panel shows the entity under the label, and `GET /api/entity` returns the
same JSON (FollowTheMoney property names: `name`, `alias`, `jurisdiction`,
`website`).

### Sanctions lists from OpenSanctions (`--opensanctions`, off by default)

The default OFAC list (0xB10C's extract) names no one and covers only the US.
With `chainrecon update-labels --opensanctions` ChainRecon also downloads, from
data.opensanctions.org, the crypto wallets of the US OFAC SDN list, the UK FCDO
list, the French asset-freeze list, the Japanese MoF list, Israel's NBCTF seizure
and forfeiture orders and the FBI's Lazarus Group wallets (about 1,750 addresses on
traced chains in November 2026), each with the person or organisation listed.
A sanctioned address then shows every list that has it and who was listed
("Sanctioned: OFAC SDN, UK FCDO — Garantex"), `labels why` shows each list's
programme, order number and entry, and `labels entity garantex` lists the holder's
sanctions and addresses. The FBI list is an attribution of a theft, not a sanction:
those wallets are typed scam/hack. Wallets with only an exchange account id, on
chains ChainRecon does not trace, or whose orders have ended are skipped and
counted. A source is downloaded again only when OpenSanctions publishes a new
version. Of each listed person only the name, aliases, countries and sanctions are
kept — no birth dates, identity numbers or addresses. **Licence:** OpenSanctions
data is CC BY-NC 4.0 — free for non-commercial use; commercial use needs a licence
from OpenSanctions. Every label from it cites "OpenSanctions (CC BY-NC 4.0)" and the
list's publisher. No address you investigate is sent to OpenSanctions; lookups stay
local.

### Offshore Leaks names from ICIJ (`--icij`, off by default)

With `chainrecon update-labels --icij` ChainRecon downloads ICIJ's Offshore Leaks
Database (Panama, Paradise and Pandora Papers, Bahamas Leaks, Offshore Leaks; one
~73 MB archive from offshoreleaks-data.icij.org, downloaded again only when ICIJ
publishes a new one) and compares the names of the offshore companies, officers and
intermediaries in it with the names of the entities ChainRecon knows (GraphSense
actors, its own records, OpenSanctions holders). The data holds no crypto
addresses. A match means **the same name only**: "GEMINI LIMITED, Barbados" in the
Paradise Papers is very likely not the Gemini exchange, and a sanctioned person's
name on an officer record may be a namesake. Matches are leads to check on the ICIJ
page, never a label, a type or a risk, and they do not appear in traces, reports or
evidence packs.

- `chainrecon labels entity gemini` lists up to 20 matches under "Offshore Leaks
  (ICIJ) — same name only, not a finding", each with its leak, how current the leak
  is, and its `offshoreleaks.icij.org/nodes/…` page as text; `--json` and
  `GET /api/entity` carry them as `offshoreLeaks`.
- `chainrecon labels why ADDRESS` adds one line with the number of matches of the
  address's entity.
- Matching is exact after normalising case, accents, punctuation and a trailing
  legal form (LTD, LIMITED, INC, OÜ, S.A., …). Generic names ("Exchange", "Bank") and
  names under four letters never match; a person's name needs two words.
- The archive stays in `~/.chainrecon/icij/` so matches are redone without the
  network whenever `update-labels` refreshes the entities. `chainrecon update-labels
  --icij --drop` deletes it and the matches.

**Licence:** the ICIJ Offshore Leaks Database is licensed under the Open Database
License (ODbL 1.0) and its contents under Creative Commons Attribution-ShareAlike.
Always cite the International Consortium of Investigative Journalists. If you
publish matches, cite ICIJ and share them under the same licence.

### Risk categories

The label's type says what an address is in a trace (an exchange the trail stops
at, a mixer, a bridge); beside it, `label`, `profile`, case files, evidence packs
and the web UI list *why* a source calls it risky, from a fixed set: `sanctions`,
`dprk`, `terrorism` (100), `mixer` (90), `ransomware`, `hack`, `darknet`, `scam`
(85) and `high-risk-exchange` (70). Each names its basis — the list and programme
("OFAC SDN · DPRK3", "Israel NBCTF · FO 43/25"), the source's own category
("ransomware: Locky") or a curated record with its official source (Garantex,
Grinex, SUEX, Chatex, Cryptex, Bitzlato, Huione, MEXC after FinCEN's November 2026
order). The score is the highest of the type's weight and the categories' weights,
never a sum:

```
$ chainrecon label 0x0872…7243
🔴 OFAC SDN (sanctioned): Bluenoroff — type: sanctioned, risk 100/100 — sanctions (OFAC SDN · DPRK3), dprk
  sanctions lists from 2026-11-20
  Sanctioned: OFAC SDN, Japan MoF — Bluenoroff
```

Categories come only from official lists, the FBI's Lazarus list, the label shown
and its curated entity; another dataset's tag on an exchange wallet does not turn
it red (`labels why` says which row gives which category). Sanctions fail closed:
a current official listing counts even under a curated label of another type,
a disputed label, or a row you hid on this machine (marked "hidden on this
machine"). Every answer says whether sanctions lists are loaded and how old they
are — "sanctions lists not loaded — not screened" means risk 0 says nothing.
The assessment (`investigate`, `report`, the web UI) checks every counterparty in
the history it read, in both directions and at any amount, for sanctioned, DPRK and
terrorism-listed wallets. A category names what a source says; it is not proof of
wrongdoing.

### Exchange coverage and explorer tags

On Bitcoin, Tron and Solana the labels cover the reserve wallets of Binance,
OKX and HTX — each taken from the address list the exchange publishes itself
for proof-of-reserves; on TON and the EVM chains (Ethereum, BNB Chain,
Arbitrum, Polygon, Base, Optimism), Binance's reserve wallets. Bybit's (274)
and MEXC's reserve wallets are covered on every one of these chains, from the
"verified wallets" table of their monthly Hacken proof-of-reserves audits.
That is what lets `offramp` flag deposit addresses on those chains. Funds sent
to an exchange not on that list still show as `unknown`. Every label records
where it came from — see `chainrecon labels audit`.

**TON: names from tonapi.** On TON, addresses the curated set does not know are
looked up on tonapi, which names exchange hot wallets ("Bybit 7", "Kucoin 1"),
DEX contracts (STON.fi, DeDust) and services (Fragment), and flags scam
accounts. These become labels of kind `explorer-tag`, cached for a week. A
`.ton` name an owner chose for himself — "crypto-exch-io.ton", or an impostor's
"kucoin-1.ton" — is not taken as a label. A trace stops at a DEX: the funds
come back to the sender in another token.

**Tron: tags from Tronscan.** With a free Tronscan API key (`TRONSCAN_API_KEY`,
created in a Tronscan account), Tron addresses the curated set does not know
get Tronscan's tags: exchange wallets ("Binance-Cold 1", "Okex 1") become
exchange labels and a red tag (scam, phishing) makes the address a scam — both
as `explorer-tag` labels naming Tronscan as the source, cached for a week.
Without a key nothing is fetched.

### Victim reports from Chainabuse (`CHAINABUSE_KEY`, on request)

[Chainabuse](https://www.chainabuse.com) (TRM Labs) collects reports from people
who say an address or a website scammed them: the category (phishing, rug pull,
hack…), the date, sometimes the amount lost, and whether the reporter is a
contributor Chainabuse registered as **trusted**. For a fresh scam address no
list knows yet, such a report is often the only public trace.

```bash
chainrecon chainabuse 0x47666fab8bd0ac7003bce3f5c3585383f09486e2
chainrecon chainabuse --domain claim-airdrop.example
chainrecon chainabuse ADDRESS --refresh   # ask again (one call)
chainrecon chainabuse ADDRESS --all       # read past the first 50 reports (one call per 50)
chainrecon chainabuse ADDRESS --forget    # delete the stored answer
```

It needs your own key (free, from your Chainabuse account → API), and a free key
allows **10 calls a month**. So:

- Chainabuse is asked **only** by this command and by the *Check Chainabuse*
  button in the web UI's Overview, never during `trace`, `profile`, `report` or
  anything else. One call asks by address only, without a chain: an EVM
  address is the same on every chain, and each report names its own.
- Each answer is kept in `~/.chainrecon/chainabuse.sqlite`, and a later check of
  the same address reads it without a call. `trace`, `profile`, `label`, the
  web UI and case files show the stored answer.
- Calls are counted per UTC calendar month. At the limit the command stops
  before sending anything and says when the month resets; every answer says
  how many calls are left. `CHAINRECON_CHAINABUSE_MONTHLY` sets another limit
  (a partner key). A refused call (403) still counts; a quota answer from
  Chainabuse marks the month as used. A failed call is never retried.
- A report is the reporter's claim. Reports are shown as a fact ("Reported to
  Chainabuse: 3 reports — phishing ×2, rug pull; 1 by a trusted contributor").
  Only a report from a trusted contributor turns an address that **no other
  source labels** into a `community` scam label; a stronger label is never
  replaced. `chainrecon labels hide ADDRESS --dataset chainabuse` hides it.

**Terms.** Chainabuse's Terms of Use allow its content for your **personal,
non-commercial use** only, without the right to pass it on. The reports
therefore stay on your machine: nothing goes into `labels/known.json`, label
updates or graph exports. A case file lists the count, categories, dates,
reported losses and links to each report on chainabuse.com, not the report
texts.

---

## Reports and verification

### Case files

`report` runs the full analysis and writes a **case file** to
`~/chainrecon-reports/` (override with `--out`); `investigate` saves the same
file with the victim's next steps in it. The case file is one HTML page, made
for whoever receives it — an exchange's compliance team, the police, a lawyer:

- the conclusion in plain words, and what to do now: stablecoins still at the
  address and who can freeze them, the exchanges the money reached, address
  poisoning;
- the fund-flow graph, each address linking to a block explorer;
- every transfer along the trace with its transaction hashes — the first thing
  an exchange asks for;
- where each label comes from, how the tool checked its own arithmetic, and
  what the method cannot tell you.

It has no scripts and loads nothing from the internet, so it opens in any
browser or mail client, prints (or saves as PDF) cleanly, and opening it tells
no one. The raw data is embedded for analysts and written next to it as JSON,
with its SHA-256 printed on the page; a Markdown version is written too.

### Self-verification

A forensics tool that quietly miscounts is worse than no tool: the output looks
authoritative and ends up in reports. `verify` re-derives the totals from what
the tool parsed and compares them against the figures the chain index reports
independently — so a bug such as crediting a whole multi-input Bitcoin
transaction to its first input address is caught automatically.

```bash
chainrecon verify bc1qADDRESS --chain btc
```

It reports one of:

| Status | Meaning |
|---|---|
| **verified** | Gross totals match the chain independently. |
| **consistent** | Balance reconciles, but this chain publishes no independent gross totals, so attribution is only partly checked. |
| **partial** | Only part of the address's history was read — totals are a floor, not the whole picture. |
| **mismatch** | Computed totals disagree with the chain. Don't rely on the output until it's explained. |

`victims` runs this automatically, because that list is the output most likely
to be quoted as evidence; the web UI shows the same status as a badge.

---

## Honest limitations

Read this before relying on the tool — and before promising anything to a
victim.

- **Pseudonymity.** You see that funds landed on `0xABC`, not who owns it. The
  tool brings a trail to a *point of identification* (usually an exchange with
  KYC). The name comes from a legal request to that exchange, not from the chain.
- **Mixers break the trail.** Tornado Cash and privacy pools sever the on-chain
  link. Anything past them is heuristic and not guaranteed.
- **Heuristics are leads, not proof.** Off-ramp detection, cross-chain matching,
  first-funder chains and Bitcoin/EVM clustering are strong signals that can
  coincide by chance. Verify before acting on them. They never become labels:
  an address found this way stays unlabelled, and every such result is marked
  `heuristic` with its method (`offramp-forwarding`, `bridge-timing`,
  `first-funder`, `gas-funding`, `common-input`) in the terminal, the `/api/*`
  JSON and the case files.
- **Cross-chain swaps are covered for THORChain, MAYAChain and Chainflip.**
  Other swap services (instant exchangers) end the trail at their deposit
  address; a Tron USDT payout from a THORChain vault missing from the shipped
  list is not recognised; a
  Chainflip payout cannot be traced back to its swap, and Bitcoin vaults older
  than the shipped list are not recognised.
- **Labels are only as good as the database.** Unlabelled ≠ innocent.
- **Avalanche has a daily allowance.** Routescan serves 10,000 keyless requests a
  day per IP; a deep trace or a wide `crosschain` search can spend it, and
  Avalanche cannot be read again until it refills. Gnosis needs
  `BLOCKSCOUT_API_KEY` (free) or a paid Etherscan plan: it has no keyless history API.
- **XRPL EVM's Cosmos side is read, other Cosmos chains are not.** IBC transfers
  to Osmosis, the Cosmos Hub or Injective are shown with the receiver there, but
  the trail is not followed on that chain. Staking rewards and payouts without a
  transaction (deposit refunds, matured undelegations) are read. If every answer
  comes from the chain's shorter node (about 1 search in 16), older moves are
  missed until the next read after 24 hours or `--fresh`; a burned deposit leaves
  no trace to read.
- **Bitcoin Cash depends on one public server.** Haskoin's api.haskoin.com is
  also its developers' test bench: when it is down ChainRecon says so (the
  address is not shown as empty); `CHAINRECON_HASKOIN_URL` points at your own.
- **A P2PK key is not an address.** Coins paid to a public key without an address
  show as `script:p2pk` and are not followed to where they were spent. The P2PKH
  address of the same key is not worked out. On Dogecoin, BlockCypher itself
  shows such a key as that derived address, so it appears as an ordinary
  counterparty there.
- **Pools are named from Bitcoin's list.** On Litecoin, Dogecoin and Bitcoin
  Cash a block reward is named by its coinbase tag only, and a pool missing from
  mempool's list is an "unknown miner". Dogecoin is merge-mined with Litecoin:
  the pool's tag sits in the Litecoin block, so most Dogecoin block rewards are
  "unknown miner".
- **Recovery depends on others.** ChainRecon can tell you *when* and *where* to
  act; freezing funds depends on exchanges and law enforcement responding.

## Project layout

```
src/chainrecon/
  cli.py           # Typer CLI — every command
  chains.py        # unified multi-chain adapter (one transfer shape for all)
  config.py        # chains, keys, paths
  fetchers/
    etherscan.py   # EVM (Etherscan v2; keyless Routescan and Blockscout hosts) + SQLite cache
    bitcoin.py     # Bitcoin-family UTXO (mempool.space, litecoinspace, BlockCypher, Haskoin)
    tron.py        # Tron / TRC20 (TronGrid) + base58 conversion
    solana.py      # Solana JSON-RPC
    ton.py         # TON + jettons (toncenter v3)
    xrpl.py        # XRP Ledger JSON-RPC
    cosmos.py      # XRPL EVM Cosmos REST (tx search, IBC channels, denoms)
    http.py        # shared cache, throttling, 429 backoff
  labels/
    known.json     # curated label DB, one source per claim
    axelar.json    # Axelar's addresses per chain, from its own deployment list
    hacks.json     # curated hack incidents with their primary sources and cited addresses
    entities.json  # curated entity records
    labels.py      # lookup, source imports, provenance
    opensanctions.py, tonapi.py, tronscan.py   # optional label sources
    audit.py       # checksum + provenance audit of the label DB
  addresses.py     # per-chain address validation (checksums)
  store.py         # local SQLite store of every transfer read
  trace.py         # fund-flow tree + graph builder
  steptrace.py     # transfer listing for step-by-step tracing (keys, groups, noise)
  investigate.py   # one-command victim workflow
  drain.py         # "was I drained?" check
  evidence.py      # evidence packs for exchanges and police
  analysis.py      # victim lists, timeline, burst detection
  assess.py        # reasoned assessment with evidence and confidence
  risk.py          # risk categories and scores
  verify.py        # reconcile computed totals against the chain
  funder.py        # first-funder heuristic
  offramp.py       # exchange-deposit detection
  cluster.py       # common-input clustering (UTXO chains)
  gascluster.py    # gas-funding clustering (EVM)
  coinjoin.py      # CoinJoin detection
  poisoning.py     # address poisoning
  freeze.py        # USDT/USDC freeze status
  bridges.py       # cross-chain matching
  axelar.py        # Axelar transfers: receivers named by memos, calldata and messages
  ibc.py           # XRPL EVM's Cosmos side: bank sends, IBC transfers, fees, staking rewards as history rows
  watch.py         # watchlist + alerts
  case.py          # investigations as files: addresses, roles, notes, snapshots
  report.py        # HTML, Markdown + JSON reports
  pdf.py           # PDF page setup and font discovery (evidence packs)
  export.py        # traced or step graph as GEXF (Gephi), GraphML (yEd) and edge-list CSV (Maltego)
  graphfacts.py    # label, entity, risk and stored cluster of graph addresses (local only)
  casefile.py      # `case export`: a case and its step graphs as HTML, JSON and PDF
  hacks.py         # hack incident catalogue: load, cited and name-linked addresses
  prices.py        # USD valuation
  render.py        # rich terminal rendering
  webapp.py        # Flask backend for the web UI
  web/index.html   # single-page frontend (interactive graph)
selftest.py        # offline end-to-end checks, run by CI
tools/             # maintainer scripts (exchange reserve lists, reference cases, fixtures)
cases/             # worked investigations with their data
openspec/          # specs and change history
```

## Roadmap

- More exchanges on Bitcoin, Tron, Solana (now: Binance, OKX, HTX, Bybit, MEXC),
  TON and the EVM chains (now: Binance, HTX, Bybit, MEXC)
- Off-chain pivots: OCCRP Aleph (needs an account and API key; terms first)
- More label sources: more exchange deposit-address sets (OKX's is in), XBlock (terms not readable yet).
  RolodETH is not imported: it stopped in 2023 and its sources are Etherscan
  labels, lists already imported, and NFT minters and DAO voters (not who controls
  an address).
- IBM AML-Data (synthetic laundering patterns, CDLA-Sharing) as a benchmark for
  the flow-pattern detector; the files are on Kaggle behind a login and are
  downloaded by hand. IBM's `random` shape (a chain of fresh wallets) is not
  named: every trace path already shows it.
- CashShuffle rounds on Bitcoin Cash where each player spends one coin (the
  generic equal-output rule leaves them out); needs a live round to check against.
- An optional Routescan key for Avalanche, if Routescan starts enforcing its
  keyless limit (in December 2026 keyless calls got the same 100,000 a day).

## Usage policy and wrong labels

A label says what a named source claims about an address: "on the OFAC SDN
list", "reported as phishing by ScamSniffer", "published by Binance as its
hot wallet". It is not a finding that the owner did anything wrong, and
ChainRecon never calls an address "criminal". Labels come with their source,
licence, dates and strength (`chainrecon labels why ADDRESS`); weak ones are
marked. Check the source before you act on a label — a wrong label can get
someone's withdrawal frozen. Heuristic leads — clusters, off-ramps, Tornado Cash
pairings — are not labels at all: each names its method and confidence, and none
is evidence on its own. A domain on MetaMask's or ScamSniffer's phishing list is about a website,
not about any wallet. A hack incident is context too, except that an address a
law-enforcement or court document lists for it is labelled from that document
(dataset `hacks-le`).

**If a label is wrong**, open a
[Wrong label issue](https://github.com/OpSecSpider/ChainRecon/issues/new?template=wrong-label.yml) with the address,
the output of `chainrecon labels why ADDRESS` and public counter-evidence (no
private data). Then:

- **A curated label (dataset `known.json`)** is marked disputed in
  `known.json` while it is reviewed:
  `"disputed": {"reason": "…", "issue": "#12", "since": "2026-11-19"}`
  (`"disputed": true` or a reason string also work). A disputed label is still
  shown, as "Name (disputed)" with the dispute, but its type counts as
  `unknown`: it sets no risk score and no trace decision. `labels audit` lists
  disputed labels. After review it is corrected, removed, or the mark is
  dropped.
- **An imported label** (any other dataset) is fixed where it was published —
  the dataset's maintainers; `labels why` names the dataset and its upstream.
  ChainRecon re-imports what they publish. Until then you can hide it on your
  machine:

  ```bash
  chainrecon labels hide ADDRESS --dataset graphsense-tagpacks --reason "…"
  chainrecon labels hide ADDRESS --reason "…"      # every imported label
  chainrecon labels hidden
  chainrecon labels unhide ADDRESS
  ```

  The hide list is `~/.chainrecon/hidden_labels.json`. A hidden label is never
  shown, never sets risk and gives no sanctions note; it survives
  `update-labels` and still appears in `labels why` and case files, marked
  "hidden on this machine".

## Contributing

Label data is the highest-leverage contribution: exchange wallets, known scam
and drainer addresses, bridges. Add them to `labels/known.json` with a `chain`,
a `source` a reader can check and a `source_kind` (`self-published`,
`official-list`, `explorer-tag`, `research`, `community`), then run
`chainrecon labels audit` and `python selftest.py` before opening a PR.
Accuracy matters more than volume — a wrong label is worse than no label.

Exchanges republish their reserve-wallet lists (Binance continuously, HTX and
MEXC monthly). `python tools/refresh_por.py binance htx` shows what changed
since the labels were taken; `--write` adds the newly listed wallets and marks
the ones no longer listed as possibly retired (their labels stay: old funds
still lead there). For MEXC, download the latest Hacken audit PDF from
mexc.com/proof-of-reserve/audit-report and pass it with `--mexc FILE`; for
Bybit, the one from bybit.com/en/app/user/audit-report with `--bybit FILE`.

## Licence

MIT — see [LICENSE](../LICENSE). Third-party licences are in
[`licenses-third-party/`](../licenses-third-party).

*Use responsibly. This is an investigative aid, not evidence of wrongdoing, and
not a substitute for law enforcement.*
