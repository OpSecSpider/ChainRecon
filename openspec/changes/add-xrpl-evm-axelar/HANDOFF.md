# HANDOFF — add-xrpl-evm-axelar

Proposed 2026-12-03 on `feat/xrpl-evm-axelar` off main fc3b5cf. Owner picked "XRPL EVM + Axelar" from the keyless roadmap.

Owner said "Так, починай" 2026-12-03. Progress below, one commit per task.

Live facts (2026-12-02/03) are in proposal.md: explorer.xrplevm.org keyless (300 calls/min), bridged XRP only as 0xEeee token rows from 0x0, Axelar addresses from axelar-contract-deployments mainnet.json (MIT), memo and calldata examples with tx hashes for the selftest.

## 1.1 (2026-12-03)

`config.KEYLESS_EVM_APIS` (name, url, interval, daily, blockscout) replaces `ROUTESCAN_CHAINS`; `etherscan._keyless` paces per host URL, 429 waits Retry-After or x-ratelimit-reset (ms, ≤ 60 s), a daily-limit text counts only for a host with a daily allowance, status "2" raises (not cached). `xrplevm` in every per-chain map, web picker, `chains` list ("no API key needed", host named per line). Selftest 295; the two Avalanche `chains` checks reworded for the new heading. 2499/0.

## 1.2 (2026-12-03)

Live: a plain native send (0x08d7…→0xc03b… 60 XRP, tx 0x196e04…5241; 0x5289…→0x36e1… 15 XRP) makes no token row; bridging out (0x16A4…f316, tx 0x94f452bd…) shows the tx value (gas only) to ITS and a 0xEeee row of the bridged 0.001 XRP to 0x0. Blockscout has no `proxy` module; `transaction gettxinfo` gives from/to/input/value.
Code: `chains.NATIVE_TOKEN["xrplevm"]`, `spam._NATIVE_CONTRACTS`, new `axelar.py` (ITS, selectors, cap 50 with `reset`/`unasked`, `evm_tx`, `mark_coin_rows`), `etherscan.get_tx`, `cli` resets the cap per command. Selftest 296, 2507/0.
