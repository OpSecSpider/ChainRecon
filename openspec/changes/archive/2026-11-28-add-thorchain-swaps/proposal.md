# Proposal

## Why

Phase-4 item 4.16 (archived change `2026-11-19-add-open-attribution-sources`): follow swaps across chains through THORChain, as explicit links.

Today a THORChain swap is where a trail stops. On an EVM chain the deposit goes to the THORChain router contract, which ChainRecon does not know (no curated or imported label names it); on Bitcoin, Litecoin and Dogecoin it goes to a vault address that changes at every churn. The trace shows an unlabelled counterparty, and `crosschain` only guesses by amount and time for labelled bridges (`bridge-timing` heuristic). Launderers use THORChain to move ETH to BTC (the reference cases' handoff names it as one of the steps beyond today's reach).

THORChain itself records each swap: the inbound transaction on the source chain, the outbound transaction on the destination chain, the destination address and the amounts. Its indexer Midgard serves these records over a keyless REST API. Checked live on 2026-11-28:

- `GET /v2/actions?txid=<hash>` finds a swap by its inbound **or** outbound transaction hash; `GET /v2/actions?address=<addr>` lists the swaps where an address sent or received (paged by `nextPageToken`, 50 per page). An ETH→BTC swap answered with `in[].address/txID/coins`, `out[].address/txID/coins/height`, `status` (`success`, `pending`), `type` (`swap`, `refund`) and the memo. Amounts are integers in 1e8 units for every asset. History goes back at least to 2024 (height 16,999,998).
- Hosts: `midgard.ninerealms.com` and `midgard.thorchain.network` no longer resolve (DNS, 2026-11-28; a third-party tool reported the same on 2026-10-01). `midgard.thorswap.net` answers with a Cloudflare challenge (not bypassed). `gateway.liquify.com/chain/thorchain_midgard` answers keyless; THORChain's developer docs list it and state a limit of 50,000 requests a day per IP. 15 requests in a row all answered 200.
- Current inbound addresses (THORNode via the same gateway): routers on ETH `0xD37B…7146`, BSC `0xb30e…f56b`, BASE and AVAX `0x00dc…f1d4`; vaults on BTC, LTC, DOGE, BCH, TRON, SOL, XRP, GAIA, ZEC. Chains ChainRecon also reads: eth, bsc, base, btc, ltc, doge, tron, sol.

## What Changes

- **Swap legs from THORChain's record.** When a traced transfer is a THORChain deposit or payout, ChainRecon asks Midgard for that one transaction and shows the other side: destination (or source) chain, address, amount, transaction hash, status. It is shown as a THORChain record with its source (`thorchain-midgard`), not as a heuristic and not as a label.
- **Recognising a THORChain transaction from chain data only** (so only THORChain transaction hashes go to Midgard, never every traced address):
  - EVM (eth, bsc, base): the transfer goes to or comes from a THORChain router. Routers are a curated list with their source (current and earlier routers, each confirmed from THORNode's `inbound_addresses` at a past height).
  - Bitcoin, Litecoin, Dogecoin: the transaction carries a THORChain memo in an OP_RETURN output (swap memos such as `=:`/`SWAP:`/`s:` on deposits, `OUT:`/`REFUND:` on payouts). The mark is stored with the transfer history so `--offline` finds it again.
  - Tron and Solana deposits carry their memo differently; they are listed as not covered in this change.
- **`trace`.** Under an edge into a THORChain deposit, a line per swap: "THORChain swap: 1.59 ETH → 0.438 BTC to bc1q… (tx D2CF…, success)" with the command to continue on that chain (`chainrecon trace bc1q… --chain btc`). The trace itself stays on its chain. With `--direction in`, a payout edge shows where the swap came from. Each swap is a finding of kind `link` in `report`, `investigate` and case files.
- **`crosschain`.** Lists THORChain swaps found in the address's own history first, then the existing bridge-timing guesses.
- **New command `chainrecon thorchain ADDRESS_OR_TXHASH`.** Asks Midgard directly: by a transaction hash, or by an address (which sends that address to Midgard — the help and the output say so). `--json`. Works for any chain THORChain knows, including ones ChainRecon cannot read; legs on those chains are shown with a note.
- **Statuses said.** `pending` (no payout yet), `refund` (the payout went back to the sender, with the reason), streaming swaps with several payouts, trade/secured assets that stay on THORChain (`thor1…` address). Midgard not reachable or not asked (cap, `--offline`) is said on the line, never shown as "no swap".

Not in scope: continuing the trace automatically on the destination chain (the line gives the command); Tron and Solana memo detection; MAYAChain and Chainflip; THORChain lending, savers and liquidity actions; the web UI's step trace (a later change can show the same legs in the side panel); running or requiring a THORNode.

## Affected

- CLI: `trace`, `crosschain`, `report`, `investigate` (findings), new `thorchain`; case JSON/HTML and evidence packs carry the findings. Web routes: none.
- Code: new `src/chainrecon/thorchain.py` (memo and router recognition, Midgard parsing, legs), new `src/chainrecon/fetchers/midgard.py` (through `fetchers/http.py`), `fetchers/bitcoin.py` (OP_RETURN mark), `store.py` (two tables), `trace.py`, `bridges.py`/`cli.py`, `render.py`, `heuristics.py` or `evidence.py` (link kind), new data file `src/chainrecon/labels/thorchain_routers.json`.
- **New network host:** `gateway.liquify.com` (path `/chain/thorchain_midgard/v2/…`), reason: the only keyless Midgard that answers without a browser challenge. `CHAINRECON_MIDGARD_URL` replaces it (own node or another public one); its path and query are treated as secrets in error text like the other endpoint variables. **No API key, no dependency.**
- **Files under ~/.chainrecon:** no new file; two tables in `transfers.sqlite` (`thorchain_marks`, `thorchain_swaps`).
- **Caps.** At most 25 Midgard lookups per `trace` / `report` / `investigate` run (`--max-swaps`, maximum 200); a lookup past the cap is shown as "THORChain swap not looked up (cap 25 reached; --max-swaps)". `thorchain ADDRESS` reads 4 pages of 50 by default (`--pages`, maximum 20) and says when more exist. Finished swaps (`success`, `refund`) are stored for good; `pending` ones are asked again after 10 minutes. `--offline`: stored swaps only, the rest said as not looked up offline. `--fresh`: asks again.
- Specs: new `thorchain-swaps`; `network-access` "Known hosts only" modified.
- Docs: README, `openspec/docs/architecture.md` (host, tables, caps), `openspec/docs/security.md` (what goes to the host), `ЛОКАЛЬНІ-ЗМІНИ.md`.
