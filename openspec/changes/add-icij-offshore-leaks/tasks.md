# Tasks

## 1. Import

- [ ] 1.1 Research (network): re-read the ICIJ download and licence pages, HEAD the archive (size, `Last-Modified`, whether `If-Modified-Since` gives 304), and the column headers and `sourceID` values of the four node files. Verify: facts in HANDOFF.md; proposal and design updated where they differ.
- [ ] 1.2 `labels/icij.py`: conditional download with the 200 MB cap and same-host redirects, `.part` then rename, member and header checks, the 1 GB member cap (design decisions 1–2). Verify: selftest with stubbed HTTP — 200 stores the archive, 304 keeps it, oversize, not-a-zip, missing member and missing column each fail and keep the previous archive.
- [ ] 1.3 Normalisation and matching (decision 3): legal-form stripping, stop words, 4-character minimum, Person rules and the comma order. Verify: selftest on a fixture zip — every scenario of "Names are matched exactly" and "Person entities match only people" in the spec.
- [ ] 1.4 Storage (decision 4): `offshore_leaks`, `offshore_leaks_counts`, the `icij-offshore-leaks` dataset row, one transaction, 100 per entity; `--icij --drop`. Verify: selftest — 140 matches store 100 with count 140; drop removes archive, tables' rows and dataset row; no address or relationship column exists.
- [ ] 1.5 `update-labels --icij` report lines and the re-match hook after entity replacement (decision 5). Verify: selftest — first import line, "unchanged since", "ICIJ matches redone: N" without `--icij` and with HTTP stubs that raise.

## 2. Output

- [ ] 2.1 `entities.describe()` gains `offshoreLeaks`; `labels entity` section with 20 matches, URL from numeric node id, citation (decision 6). Verify: selftest — text and `--json`, `null` when never imported, empty URL for a non-numeric id, hostile name printed literally, `--offline` same output with stubs that raise.
- [ ] 2.2 `GET /api/entity` carries `offshoreLeaks`; `labels why` line. Verify: selftest — route JSON; why line with count and command, no match listed; label, type and risk of the address unchanged.

## 3. Checks and docs

- [ ] 3.1 Live check (network, owner's machine): `update-labels --icij`, timings of download and matching, counts per kind, matches per entity (top 20), a sample of 20 matches for the owner to judge, a second run giving 304. Verify: numbers and the sample in HANDOFF.md; stop words or rules adjusted if a generic name collects many matches.
- [ ] 3.2 Docs: `openspec/docs/architecture.md` (host, `icij/full-oldb.zip`, tables, caps), `openspec/docs/security.md` (new host, what is sent), `README.md` (what a match means and does not, licence, citation, `--drop`), `licenses-third-party/icij/NOTICE`, `ЛОКАЛЬНІ-ЗМІНИ.md` in Ukrainian. Verify: docs name the source, licences, caps and that a match never labels.
- [ ] 3.3 Full checks: `PYTHONPATH=src .venv/bin/python3 selftest.py` (offline, no API keys, 0 failed), `openspec validate add-icij-offshore-leaks --strict`, `openspec validate --specs --strict`; HANDOFF.md. Verify: all pass.

## Workflow follow-up

- Archive the change and sync the specs. Merge `feat/icij-offshore-leaks` into `main` when the owner asks.
- Later: OCCRP Aleph (account and key, terms first); ICIJ relationships for context (officer of which company).
