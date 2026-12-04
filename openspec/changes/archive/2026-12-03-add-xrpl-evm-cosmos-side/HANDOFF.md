# HANDOFF — add-xrpl-evm-cosmos-side

Proposed 2026-12-03 on `feat/xrpl-evm-cosmos-side` off main 2ab5622, the follow-up named in add-xrpl-evm-axelar decision 13 and the README roadmap.

Live facts (2026-12-03) are in proposal.md: cosmos-api.xrplevm.org keyless (`/cosmos/tx/v1beta1/txs?query=…`, `limit`/`page`/`total`), the two IBC transfers of `ethm16tmy…` (txs E87BE63C…, 1265897D…) that explain the 0.002 XRP balance, escrow derivation checked for channel-3, recv-packet shape from tx 9F59204A….

Waiting for the owner's "так, починай". One commit per task.

Owner said "Так, починай" 2026-12-03.

## 1.1 (2026-12-03)

`fetchers/cosmos.py`: tx search (two queries, `limit=100`, `page`, `total`, stop at a stored hash, 10-page cap), channel client state, open transfer channels, denom traces (30-day cache); errors name the host, never cached. `config.KEYLESS_EVM_APIS["xrplevm"]["cosmos"]` gains `rest`, `tx_explorer`, `denom` (axrp), `decimals`. `addresses.bech32_decode`, `evm_from_cosmos`. Fixtures recorded live in `tools/fixtures/cosmos/` (both queries of ethm16tmy…, IBC in 9F59204A…, timeout refund 83774D57…, a MsgSend, channels, channel-3 client state). Selftest 301, 2571/0.

## 1.2 (2026-12-03)

New `ibc.py`: `parse(tx, me, chain)` turns one Cosmos transaction into rows — fee (ante `transfer` to the fee collector, kind `fee`), IBC out (`ibc_transfer` + `send_packet`), IBC in (`fungible_token_packet` on `recv_packet`, denom coming home unescrowed, else its voucher), refund (`timeout_packet`/`acknowledge_packet` + `transfer` from the escrow), any other `transfer` touching the account (bank sends, multi-send); MsgEthereumTx-only txs skipped, staking/distribution/gov counted, failed txs keep only the fee; `escrow`, `module_address`, `local_denom`, `annotate` (chain id per channel), `chain_name`. Live correction: the account received two Axelar mints (4.29995 + 11.8), proposal and spec fixed. Selftest 302, 2587/0.

## 2.1 (2026-12-03)

`store.py` v26: `cosmos_txs` (parsed rows per tx and account) and `cosmos_reads` (last read: read/cut/failed); the upgrade drops `fetched` records of `xrplevm` so the next read takes the Cosmos side in (design decision 9 updated). `ibc.read` (stored hashes stop the read, annotate, store; offline/failed keep stored rows), `history_rows`, `status`, `status_note`. `chains._evm_native` adds native Cosmos rows for a chain with a Cosmos side, `_evm_token` ("*") adds IBC denom rows. Selftest stubs `cosmos.account_txs` globally (no network); section 303; 2600/0.

## 2.2 (2026-12-03)

Trace: `_ibc_lines` before Axelar — IBC legs grouped per (direction, chain id, channel, token) with fees, a `link` finding (protocol `ibc`, method `ibc-event`, no follow command), the edge not followed; a node line when the Cosmos read was cut, failed or offline without rows, or staking moves were left out. Step trace: IBC rows and fee rows have no node and carry `ibc_leg` / `fee_text`, shown in the page. `verify`: the ethm1 note stays only when the Cosmos read was not complete (with the reason) or left staking out. Escrow labels from the shipped `ibc.CHANNELS` (13 channels, chain ids read 2026-12-03; design decision 5 updated), `ethm1…` spellings found by `label_key`. IBC denoms named from their trace, never priced. Reports and guidance name IBC links. Selftest 304, 2612/0.

## 3.1 live check (2026-12-03)

Owner store upgraded to v26.
- 0xD2F6…0e14 (`ethm16tmy…`): `verify` CONSISTENT, computed 0.002 = chain 0.002 XRP, 6 transfers (2 Axelar mints 4.29995 + 11.8, 2 IBC out, 2 fees), no Cosmos note. `trace`: "IBC: 2 transfers: 15.9719 XRP → osmo102vq…w7pl on Osmosis (osmosis-1) over channel-3; fee 0.126 XRP", not followed. `profile`: Axelar ITS in 16.0999, osmo102vq… out 15.9719. `tokens`: no token transfers. `--offline trace` same lines from the store.
- 0x159d…7ee6 (`ethm1zkw5y8…d28`): `trace --direction in`: "IBC: 20.0151 XRP from osmo1m8wg4…9cv83q on Osmosis (osmosis-1) over channel-3"; `verify` CONSISTENT 20.01505506 = chain.
- 0xd255…f3af (`ethm16f2ll6…`, a staker): bank sends 177.77 XRP in 5 tx to 0xe3d3…4130, followed; trace and verify say "33 staking move(s) on the Cosmos side not counted"; verify mismatch (computed −173.18, chain 9.96) explained by those (rewards and undelegations not read — design scope). Possible follow-up: count staking rewards and unbonding as rows.
Fix after the check: the in-direction edge says "funds came to XRPL EVM's Cosmos side from another chain"; the legend names IBC. Selftest 2612/0.

## 3.2 (2026-12-03)

README: XRPL EVM key-table and chain-table rows name cosmos-api.xrplevm.org; new section "XRPL EVM's Cosmos side"; limitations note rewritten (other Cosmos chains not read, staking counted not read); roadmap line replaced by Axelarscan + staking rows; layout lists `ibc.py`, `fetchers/cosmos.py`. architecture.md: Cosmos-side paragraph, store v26, chains table host. ЛОКАЛЬНІ-ЗМІНИ.md: new section.

## 3.3 (2026-12-03)

Selftest without keys 2612/0 (sections 301–304), `openspec validate add-xrpl-evm-cosmos-side --strict` valid, specs 33/33. All tasks done, nothing pushed. Next on the owner's word: archive (new spec `xrplevm-cosmos-side`, network-access delta), merge into main, push. Possible follow-up: XRPL EVM staking rewards and undelegations as history rows (a staker's verify gap).
