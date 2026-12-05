# Proposal

## Why

Phase-4 item 4.9, fifth change and the last chain named in the README roadmap that has a free source. Bitcoin Cash is still a common off-ramp and swap leg (THORChain pools BCH.BCH), and ChainRecon's own sources already carry BCH addresses it has to drop: the OFAC list of 0xB10C ships `sanctioned_addresses_BCH.txt` (7 addresses on 2026-12-01), which `OFAC_TICKERS` downloads only to count as skipped.

Checked live on 2026-12-01:

- **Haskoin** (api.haskoin.com/bch, open-source haskoin-store, MIT): its page says "Free — public service, no API key", answers are JSON, amounts in satoshis, lists newest first paged with `limit` and `offset`, and "a client that asks too fast gets 429". It also says the server is their test bench and may be restarted. 15 back-to-back calls answered 200 in 3.5 s.
  - `GET /address/{a}/balance` → `received`, `confirmed`, `unconfirmed`, `utxo`, `txs`.
  - `GET /address/{a}/transactions/full?limit=&offset=` → full transactions; every input carries its `address` and `value`, every output `address`, `value`, `spent`; block height and `time`. One call returned 1,000 transactions; `offset` above 50,000 is refused ("offset exceeded: 100000 > 50000").
  - Accepts CashAddr with or without the `bitcoincash:` prefix and legacy `1…`; always answers in CashAddr.
- **Blockchair** answers 430 ("IP temporarily blacklisted… apply for an API key") after very little use; not used. **BlockCypher** has no BCH. **rest.bch.actorforth.org** (Bitcoin Cash Node REST) works but is a single hobby node; not used.
- **Prices**: CoinGecko `bitcoin-cash` 213.68 USD.

## What Changes

- **New UTXO chain `bch`** (Bitcoin Cash, BCH, explorer blockchair.com/bitcoin-cash) in `fetchers/bitcoin.NETWORKS` with `api: "haskoin"`; every command with `--chain`, the web picker and `chainrecon chains` accept it.
- **Addresses in CashAddr.** `bitcoincash:q…`/`p…`, the same without the prefix, and legacy `1…`/`3…` with `--chain bch` are accepted; ChainRecon converts each to the prefixed CashAddr locally (checksum checked) and uses that form everywhere — cache keys, stored transfers, labels, output. A legacy `1…`/`3…` without `--chain` stays Bitcoin, as today.
- **Read through Haskoin, keyless.** A Haskoin transaction is turned into the Esplora shape (as BlockCypher's already is), so `transfers`, `change`, `co_inputs`, dead ends and the trace serve BCH with the same code. History paged with `limit`/`offset` up to Haskoin's 50,000 offset; a cut history is said. 429 retried; any other error raised, never an empty wallet, never cached.
- **Dust level** 0.01 BCH (about USD 2).
- **Clusters** on BCH: common-input, `medium` confidence because CashFusion (BCH's CoinJoin) is not detected; default 25 reads.
- **Labels.** OFAC BCH list mapped to `bch` (CashAddr and legacy rows); OKX, Binance PoR, OpenSanctions, TagPack and wallet-attribution BCH network names, each after checking its file in 2.1.
- **THORChain.** `BCH` added to the THORChain chain map and to the UTXO memo chains, so a BCH deposit with a THORChain memo is followed like a Litecoin one.

Not in scope: CashFusion detection (later change, if BCH cases need it), CashTokens (Haskoin reports a `token` field; the BCH value of such outputs is kept, the tokens are not read, and the output says so), mining-pool tags for BCH coinbases, BSV/eCash.

Affected: every command with `--chain` (new value), `chains`, `cluster`, web picker, `update-labels` summary, `crosschain` (BCH only when the address is CashAddr). No output format changes.

**New network host:** api.haskoin.com (analysis, BCH only; receives the address, no key).
**No new API key, no new dependency, no new files under `~/.chainrecon`.**
**Caps:** unchanged; per-address history up to Haskoin's offset limit.

## Capabilities

### New Capabilities
- `bch-history`: Bitcoin Cash read from Haskoin; address forms and CashAddr normalisation; paging and errors; CashTokens not read.

### Modified Capabilities
- `network-access`: api.haskoin.com as a known host for BCH.
- `address-clusters`: BCH clusters, confidence `medium` because CashFusion is not detected.

## Impact

`fetchers/bitcoin.py`, `addresses.py`, `chains.py`, `spam.py`, `prices.py`, `cluster.py`, `thorchain.py`, `labels/labels.py`, `labels/bulk.py`, `labels/opensanctions.py`, `tools/refresh_por.py`, `web/index.html`, `cli.py` (`chains` text), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
