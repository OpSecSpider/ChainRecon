# HANDOFF — add-xrpl-evm-axelar

Proposed 2026-12-03 on `feat/xrpl-evm-axelar` off main fc3b5cf. Owner picked "XRPL EVM + Axelar" from the keyless roadmap.

Owner said "Так, починай" 2026-12-03. Progress below, one commit per task.

Live facts (2026-12-02/03) are in proposal.md: explorer.xrplevm.org keyless (300 calls/min), bridged XRP only as 0xEeee token rows from 0x0, Axelar addresses from axelar-contract-deployments mainnet.json (MIT), memo and calldata examples with tx hashes for the selftest.

## 1.1 (2026-12-03)

`config.KEYLESS_EVM_APIS` (name, url, interval, daily, blockscout) replaces `ROUTESCAN_CHAINS`; `etherscan._keyless` paces per host URL, 429 waits Retry-After or x-ratelimit-reset (ms, ≤ 60 s), a daily-limit text counts only for a host with a daily allowance, status "2" raises (not cached). `xrplevm` in every per-chain map, web picker, `chains` list ("no API key needed", host named per line). Selftest 295; the two Avalanche `chains` checks reworded for the new heading. 2499/0.

## 1.2 (2026-12-03)

Live: a plain native send (0x08d7…→0xc03b… 60 XRP, tx 0x196e04…5241; 0x5289…→0x36e1… 15 XRP) makes no token row; bridging out (0x16A4…f316, tx 0x94f452bd…) shows the tx value (gas only) to ITS and a 0xEeee row of the bridged 0.001 XRP to 0x0. Blockscout has no `proxy` module; `transaction gettxinfo` gives from/to/input/value.
Code: `chains.NATIVE_TOKEN["xrplevm"]`, `spam._NATIVE_CONTRACTS`, new `axelar.py` (ITS, selectors, cap 50 with `reset`/`unasked`, `evm_tx`, `mark_coin_rows`), `etherscan.get_tx`, `cli` resets the cap per command. Selftest 296, 2507/0.

## 2.1 (2026-12-03)

`tools/refresh_axelar.py` (pinned commit 5f831550…, 2026-11-10) → `labels/axelar.json`: 11 addresses on 16 mapped chains (14 EVM by chainId + xrpl + solana by type; Sui, Stellar and unread EVM chains left out). ITS 0xB5FB…9e3C and Gas Service 0x2d5d…a082712 the same on all 14 EVM chains; Gateway 0xe432…8E31 on the newer chains, own Gateways on eth, avalanche, polygon, bsc. `axelar.py` loads it (`entries`, `our_chain` by axelarId, `is_axelar`, `is_its`, `xrp_token_id`). `labels.py` adds bridge labels (entity `cr:axelar`, new curated record in entities.json; chain only when one). Licence in `licenses-third-party/axelar/`. Selftest 297, 2519/0.

## 2.2 (2026-12-03)

Fixtures in `tools/fixtures/axelar/` (XRPL `tx` 99FA7EA4… and 9257CEBF…, Blockscout `gettxinfo` 0x94f452bd… and 0x589ca535…). `axelar.py`: `memos`, `xrpl_leg` (out / message / payout), ABI helpers, `decode_transfer`, `decode_payload` (type 4 from the hub → inner type 0), `decode_execute`, `evm_leg` (out / in / call), `follow_command`, `method_of`. Found: the account_tx entry already holds every memo, so the XRPL side needs no extra read when the history is read (2.3 records it then; the `tx` read stays for stored histories). The payout's message_id is `<hub tx>-<index>`. Selftest 298, 2536/0.

## 2.3 (2026-12-03)

`store.axelar_links` (v25: new table only) with `axelar_get`/`axelar_put` (JSON leg; `none` kept). `axelar.leg_for` (store → offline → cap → XRPL `tx` or `etherscan.get_tx` → store), `edge_hashes`, `leg_text`, `not_looked_up_text`, `finding` (kind link, protocol axelar). `trace._axelar_lines` under each edge to/from an Axelar address; such an edge is not followed ("Axelar — funds cross chains here…"). Report `_link_lines`/intro and investigate headline know Axelar; `thorchain.OTHER_NAMES` names it. Step trace has no protocol lines (THORChain neither), so it is untouched — design/tasks wording adjusted. Selftest 299 (both directions on both chains, offline, cap, report, v24→v25); 294's version check now ≥ 24. 2549/0.
