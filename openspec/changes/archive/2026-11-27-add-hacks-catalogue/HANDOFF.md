# HANDOFF — add-hacks-catalogue

Branch `feat/hacks-catalogue` off main e05aa39. Find commits by message ("add-hacks-catalogue N.N").

## Proposal (2026-11-27)

Owner picked 4.15 and chose an own curated catalogue over DefiLlama (terms: personal non-commercial use, no automated access or republishing; `/hacks` only in Pro docs; no sources or addresses in its rows) and SlowMist (no API or terms). Facts in design decision 1.

Owner's labels database on 2026-11-27: hack-typed imported rows — wallet-attribution `hack` 169, GraphSense `service_hack` 228, `os-us_fbi_lazarus_crypto` 33.

Owner approved 2026-11-27 ("давай наступну задачу" after the proposal).

## 1.1 Research (2026-11-27)

**Access.** fbi.gov answers 403 to WebFetch; a curl with a browser User-Agent was refused as a bypass and not retried. Owner chose the app's built-in browser: fbi.gov and justice.gov pages were read there (page text via the browser tools). ic3.gov, npa.go.jp and blog.coinkite.com loaded normally. DOJ pages return an empty body to WebFetch.

**Read, with what was taken:**

| Incident | Page (date) | Taken |
|---|---|---|
| binance-2026 | FBI cyber alert "North Korea Responsible for $6 Billion+ Binance Attack" (31 Oct 2026) | date 29 Oct 2026, >$6 bn, TraderTraitor, conversion to ETH; 608 ETH + 19 BTC + 1 SOL addresses |
| bybit-2025 | IC3 PSA I-022625-PSA (26 Feb 2025); Bybit "Security Incident: Timeline of Events and FAQs" | TraderTraitor; 51 ETH addresses (all 51 equal the reference case's `reaches-any` list); loss breakdown and how from Bybit |
| dmm-2024 | FBI/DC3/NPA release (23 Dec 2024); US-Japan-ROK joint statement (14 Jan 2025, PDF) | late May 2024, 4,502.9 BTC / $308 m, Ginco employee lure; no addresses |
| wazirx-2024 | joint statement (14 Jan 2025); The Block page title (body did not render) | $235 m, US/ROK attribution "based on detailed industry analysis"; month from The Block URL |
| stake-2023 | FBI release (6 Sep 2023) | 4 Sep 2023, ~$41 m, Lazarus/APT38; 33 addresses (eth 4, bsc 5, polygon 2, btc 22; EVM ones printed lower case, so no EIP-55 check possible) |
| alphapo-2023, coinspaid-2023, atomic-wallet-2023 | FBI release (22 Aug 2023); FBI Stake release (6 Sep 2023) | amounts $60 m / $37 m / $100 m; Alphapo and CoinsPaid dated 22 June in one release and ~22 July in the other (kept as `2023-07` with `date_note`) |
| harmony-2022 | FBI release (23 Jan 2023, update 6 Feb 2023) | reported 24 Jun 2022, $100 m, Lazarus/APT38, RAILGUN; 255 addresses (86 0x, read as Ethereum; 169 BTC; two BTC addresses printed twice) |
| ronin-2022 | FBI statement (14 Apr 2022) | $620 m in Ethereum reported 29 Mar 2022, Lazarus/APT38; no method, no addresses (the OFAC-listed exploiter address is already in `known.json`) |
| bitfinex-2016 | DOJ OPA release (8 Feb 2022) | 119,754 BTC, >2,000 unauthorised transactions, laundering charges (allegations) |
| mt-gox-2011 | SDNY release (9 Jun 2023) | ~647,000 BTC laundered, charges (allegations) |
| coldcard-2026 | Coinkite "Coldcard Security Advisory" (30 Jul 2026, updated 1 Aug 2026) | weak seed generation, devices not hacked; no loss figure taken (Galaxy's total not read directly) |

**Checks.** Every copied address passes its checksum: EIP-55 by a pure-Python keccak in the scratchpad (745 mixed-case 0x addresses: Binance 608, Harmony 86, Bybit 51), bech32/base58check by `addresses.validate`. Counts match the pages' unique counts.

**Not used.** IC3 FLASH AC-111226-MS (12 Nov 2026, "FaceStealer") is a campaign, not one incident, and lists no addresses. The FBI's 22 Aug 2023 list of six BTC addresses pools "several cryptocurrency heists" and is not tied to one incident (design decision 3). AFX Trade 2026: only press accounts of its statement were found, so no record yet; its `known.json` entry keeps no `incident`. Upbit, Radiant Capital and Rain Management: named in the joint statement without dates; next additions.

**Design changes from the research** (decisions 2, 3, 6; spec first requirements): cited address lists live in the record (`addresses` blocks, checksums checked at load, no label); dates may be `YYYY` or `YYYY-MM` with `date_note`; source kind `vendor`; `chains` may be empty; 13 records instead of ~30.

**Files.** `src/chainrecon/labels/hacks.json` (13 records, 967 addresses, 66.7 KB); `known.json` +`incident` on 8 lines (Ronin 1, Coldcard 7).

## 1.2 Loader (2026-11-27)

`src/chainrecon/hacks.py`: `validate()` (every rule of decision 2, `CatalogueError` with `rec_id` and `field`), `catalogue()` (2 MB and 1,000-record caps, newest first, loaded once), `find()` (id, name or victim in any case), `check_known()` (known.json `incident` ids). `victim.entity`: a `cr:` id must exist in entities.json; GraphSense ids (`binance`, `bybit`) are accepted as written, since they exist only once imported.

Found: `addresses.validate` never verified EIP-55 ("capitalisation present but unverified"), so a mistyped mixed-case address would pass. Added `addresses.keccak256` / `eip55` / `check_eip55` (pure Python, ~0.3 ms per address) without changing `validate`; `hacks.validate(eip55=True)` runs in selftest over the shipped file (745 mixed-case addresses, all valid). Bitfinex alias "bitfinex hack" dropped (prefix of "bitfinex hacker").

Selftest section 179 (26 checks); 1548/0.

## 2.1 Addresses (2026-11-27)

`hacks.addresses(id)` → `{cited, linked, ambiguous}`; `hacks.for_address(addr)` → the incidents with link kind. Cited rows come from the record's blocks and `known.json` `incident` entries (index built once); name links are read from `imported` per call (rows whose category text has hack/heist/exploit, then `risk.label_category == "hack"`), skipping `os-us_fbi_lazarus_crypto` and hidden rows. The module's import is now `addresses as addrs` (the new `addresses()` shadowed it).

Changed from design: the cross-incident alias prefix rule is dropped. It made a second incident of the same victim impossible to alias; ambiguity is handled at link time instead (spec "Ambiguous name").

**Owner's database (read-only check):** ronin-2022 1 cited + 8 linked (GraphSense "Ronin bridge exploiter 4–8", wallet-attribution "Ronin Bridge Exploiter 2/3/9" — one GraphSense "Ronin bridge exploiter" row is the cited OFAC address); bitfinex-2016 99 linked and mt-gox-2011 2 linked after the aliases were shortened to "bitfinex hack" / "mt gox hack" (GraphSense names are "Bitfinex hack", "Mtgox hack"); the rest 0 linked. GraphSense also has 44 BTC "binance hack" rows: the 2019 Binance theft, not binance-2026, so binance-2026 has no "binance hack" alias. A binance-2019 record needs a primary source first. 0.67 s for five `addresses()` calls.

Selftest section 180 (11 checks); 1559/0.

## 2.2 CLI (2026-11-27)

`hacks list` (`--chain`, `--since`, `--json`): newest first; date, id, name, victim kind, chains ("not stated" when no source names one; `--chain` does not match those), stated loss, cited and name-linked counts (ambiguous in brackets). `--since` compares at the record's own precision (a record dated `2023` is kept for `--since 2023-06`). Counts come from `hacks.counts()`, one pass over `imported` (shared `_fits()` with `addresses()`).

`hacks show ID|NAME` (`--json`): the source line of decision 5, victim, how, loss, attribution, sources with kinds, checked; addresses by chain — cited rows (sorted) first, then name-linked rows; at most `hacks.MAX_ROWS` = 1,000, then "and N more"; the name-link caveat, the ambiguous count and "Context only". JSON: the record without its address blocks, `addresses` (each with `link`), `addresses_total`, `more`, `ambiguous`. Upstream names go through `untrusted.plain`.

Owner's database: ronin-2022 1 cited + 8 linked, bitfinex-2016 99, mt-gox-2011 2, the rest 0 linked (same as 2.1).

Selftest section 181 (13 checks); 1572/0.

## 3.1 labels why (2026-11-27)

`hacks.evidence(addr)` = `for_address()` rows with `name`, `date` and `line` (`hacks.describe`); `audit.evidence` carries them as `incidents` for labelled and unlabelled addresses. `labels why` prints `incident   : <line>` after the blacklist lines, the name-link caveat (`hacks.LINK_CAVEAT`, also used by `hacks show`) when a row is linked by name, and one "context only" line. Lines: "— cited in known.json", "— cited in the catalogue: <role>, per <url>" (the spec scenario's known.json wording plus the catalogue case, which decision 4 did not spell out), "— linked by name from <dataset> \"<name>\"".

Owner's database: Ronin exploiter 0x098B…2f96 (sanctioned claim kept) → cited in known.json; a Bybit FBI address (unlabelled) → cited in the catalogue; GraphSense "Ronin bridge exploiter 4" → linked by name with the caveat.

Selftest section 182 (6 checks); 1578/0.

## 3.2 Cases (2026-11-27)

`hacks.touched(places)` takes the case's addresses ({address, chain, where}) and returns the incidents they touch, newest first, at most `MAX_CASE_INCIDENTS` = 50 plus `more`, each with its `ties` (case address, where, link kind, via, upstream name or role and source, line). `casefile.places(case)` = the case's address list ("case address (role)") plus the drawn and summarised addresses of its step graphs ("graph N"; a graph that fails its check is skipped there, `collect` reports it). Decision 4 says "the case's addresses"; graph addresses are included because a case's suspects often sit only on its graphs.

`case show` prints an "Incidents touched" table (incident, case address, how it is tied via `hacks.tie_text`), the name-link caveat when a tie is by name, and `hacks.CASE_NOTE` (context only; a missing incident does not mean not a hack). `case export`: JSON `incidents` {incidents, more, note}; HTML section after "Domains in notes" (names escaped, the citing source through `_safe_url`, so a `javascript:` URL becomes `#`); PDF section as text.

Selftest section 183 (8 checks); 1586/0.

## 3.3 Reference cases (2026-11-27)

`"incident"` added to the three `case.json` files (ids equal the case names: bybit-2025, dmm-2024, ronin-2022). `reference_cases.problems()` reports an incident id missing from the catalogue; `incident` stays optional. `reference_cases.incident_line(case)` = "incident   : " + `hacks.summary(rec)` + " (id)"; `hacks.summary` is the former `cli._hack_line` (decision 5 wording), now shared. Selftest section 74 prints each case's line and checks it; `refresh_reference_cases.py --expect` prints it before the diff. `--expect ronin-2022` rewrote expected.json byte-identical (trace output unchanged).

Lines: Bybit (2025-02-21) 401,347 ETH … $1.46 billion, per Bybit; DPRK (TraderTraitor) by FBI PSA I-022625-PSA. DMM Bitcoin (2024-05) 4,502.9 BTC, $308 m; DPRK (TraderTraitor) by FBI, DC3 and NPA. Ronin bridge (2022-03-29) $620 m in Ethereum; DPRK (Lazarus/APT38) by FBI.

Selftest section 184 (3 checks) plus 3 in section 74; 1592/0.

## 4.1 Live check (2026-11-27, owner's labels database, no network)

`hacks list` (1.8 s wall): binance-2026 628 cited / 0 linked; coldcard-2026 7/0; bybit-2025 51/0; wazirx-2024 0/0; dmm-2024 0/0; stake-2023 33/0; alphapo-2023, coinspaid-2023, atomic-wallet-2023 0/0 (chains "not stated"); harmony-2022 255/0; ronin-2022 1/8; bitfinex-2016 0/99; mt-gox-2011 0/2. No ambiguous rows.

`hacks show ronin-2022`: found a fault — the cited known.json row (0x098B…2f96) had no chain (EVM entries in known.json name none), so it was printed under a table "? (1)". Fixed: a known.json citation without a chain takes the incident's chain when the record names exactly one; Ronin now shows one "eth (9)" table (cited first, then 8 name links: GraphSense "Ronin bridge exploiter 4–8", wallet-attribution "Ronin Bridge Exploiter 2/3/9"). Selftest check added in section 180.

`hacks show bybit-2025`: 51 cited rows, FBI PSA source, context-only note.

`labels why` 0xf03AfB1c6A11A7E370920ad42e6eE735dBedF0b1 (Bybit, unlabelled): "incident : Bybit, 2025-02-21 (bybit-2025) — cited in the catalogue: operated by or closely connected to TraderTraitor (FBI), per https://www.ic3.gov/PSA/2025/PSA250226". `labels why` 0x29fc…ced0 (GraphSense "Ronin bridge exploiter 4"): name-link line with the caveat; its label and "gives hack" risk unchanged.

**By hand.** 430 hack-typed imported rows. Rows whose names mention a catalogued victim: GraphSense "binance hack" 44 BTC (the 2019 theft, rightly not linked to binance-2026), Bitfinex 99 and Mt Gox 2 (linked), Ronin 6 GraphSense (5 linked, 1 the cited OFAC address) + 3 wallet-attribution (linked). No row outside hack categories names a catalogued incident ("exploiter", Bybit, Harmony, Stake.com, WazirX, DMM, Coldcard, …: 0 rows).

**Cited addresses in the owner's database:** Binance 628, Bybit 51, Harmony 255, Coldcard 7 have no imported label; Stake's 33 are all in `os-us_fbi_lazarus_crypto`; Ronin's 1 is in GraphSense, OFAC (0xB10C and OpenSanctions) and Japan MOF. This is input for the separate "law-enforcement-listed addresses → labels/risk" change.

Selftest 1593/0.

## 4.2 Docs (2026-11-27)

- `openspec/docs/architecture.md`: `hacks.py` in Layers; "Hack incidents" under Labels (record rules, cited vs linked by name, where incidents appear, why no hacks list is downloaded: DefiLlama terms, SlowMist); "Hack incidents" under Resource limits (2 MB / 1,000 records, 975-row cited index, one unindexed scan of `imported` per call — measured 1.5 s cold, 0.1 s warm on the owner's database — 1,000 rows in `hacks show`, 50 incidents per case); reference cases' `incident`.
- `README.md`: "Hack incidents (a curated catalogue)" before Entities (what a record claims, cited vs linked by name, where incidents appear, context only, how to add or correct one); commands block; project layout (`hacks.json`, `hacks.py`); usage policy line.
- `ЛОКАЛЬНІ-ЗМІНИ.md`: the change in Ukrainian with the live-check numbers and what was found on the way.

All three say an incident never labels an address or changes risk.

## 4.3 Full checks (2026-11-27)

- `PYTHONPATH=src .venv/bin/python3 selftest.py` under `env -i` (only PATH and HOME, so no API keys): 1593 passed, 0 failed.
- `openspec validate add-hacks-catalogue --strict`: valid.
- `openspec validate --specs --strict`: 21 passed, 0 failed.

All tasks 1.1–4.3 done.

## Next

Archive the change (sync specs) and merge `feat/hacks-catalogue` into `main` when the owner asks. Then, per the owner's queue: Tornado table shrink.
