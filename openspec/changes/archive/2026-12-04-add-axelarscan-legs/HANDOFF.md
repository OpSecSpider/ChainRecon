# HANDOFF — add-axelarscan-legs

Branch `feat/axelarscan-legs` off main d6da698. One commit per task, nothing pushed.

## 1.1 Reading Axelarscan

`fetchers/axelarscan.py`: `search(txHash=… | messageId=…)` — one POST to https://api.axelarscan.io/gmp/searchGMP, `size` 10, paced 0.5 s, not cached; any other key (an address search) raises ValueError; HTTP errors, error bodies and answers without a `data` list raise `AxelarscanError` naming the host. `axelar.py`: `record_from(chain, tx, search)` follows the hub hop both ways (source → `executed` on `axelar` → `txHash` of the hub tx → the message whose `parentMessageID` is the first; arrival → `parentMessageID` → `messageId`), state from `simplified_status`, amount from `interchain_transfer` decimals (XRPL drops 6). Fixtures `tools/fixtures/axelarscan/` (trimmed answers recorded 2026-12-04). Selftest section 309. Function name `_state` clashed with the cap dict → `_scan_state`.

## 1.2 Store and cap

`store.py` v29: `axelarscan_messages (chain, tx_hash, state, payload, fetched_at)`, `axelarscan_get/put`. `axelar.scan(chain, tx)`: arrived/failed reused for good, pending and notfound asked again after an hour (older answer shown offline or at the cap), errors not stored (`scan_error()`), cap `SCAN_CAP` 50 separate from the chain-read cap, `reset(scan_cap=)`. Selftest section 310; section 307's version check now `>=`.

## 2.1 Into the trace

`axelar.scan_text`, `mismatch`, `scan_group`; `trace._axelar_lines` adds the Axelarscan line(s) under each leg group, the payout sender's `--direction in` command, and puts `lines`/`follow`/`axelarscan` on the link finding (reports, export, case files carry it). Step trace and the page show no Axelar legs and stay as they are. Selftest guard: `fetchers.axelarscan.search` raises in every section unless stubbed (`AXELARSCAN_REAL` for section 309). Section 311.

## 3.1 Live check (2026-12-04, owner store upgraded to v29)

- `trace rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum --chain xrp`: `Axelarscan: 3 of 3 looked up — 3 arrived (19.3326 XRP)` = chain data's "about 19.3326 XRP expected there". Second run and `--offline`: 0 requests.
- `trace 0xD2F641d990A132F5c20a0beaCdD989C4a7030e14 --chain xrplevm --direction in`: 3 arrived (19.3326 XRP), sent by rfFc99…WBum on the XRP Ledger — same as the ITS payload; 6 requests (2 per leg).
- `trace rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk --chain xrp --direction in`: the payout group (previously "the XRP Ledger does not name the sender") now names 0x16a4…f316 on XRPL EVM (plus a Stellar sender) and offers `chainrecon trace 0x16a4e49030e2d07d1d58590533651b761841f316 --chain xrplevm --direction in`; 50 legs per run (100 requests), the rest at the cap; second run 100 of 153.
- `trace 0x16A4E49030E2D07D1D58590533651b761841f316 --chain xrplevm`: 100 of 146 legs to rhnu1… arrived (0.1 XRP) over two runs; the Solana and Base legs wait at the cap.
- No mismatch between Axelarscan and chain data seen. Added after the live run: group lines sum what arrived and name the senders of in/payout groups (up to 3).

## 3.2 Docs

README (Axelar section: Axelarscan line, payout sender, cap; the roadmap line and "Axelarscan's record … not read" removed), `openspec/docs/architecture.md` (host paragraph, store v29), `ЛОКАЛЬНІ-ЗМІНИ.md`.

## 3.3 Full checks

Selftest without keys 2704/0 (section 307 adjusted; 309, 310, 311 new), `openspec validate add-axelarscan-legs --strict` valid, specs 34/34. All tasks done, one commit each (1.1 54d1785, 1.2 655e257, 2.1 69266b9, 3.1 d8afc18, 3.2 39539fb), nothing pushed. Next on the owner's word: archive (axelar-bridge: ADDED three requirements, MODIFIED "Sender named in an ITS arrival"; network-access: ADDED one), merge into main, push.
