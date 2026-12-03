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

## 3.1 Live check (2026-12-03, owner's store, now v25)

- `profile 0xD2F6…0e14 --chain xrplevm`: 2 transfers, both from 🌉 Axelar ITS (16.0999 XRP in). The explorer's balance said 11.802 XRP; the chain (rpc.xrplevm.org `eth_getBalance`, Cosmos REST bank balance) says 0.002. Cause: the account sent 4.23495 and 11.737 XRP on by IBC `MsgTransfer` (channel-3, to osmo102vq2rxm6qk57m3dvndfpckq8lnyyhrzrgw7pl) from its Cosmos spelling ethm16tmyrkvs5ye0tss2p04vmkvfcjnsxrs5t0ugmz — not visible to the EVM explorer. Fixed: balance from rpc.xrplevm.org; `verify` names the ethm1 account and governance.xrplevm.org. Reading IBC transfers = follow-up change.
- `trace … --direction in` on it: "Axelar: 11.8 XRP sent by rfFc99…WBum on the XRP Ledger" and 4.29995 XRP, each with `--direction in` command. `tokens`: no token transfers (XRP is native). `verify`: ✗ 16.09995 vs 0.002 with the Cosmos note.
- `trace rfFc99…WBum --chain xrp`: "12 XRP sent, fee 0.2 XRP, about 11.8 expected → 0xd2f6…0e14 on XRPL EVM" and "4.49995, fee 0.2, about 4.29995" — both match the arrivals exactly. 2.1 s.
- `trace 0x16A4…f316 --chain xrplevm`: 149 hashes into ITS (a bot); first run printed one line per transfer → grouped now: "Axelar, 50 transfers: 0.05 XRP (gas paid 32.89 XRP) → rhnu1DRT…gfk on the XRP Ledger", "99 Axelar transfers not looked up: over this command's cap of 50 … running it again reads the next 50". Older ones went to Solana (receiver as 32 bytes → now base58) and Base. ~47 s for 50 `gettxinfo` reads.
- `trace rhnu1DRT…gfk --chain xrp --direction in`: 406 payouts from Axelar's account; reading each with `tx` hit xrplcluster's quota (waits of 73 s). Fixed: `xrpl._row` hands entries touching Axelar's account to `axelar.note_xrpl`, which keeps and stores the leg from the memos already in the history entry; `tx` is read only for histories stored before.
- Legend line names Axelar. Selftest 300 (balance RPC, Cosmos note, grouping, base58, legs from the history read), 2558/0. Specs: network-access split (balance requirement), axelar-bridge grouping + Cosmos note requirements; design decision 13.

## 3.2 (2026-12-03)

README: API-keys and chain tables (XRPL EVM row), bridges paragraph (Axelar labels; XRPL EVM bank mints), new section "Axelar (XRP Ledger ↔ XRPL EVM and other chains)", limitation on the Cosmos side, roadmap (XRPL EVM/Axelar line replaced by IBC + Axelarscan follow-ups), project layout. architecture.md: XRPL EVM bullet, KEYLESS_EVM_APIS, chain table row, Axelar paragraph, store v25. ЛОКАЛЬНІ-ЗМІНИ.md section.

## 3.3 (2026-12-03)

Selftest without any key 2558/0 (sections 295–300); `openspec validate add-xrpl-evm-axelar --strict` valid; `openspec validate --specs --strict` 32/32. All tasks done; not pushed. Next on the owner's word: archive (new spec axelar-bridge; evm-history, network-access synced), merge --no-ff into main, push. Follow-ups: XRPL EVM Cosmos side (IBC transfers of ethm1 accounts, seen going to Osmosis), Axelarscan record, token-contract interchainTransfer; paused add-blockscout-fallback should rebase onto KEYLESS_EVM_APIS.
