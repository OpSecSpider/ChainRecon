# HANDOFF — add-icij-offshore-leaks

## 1.1 Research (2026-11-29)

- Download page (offshoreleaks.icij.org/pages/database): database under the Open Database License, contents under Creative Commons Attribution-ShareAlike; "Always cite the International Consortium of Investigative Journalists".
- `https://offshoreleaks-data.icij.org/offshoreleaks/csv/full-oldb.LATEST.zip`: 200, no redirect, `server: AmazonS3` behind CloudFront, 72,783,104 bytes, `Last-Modified: Thu, 26 Nov 2026 16:14:55 GMT`, ETag present, `accept-ranges: bytes`. `If-Modified-Since` with that date → **304**. Full download 1.5 s here.
- Members: `GENERATED_ON_20261126.txt`, `nodes-entities.csv`, `nodes-officers.csv`, `nodes-addresses.csv`, `nodes-intermediaries.csv`, `nodes-others.csv`, `relationships.csv` (sizes in proposal.md).
- Rows (all node ids numeric): entities 814,344 (29 empty names, longest 128), officers 771,315 (61 empty, longest 226), intermediaries 26,768 (1 empty), others 2,989.
- `sourceID` values: Panama Papers, Bahamas Leaks, Offshore Leaks, Paradise Papers - <registry or Appleby> (Malta, Nevis, Aruba, Barbados, Bahamas, Samoa, Cook Islands, Lebanon, Appleby), Pandora Papers - <provider> (Alcogal, SFM, Commence Overseas, Alpha Consulting, Fidelity, Trident Trust, CILTrust, Il Shin, OMC, Asiaciti).
- Reading the four node files with `zipfile` + `csv.DictReader` (stream, field limit 1 MB): 3.9 s in total — re-matching on every entity replacement (decision 5) is cheap.
- Headers as in proposal.md. Nothing in design needs to change.

## 3.1 Live check (2026-11-29, owner's ~/.chainrecon)

- `chainrecon update-labels --icij`: 1 min 14 s in all (every label list plus ICIJ). Download of the 72.8 MB archive, then: read 814,315 entities, 2,989 others, 26,767 intermediaries, 771,254 officers; **786 matches for 348 entities** (673 entity nodes, 99 officers, 12 intermediaries, 1 other; 774 for organisations, 7 for persons). Archive kept at `~/.chainrecon/icij/full-oldb.zip` (72.8 MB) with its `Last-Modified`.
- Second request: 304, "unchanged since 2026-11-26", 0.09 s. Re-match from the stored archive without network: 8.1 s.
- Most matches per entity: Vertex 14, Paladin Finance 12, Venus 11, Genesis Finance 10, Gemini 9, Anchor 8, Cetus 8, Rose 8, Aztec 7, Gamma 7, Harmony 7, Indigo 7 — DeFi brands that are ordinary words. No entity near the 100 cap, so the stop list stays as designed.
- Sample for the owner (all look like namesakes from before the crypto entity existed, which is what "same name only, not a finding" says):
  - cr:chatex / OFAC holder CHATEX → CHATEX LTD., BVI, Panama Papers (data through 2015; Chatex the exchange started 2019).
  - cr:cryptex / OFAC Cryptex → CRYPTEX CORPORATION, Nevis (Paradise Papers, through 2016).
  - cr:grinex / OFAC Grinex → GRINEX LIMITED, Malta (Paradise Papers, through 2016; Grinex appeared 2025).
  - OFAC Hydra → 4 companies named HYDRA CORPORATION / HYDRA LTD in Bahamas, Malta, Nevis.
  - OFAC FIRST CREDIT BANK → FIRST CREDIT BANK LIMITED, Bahamas.
  - cr:wormhole → Wormhole, Ltd., BVI (Panama Papers).
  - gemini → 9 companies named GEMINI (Niue, Bahamas, Malta, Turks and Caicos, Barbados, Nevis).
  - Persons (7): Wei Zhang ×5 officers (Panama, Pandora, Offshore Leaks), Zhi Chen ×1, Rakesh Sharma ×1 — very common names; leads only.
- Owner's bulk_labels.sqlite copied before the run to the session scratchpad (not kept in the repo).

## 3.3 Full checks (2026-11-29)

- `PYTHONPATH=src .venv/bin/python3 selftest.py`: 1937 passed, 0 failed (sections 224–228 new).
- `openspec validate add-icij-offshore-leaks --strict`: valid; `openspec validate --specs --strict`: 26/26.

## State

All tasks done on `feat/icij-offshore-leaks`, one commit each. Not archived, not merged, not pushed. Next: archive (new spec `offshore-leaks`, network-access gains "ICIJ only with its flag"), merge into main and push on the owner's word.
Not checked: the web page itself (no panel change in this change; `/api/entity` is covered by selftest).
