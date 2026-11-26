# Handoff — add-custodial-mixers (phase-4 item 4.14)

Branch `feat/custodial-mixers` off main c21c07f. Tasks 1.1–4.3 done, one commit or more each (find them by message "add-custodial-mixers N.N"). Selftest 1366/0 (main 1293; new sections 152–160, sections 113, 143 and the store-version check of section 95 updated). `openspec validate add-custodial-mixers --strict` and `openspec validate --specs --strict` pass.

## Deviations from the proposal

- **No document seeds.** Task 1.1 read the FBI affidavit against ChipMixer's alleged operator (E.D. Pa. 2:23-mj-00528), the Bitcoin Fog complaint and an opinion in US v. Sterlingov, and the Treasury releases for Blender.io and Sinbad. None prints one of the service's own addresses. The 14 addresses in the ChipMixer affidavit are the defendant's own. So `known.json` gets no mixer entry, and ChipMixer and Bitcoin Fog say "no published addresses found" with the documents checked. Design, "Research results".
- **`imported.spelled`.** Imported keys are stored lower-cased, but base58 Bitcoin addresses are case-sensitive, so a seed could not be sent to mempool.space. `bulk.replace_dataset` now keeps the source's spelling in a new column. Rows imported before need `update-labels --opensanctions` again; until then a seed is listed with "spelling lost" and is not read.
- **`clusters.meets`.** This is a third new column, because an address met by an ordinary cluster cannot also be its member.
- **`cluster ADDRESS` on a mixer's address** is an error that points to `mixers show`. When offline it shows the stored mixer cluster.
- **Pre-existing bug fixed (1.3).** `labels.risk_categories(address, hit)` recomputed the categories without the curated entity record. As a result `label`, graph facts, `assess` and `cluster` lost `high-risk-exchange` (and now `mixer`). They now reuse the categories the looked-up label carries.
- **`same_as` GraphSense actors.** After the live re-import, GraphSense turned out to have actors `blenderio`, `sinbadio`, `chipmixer`, `bitcoinfog`, so the records are `same_as` them. These give the entity only, never seeds. Seeds come only from `os:` holders.
- **`label` has no `--json`.** The lead is in `/api/label` and `/api/profile` `heuristics`; the spec scenario says so.

## Live check (owner's machine, 2026-11-25)

- `update-labels --opensanctions`: 61 s; Blender.io 45 seeds and Sinbad 2, all with their spelling.
- `mixers grow blender` (defaults):
  - First run: 25 seeds read in 7.4 s; 792 addresses; `medium` (8 links from transactions with ≥ 20 inputs). Stopped with "stopped after 25 histories read — 20 seeds and 747 members not read yet; run again to grow".
  - Second run: the remaining 20 seeds and 5 members read in 42 s; 1,461 addresses (45 at distance 0, 1,416 at distance 1), `medium` (15 wide links). No member cut, no exchange met, no CoinJoin; 1,411 members not read yet.
- `mixers grow sinbad`: 2 reads in 1.8 s, 2 addresses, `high`, complete. Its two seeds never co-spent with anything.
- `--offline label 31jUag3UnESVXfucYtzfajNFuHCPhWQe4c` (a member at distance 1): "Unknown address — no label, risk 0/100" and the line "probably a Blender.io wallet (heuristic: mixer-cluster, medium, 1 hop from an OFAC-listed address via 31557820…) — a lead, not a label".
- `--offline mixers list` shows both stored clusters.
- Web (`--offline serve`): the member's Overview shows type unknown, risk 0, the lead line, and the card "Blender.io mixer cluster (heuristic: common-input)" with no Grow button. No console errors.

## Not done / next

- A live trace through a member (it needs transfers of a real victim path); covered by the selftest with stubs.
- Research seeds: GraphSense has 10 ChipMixer addresses from an FC'21 paper (`forensic`) and one Bitcoin Fog address from WalletExplorer. By this change's rule they are not seeds; the owner may decide otherwise.
- Archive the change, sync specs, merge `feat/custodial-mixers` into main when the owner asks.
