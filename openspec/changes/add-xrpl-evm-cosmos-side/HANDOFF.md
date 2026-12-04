# HANDOFF — add-xrpl-evm-cosmos-side

Proposed 2026-12-03 on `feat/xrpl-evm-cosmos-side` off main 2ab5622, the follow-up named in add-xrpl-evm-axelar decision 13 and the README roadmap.

Live facts (2026-12-03) are in proposal.md: cosmos-api.xrplevm.org keyless (`/cosmos/tx/v1beta1/txs?query=…`, `limit`/`page`/`total`), the two IBC transfers of `ethm16tmy…` (txs E87BE63C…, 1265897D…) that explain the 0.002 XRP balance, escrow derivation checked for channel-3, recv-packet shape from tx 9F59204A….

Waiting for the owner's "так, починай". One commit per task.

Owner said "Так, починай" 2026-12-03.

## 1.1 (2026-12-03)

`fetchers/cosmos.py`: tx search (two queries, `limit=100`, `page`, `total`, stop at a stored hash, 10-page cap), channel client state, open transfer channels, denom traces (30-day cache); errors name the host, never cached. `config.KEYLESS_EVM_APIS["xrplevm"]["cosmos"]` gains `rest`, `tx_explorer`, `denom` (axrp), `decimals`. `addresses.bech32_decode`, `evm_from_cosmos`. Fixtures recorded live in `tools/fixtures/cosmos/` (both queries of ethm16tmy…, IBC in 9F59204A…, timeout refund 83774D57…, a MsgSend, channels, channel-3 client state). Selftest 301, 2571/0.
