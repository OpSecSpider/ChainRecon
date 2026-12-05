# Design

## Context

`fetchers/bitcoin.py` already serves three UTXO chains from one parser: Bitcoin and Litecoin through Esplora, Dogecoin through BlockCypher, whose transactions `_from_blockcypher` turns into the Esplora shape. Bitcoin Cash fits the same pattern with a third API. Survey of 2026-12-01 in proposal.md.

## Decisions

1. **Name `bch`.** Matches the ticker used by OFAC, OKX and Binance; `bitcoincash` stays the CashAddr prefix only.

2. **Haskoin as a third `api` kind.** `NETWORKS["bch"] = {"name": "Bitcoin Cash", "symbol": "BCH", "api": "haskoin", "base": "https://api.haskoin.com/bch", "host": "Haskoin (api.haskoin.com)"}`. `stats` reads `/address/{a}/balance` (sent = received − confirmed − unconfirmed); `raw_txs` reads `/address/{a}/transactions/full` with `limit=100` and growing `offset`, stopping at a short page, at `max_txs`, or at offset 50,000 (then the history is marked cut). `_from_haskoin` maps inputs (`address`, `value`, `coinbase`), outputs (`address`, `value`, null-data `pkscript` as `OP_RETURN` hex for THORChain memos) and `block.height`/`time` to Esplora fields. Unconfirmed transactions (no block) keep time 0 as for the other chains.

3. **CashAddr everywhere.** `addresses.py` gains a CashAddr codec (BCH polymod checksum, 5-bit groups, version byte for P2PKH `q` / P2SH `p`) and legacy base58check → CashAddr. Input is normalised to `bitcoincash:` + lowercase payload before any request or lookup, so one address has one key in the cache, `transfers.sqlite` and the label tables. Haskoin answers in CashAddr already; a counterparty it returns is stored as given. Detection: a `bitcoincash:`, `q…`/`p…` 42-character payload is BCH; a legacy `1…`/`3…` stays Bitcoin unless `--chain bch` is given, because the forms are identical.

4. **Pacing and errors.** Haskoin publishes no number: requests at least 0.25 s apart; 429 retried by `http.request_json` as for other hosts, then raised naming Haskoin. 400 "user-error" on an address is shown as a rejected address; other errors are raised, never an empty history, never cached. The page's warning that the server is a test bench goes into the README and the error text for 5xx ("Haskoin's public server may be restarting").

5. **Pre-fork history.** Bitcoin Cash shares Bitcoin's chain up to block 478,558 (1 August 2017). A legacy address can have the same pre-fork transactions on both chains; nothing special is done, but `profile` on BCH says when the first transaction is before the fork.

6. **Dust** 0.01 BCH (USD 2.1 at 213.68).

7. **Clusters.** `cluster.DEFAULT_MAX_READS["bch"] = 25`, `CHAIN_NAMES["bch"] = "Bitcoin Cash"`; confidence `medium` with the reason that CashFusion and other CoinJoins are not detected on Bitcoin Cash. CoinJoin rules (`coinjoin.py`) stay Bitcoin-only.

8. **Labels.** OFAC: `"BCH": ("bch",)`, each row normalised to CashAddr (the list mixes legacy and CashAddr). OKX, Binance PoR (`BCH`), OpenSanctions (`BCH`, `BITCOIN CASH`), TagPack (`BCH`) and wallet-attribution get the mapping only after 2.1 confirms their BCH network name and that the addresses validate. `bch` added to `OFAC_ANY_CHAIN` only for CashAddr-shaped rows, so a legacy BTC address on the wrong ticker still goes to Bitcoin.

9. **THORChain.** `"BCH": "bch"` in the THORChain chain map and `bch` in `UTXO_MEMO_CHAINS`; MAYAChain and Chainflip do not list BCH (checked in 2.2).

10. **CashTokens.** Haskoin outputs carry `token` (category, amount, NFT). The BCH value of such an output is counted as usual; `tokens --chain bch` says Bitcoin Cash tokens are not read, like Bitcoin's line.

## Risks

- Haskoin is a single public server run as a test bench; it may be down or restarted. The error says so; `CHAINRECON_HASKOIN_URL` (own haskoin-store) follows the "Own endpoints replace the defaults" rule if the owner wants it (task 1.2 decides; default: add it, it is one line).
- The 50,000 offset limit cuts very busy addresses (exchange hot wallets); the output says the history is cut, as for other chains.
- CashAddr conversion bugs would split one address into two keys; the selftest checks round trips against published test vectors (BCH spec cashaddr.md) and the OFAC list.
