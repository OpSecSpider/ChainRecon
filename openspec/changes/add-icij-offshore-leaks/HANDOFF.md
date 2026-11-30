# HANDOFF — add-icij-offshore-leaks

## 1.1 Research (2026-11-29)

- Download page (offshoreleaks.icij.org/pages/database): database under the Open Database License, contents under Creative Commons Attribution-ShareAlike; "Always cite the International Consortium of Investigative Journalists".
- `https://offshoreleaks-data.icij.org/offshoreleaks/csv/full-oldb.LATEST.zip`: 200, no redirect, `server: AmazonS3` behind CloudFront, 72,783,104 bytes, `Last-Modified: Thu, 26 Nov 2026 16:14:55 GMT`, ETag present, `accept-ranges: bytes`. `If-Modified-Since` with that date → **304**. Full download 1.5 s here.
- Members: `GENERATED_ON_20261126.txt`, `nodes-entities.csv`, `nodes-officers.csv`, `nodes-addresses.csv`, `nodes-intermediaries.csv`, `nodes-others.csv`, `relationships.csv` (sizes in proposal.md).
- Rows (all node ids numeric): entities 814,344 (29 empty names, longest 128), officers 771,315 (61 empty, longest 226), intermediaries 26,768 (1 empty), others 2,989.
- `sourceID` values: Panama Papers, Bahamas Leaks, Offshore Leaks, Paradise Papers - <registry or Appleby> (Malta, Nevis, Aruba, Barbados, Bahamas, Samoa, Cook Islands, Lebanon, Appleby), Pandora Papers - <provider> (Alcogal, SFM, Commence Overseas, Alpha Consulting, Fidelity, Trident Trust, CILTrust, Il Shin, OMC, Asiaciti).
- Reading the four node files with `zipfile` + `csv.DictReader` (stream, field limit 1 MB): 3.9 s in total — re-matching on every entity replacement (decision 5) is cheap.
- Headers as in proposal.md. Nothing in design needs to change.
