# Tasks

## 1. Storage and import

- [x] 1.1 `bulk.py`: table `freezes` (design decision 3) created by `_create`/`_upgrade`; `replace_dataset(meta, rows, freezes=None)` replaces a dataset's facts in the same transaction; `drop_dataset` removes them; `bulk.freezes(address, include_hidden=False)` honours the hide list. Verify: new selftest section — a fresh and an old-schema database both get the table, a failed replace keeps previous facts, a successful one drops an absent address, a hidden dataset's facts are not returned.
- [x] 1.2 `labels._wa_rows`: collect facts from `tether-blacklist`/`circle-blacklist` source parts before every skip (decision 1), map issuer/token/chain, validate, count unsupported chains; `_fetch_wa`/`update()` pass them to `replace_dataset`; update note "kept N Tether and M Circle blacklist entries as facts (not labels)". GraphSense note for `black_list` reworded (decision 2). Verify: selftest fixture with `frozen`, merged `ofac-sdn+graphsense+tether-blacklist`, `etherscan-labels+tether-blacklist` (no `--etherscan-derived`), `tether-blacklist+circle-blacklist` and polygon rows → expected facts, labels and note; sections stubbing `WA_URL` still pass.

## 2. Wording and live check

- [x] 2.1 `freeze.py`: `stored(address, chain)`, `describe_stored(f, reason=None)`, `combine(live, stored)` (decision 5) with the spec's wordings (snapshot, "not checked live: <reason>", history when live disagrees). Verify: selftest cases for live frozen + stored, live not frozen + stored (history), live error + stored, no live + stored, stored absent.
- [x] 2.2 `assess.py`: "frozen by issuer" weight 0 (decision 6). Verify: selftest — stubbed live freeze gives the signal with weight 0 and the same score as without it.

## 3. Output

- [ ] 3.1 `audit.evidence()["freezes"]` and `cli labels why` (hidden ones marked "hidden on this machine"); `audit.provenance()["freezes"]`. Verify: selftest on `labels why` output for a frozen unlabelled address, a frozen exchange wallet (label unchanged) and a hidden dataset; control codes in stored text do not reach the terminal.
- [ ] 3.2 `report.collect`: subject uses `combine` (also for exchange wallets: stored facts only); every address in `label_evidence` gets its stored facts, and addresses with only a freeze fact are added; JSON `freezes` per address. Markdown/HTML "Stablecoin blacklists" section, escaped through `untrusted`. Verify: selftest case file (offline) with a frozen subject and a frozen counterparty — MD/HTML/JSON contain the spec wordings; risk scores unchanged by the facts.
- [ ] 3.3 `investigate`: guidance falls back to the stored fact when the live check failed or is offline, worded as a snapshot. Verify: selftest with `chains.OFFLINE` and a stored fact.

## 4. Checks and docs

- [ ] 4.1 `openspec/docs/architecture.md` Labels section (freezes table, sources, no risk); `ЛОКАЛЬНІ-ЗМІНИ.md` (Ukrainian: freeze facts, score change of −40 for frozen addresses). Verify: docs mention table `freezes` and the weight change.
- [ ] 4.2 Full checks: `python selftest.py` in a scratch venv with `.[web,pdf,labels]` (0 failed) and `openspec validate add-stablecoin-freeze-facts --strict`; optional live run of `update-labels` recording kept counts in design.md Context. Verify: both pass; counts recorded.

## Workflow follow-up

- Archive the change (`/opsx:archive`) and sync both spec deltas; merge `feat/stablecoin-freeze-facts` into `main` when the owner asks.
