# Handoff — add-xrpl-evm-staking-rows

Branch `feat/xrpl-evm-staking-rows` off main fde5741. Owner said "Так, починай" 2026-12-04.

Live facts (2026-12-04) in proposal.md: staker 0xD255…f3af verify gap 183.13949117 = rewards 188.09751842 (6 `MsgWithdrawDelegatorReward`, transfers from distribution module ethm1jv65s3…272a) − doubled EVM tx 3C6F63CC… 4.95802725 (type `/ethermint.evm.v1.MsgEthereumTx`, not skipped). Bond denom `poa`; gov deposits in axrp.

## 1.1 done
`ibc.py`: `is_evm_msg` (suffix `.MsgEthereumTx`), module accounts `DISTRIBUTION`/`BONDED_POOL`/`NOT_BONDED_POOL`/`GOV` with `MODULE_KINDS`/`MODULE_NAMES`, `_staking()` gives transfer rows of staking/distribution/gov messages (kinds reward/stake/gov-deposit, non-money denoms like `poa` dropped), `pending`/`pending_value` (native undelegations from `unbond`, gov deposits) replace `staking` in parse, read status, store payload and the note ("N staking/governance move(s) settle outside transactions (X XRP); not counted"); `verify` keys off `pending`. Fixtures: reward-E58B95AB.json, vote-F98B5B31.json, ethermint-3C6F63CC.json (live). Selftest 2619/0.

## 2.1 done
`heuristics.NOT_PAYMENTS` += reward, stake, gov-deposit (trace/analysis already skip rows with a kind). `ibc.MODULE_TEXT`/`module_text`, `module_labels` (fee collector, distribution, bonded/unbonding pools, gov; type `service`, `XRPL EVM …`), loaded in `labels.py`. Step trace: module rows have no counterparty and carry `module_text`; page shows it. Store v27 deletes xrplevm `cosmos_txs`, `cosmos_reads`, Cosmos-side `transfers` rows (no 0x) and `fetched`. Selftest section 305, 2627/0.

## 3.1 done (live, 2026-12-04)
Owner store upgraded to v27 on first run. `verify 0xD255…f3af --chain xrplevm`: CONSISTENT, computed 9.96000000 = chain 9.96000000 (was MISMATCH −173.17949117), 51 transfers, no Cosmos-side note; 5 reward rows 188.09751842 XRP (the sixth withdrawal paid nothing), tx 3C6F63CC… no longer a row. `verify 0xD2F6…0e14`: CONSISTENT 0.002 = 0.002, 9 transfers. `trace 0xD255… --depth 1`: only the 177.7723 XRP (5 tx) to 0xe3d3…4130, the distribution module not shown. CONSISTENT is the top verdict here (no gross totals on xrplevm); the task text said VERIFIED.

## 3.2 done
README: Cosmos-side section (rewards, stakes, deposits as rows; payouts without a transaction counted), limitations line, roadmap line now names block events, layout line. architecture.md: parse rules, pending note, store v27. ЛОКАЛЬНІ-ЗМІНИ.md: new section.

## 3.3 done
Selftest without keys 2627/0 (sections 302, 304, 305), `openspec validate add-xrpl-evm-staking-rows --strict` valid, specs 34/34. All tasks done, one commit each, nothing pushed. Next on the owner's word: archive (MODIFIED requirement into `xrplevm-cosmos-side`), merge into main, push.
