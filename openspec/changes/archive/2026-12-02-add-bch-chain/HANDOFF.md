# Handoff — add-bch-chain

Branch `feat/bch-chain` off main 0ebc331. Phase-4 item 4.9, fifth change: Bitcoin Cash, read keyless from Haskoin.

State: approved 2026-12-01 ("Так, починай"). All tasks done: 1.1 648dec9, 1.2 8618b37, 1.3 c58adf8, 2.1 1020cd8, 2.2 5f34fd5, 3.1 9e0beca, 3.2 5c77e82, 3.3 the last commit. Nothing pushed.

Checks: selftest 2268/0 with no keys set (sections 266–271), `openspec validate add-bch-chain --strict`, specs 29/29, `labels audit` clean. Next: archive (new spec bch-history; network-access 'Known hosts only' gains api.haskoin.com; address-clusters adds Bitcoin Cash), merge into main and push on the owner's word.

## Live (2026-12-01, keyless)

- `verify bitcoincash:qzrv45gag6uqzx83mwqdjz0twnewmvhdkvv7zlj7pv`: VERIFIED — received 42.69057674 and sent 42.68706496 BCH match Haskoin exactly; 36 transfers, 36 transactions; 0.40928421 change.
- `profile` on it: 0.00351178 BCH ≈ $0.75, first seen 2026-07-15.
- `trace` on it (depth 3): a live THORChain swap found — 2.35752135 BCH → 0.26538758 ETH to 0x0425…8bb7 on eth (success, streaming), with the `--chain eth` command to continue; Midgard's unprefixed BCH address shown as CashAddr.
- `cluster 1BoatSLRHtKNngkdXEeobR76b53LETtpyT --chain bch --max-reads 3`: the legacy input became bitcoincash:qpmgpt0v…f9lr; 110 addresses after 3 reads, confidence medium (CashFusion not detected). Three post-fork addresses checked had no multi-address inputs (cluster of 1).
- `tokens --chain bch`: says CashTokens are not read, no request.
- `update-labels` (default sources): OFAC 1,039 addresses, BCH no longer among skipped tickers; imported rows on bch: ofac-0xb10c 7, graphsense-tagpacks 17. `profile 18M8bJWMzWHDBMxoLqjHHAffdRy4SrzkfB --chain bch` shows bitcoincash:qpgf0z…6wnay, OFAC SDN, risk 100/100, 43 transfers 2019-03…06.
- Web (offline server): picker, placeholder, `/api/profile` with a legacy address answers the CashAddr; graph nodes read `qzrv45gag6…zlj7pv` after the shortening fix below.
- Found and fixed in 3.1: shortened BCH addresses showed only the prefix (`bitcoincas…32p8ff`) in tables, graph nodes and the web; `render.shorten` (and the two web shorteners) drop `bitcoincash:`; poisoning compares the body after q/p (selftest section 271).

## Sources (2.1, checked 2026-12-01)

- Binance PoR feed: network `BCH`, 42 addresses (legacy 1…), all with Haskoin history → 42 added to known.json under CashAddr; Binance labels 603 → 645.
- OKX por_csv_2026110100: network `BCH`, 21 signed rows (legacy 3…), all valid.
- OFAC 0xB10C `sanctioned_addresses_BCH.txt`: 7 (mixed legacy and CashAddr).
- OpenSanctions: currency `BCH`, 7 wallets, all in us_ofac_sdn.
- GraphSense TagPacks: currency BCH in ofac.yaml, exchange-wallets-bitfinexcom/huobi, etherscamdb, satoshidice_bch, demo.
- wallet-attribution `bitcoin-cash`: 18 rows, all from graphsense or ofac-sdn+graphsense, so skipped as imported directly (mapped anyway).

## Seen, not fixed

- A wallet whose spends pay P2PK outputs (`21 <pubkey> ac`, no address) cannot reconcile in `verify`: 1Boat… spent 241 times to P2PK before the fork (blocks 426,074–477,411). Same on Bitcoin (Esplora gives no address for P2PK either); not BCH-specific.
- Web, first investigation after the server starts: `/api/graph-facts` once answered 500 with SQLite's "bad parameter or other API misuse" while other requests ran; the same request and a repeat investigation then answered 200. Looks like a shared SQLite connection used from two threads; not BCH-specific.

Live facts: Haskoin answers CashAddr, accepts legacy and bare; offset limit 50,000; no published rate limit, 429 when too fast; BCH 213.68 USD (dust 0.01 BCH).
