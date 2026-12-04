# Handoff — add-xrpl-evm-staking-rows

Branch `feat/xrpl-evm-staking-rows` off main fde5741. Owner said "Так, починай" 2026-12-04.

Live facts (2026-12-04) in proposal.md: staker 0xD255…f3af verify gap 183.13949117 = rewards 188.09751842 (6 `MsgWithdrawDelegatorReward`, transfers from distribution module ethm1jv65s3…272a) − doubled EVM tx 3C6F63CC… 4.95802725 (type `/ethermint.evm.v1.MsgEthereumTx`, not skipped). Bond denom `poa`; gov deposits in axrp.

## 1.1 done
`ibc.py`: `is_evm_msg` (suffix `.MsgEthereumTx`), module accounts `DISTRIBUTION`/`BONDED_POOL`/`NOT_BONDED_POOL`/`GOV` with `MODULE_KINDS`/`MODULE_NAMES`, `_staking()` gives transfer rows of staking/distribution/gov messages (kinds reward/stake/gov-deposit, non-money denoms like `poa` dropped), `pending`/`pending_value` (native undelegations from `unbond`, gov deposits) replace `staking` in parse, read status, store payload and the note ("N staking/governance move(s) settle outside transactions (X XRP); not counted"); `verify` keys off `pending`. Fixtures: reward-E58B95AB.json, vote-F98B5B31.json, ethermint-3C6F63CC.json (live). Selftest 2619/0.

## 2.1 done
`heuristics.NOT_PAYMENTS` += reward, stake, gov-deposit (trace/analysis already skip rows with a kind). `ibc.MODULE_TEXT`/`module_text`, `module_labels` (fee collector, distribution, bonded/unbonding pools, gov; type `service`, `XRPL EVM …`), loaded in `labels.py`. Step trace: module rows have no counterparty and carry `module_text`; page shows it. Store v27 deletes xrplevm `cosmos_txs`, `cosmos_reads`, Cosmos-side `transfers` rows (no 0x) and `fetched`. Selftest section 305, 2627/0.

Next: task 3.1 (live check).
