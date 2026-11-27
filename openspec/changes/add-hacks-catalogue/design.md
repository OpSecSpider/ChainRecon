# Design

## Context

- **Labels.** `labels.lookup(addr)` returns the one shown label: `known.json` first, then imported lists (`imported` table of `bulk_labels.sqlite`, with `dataset`, `name`, `type`, `category`, `actor`). Hack-like categories today: wallet-attribution `hack` (169 rows on the owner's machine), GraphSense `service_hack` (228), `os-us_fbi_lazarus_crypto` `hack` (33). `risk.py` maps them to the `hack` category (85).
- **Curated records.** `labels/entities.json` holds curated entities; custodial mixers (4.14) are entity records with a `mixer` block whose addresses are cited `known.json` entries plus sanctions rows read at run time (`mixers.py`). The catalogue follows that pattern.
- **Evidence.** `audit.evidence(addr)` feeds `labels why`.
- **Cases.** `case.py` keeps the case's addresses; `casefile.py` renders HTML/PDF/JSON; untrusted text goes through `untrusted.py`.
- **Reference cases.** `tools/fixtures/cases/<id>/case.json` (title, seed, sources, facts) checked by `tools/reference_cases.py`.

## Goals / Non-Goals

**Goals:**
- Name the incident behind an address, with date, loss, how, attribution and sources.
- Keep every incident address traceable to a cited source, or marked as linked by name.

**Non-Goals:**
- Downloading a hacks list (decision 1).
- Labels or risk from the catalogue.
- Complete coverage: the catalogue is curated and says so.

## Decisions

### 1. Own curated catalogue, no download

Checked 2026-11-27. DefiLlama `api.llama.fi/hacks` returns 1,378 incidents (810 KB) with `name`, `date`, `amount`, `chain`, `classification`, `technique`, `targetType`, `description`; `source` is empty in all rows and only one description holds an address. defillama.com/terms (effective 24 June 2025) covers the public API, licenses use "for personal, non-commercial purposes", forbids automated access, mirroring and republishing the data; the free API docs (api-docs.defillama.com) do not list `/hacks`, the Pro list does. SlowMist Hacked publishes no API, export or terms. The owner chose a curated catalogue (2026-11-27). Records are written for ChainRecon from primary sources; amounts and dates are taken from the cited source, not from DefiLlama. DefiLlama may be cited as a secondary source URL in a record, like any web page, but nothing is fetched from it.

### 2. Record format

`labels/hacks.json` is a JSON list, newest first:

```json
{
  "id": "bybit-2025",
  "name": "Bybit",
  "date": "2025-02-21",
  "date_note": "optional: e.g. date the theft was reported, or conflicting dates in the sources",
  "victim": {"name": "Bybit", "kind": "exchange", "entity": "bybit"},
  "chains": ["eth"],
  "loss": {"usd": 1460000000, "stated": "401,347 ETH, ... ($1.46 billion), per Bybit", "source": "<url>"},
  "how": "One or two sentences in our own words, only what a cited source says.",
  "attribution": {"actor": "DPRK (TraderTraitor)", "by": "FBI PSA I-022625-PSA, 26 February 2025", "url": "<url>"},
  "names": ["bybit exploiter", "bybit hacker"],
  "sources": [{"title": "...", "url": "...", "kind": "victim|vendor|law-enforcement|court|research"}],
  "addresses": [{"source": "<url>", "role": "what the source says these are", "eth": ["0x..."], "btc": ["bc1..."]}],
  "case": "bybit-2025",
  "checked": "2026-11-27"
}
```

Required: `id` (lower-case slug, `<victim>-<year>`, `-2` suffix for a second incident that year), `name`, `date` (ISO `YYYY-MM-DD`, `YYYY-MM` or `YYYY` when the source gives no more), `chains` (ChainRecon chain ids; may be empty when no source names a chain), `how`, `sources` (at least one of kind `victim`, `vendor`, `law-enforcement` or `court`), `checked`. Optional: `date_note`, `victim.entity` (a `cr:` id must exist in `entities.json`; other ids are GraphSense actor ids, resolved once imported), `loss` (`usd` only when the source gives dollars), `attribution` (must name who attributes it; charges are written as allegations), `names`, `addresses`, `case`. `victim.kind`: `exchange`, `bridge`, `defi`, `wallet`, `custodian`, `chain`, `other`. `vendor` is the maker of the affected product (e.g. Coinkite for Coldcard). A record that fails validation stops the load with the record's id and the field; selftest loads the shipped file. Every address in `addresses` must pass `addresses.validate` for its chain (bech32 and base58check checksums) at load. Mixed-case 0x addresses are also checked against EIP-55 by selftest (`hacks.validate(..., eip55=True)`, a pure-Python Keccak-256 added to `addresses.py`, about 0.25 s for the shipped file), so a copying error fails the test run without slowing every load; `addresses.validate` itself is unchanged.

### 3. Addresses: cited and linked by name

- **Cited.** Either an `addresses` block in the record, whose `source` is a law-enforcement, court, victim or vendor document listing them (e.g. 51 addresses from FBI PSA I-022625-PSA), or a `known.json` entry with `"incident": "<id>"` that keeps its own `source` and `source_kind`. Addresses in a record's block are incident context only: they add no label and no risk (spec: incidents never change labels or risk). `known.json` entries keep the label they already had. An unknown incident id fails selftest.
- **Linked by name.** An `imported` row whose category maps to `hack` in `risk.py` and whose normalised name (`bulk.normalise`) starts with a normalised `names` alias of exactly one incident, and whose chain is one of the incident's chains (any chain when `chains` is empty). Aliases must be lower case and at least two words. Two incidents may share the start of an alias (Ronin 2022 and a later Ronin incident); a row whose name fits aliases of two incidents is linked to none and counted as ambiguous in `hacks show`. Rows of datasets that name one actor for many incidents (`os-us_fbi_lazarus_crypto`) and rows the user hid are never linked. Read per call, never stored.
- **Not linked:** FBI Lazarus rows by actor alone (one actor, many incidents), addresses a source pools across several incidents (e.g. the six bitcoin addresses of the FBI's 22 August 2023 release, "from several cryptocurrency heists"), freezes, clusters, Tornado pairings.

### 4. Outputs

- `hacks list`: date, id, name, victim kind, chains, loss (stated), number of cited and name-linked addresses; newest first; `--chain`, `--since`; `--json` with the records and counts.
- `hacks show ID` (id, or name in any case): the record, sources with kinds, attribution with who made it, then addresses by chain: `cited` rows with their source, `linked by name` rows with dataset and upstream name. Max 1,000 rows, then "and N more". `--json` carries everything with `"link": "cited" | "name"`.
- `labels why ADDR`: `incident   : Bybit, 2025-02-21 (bybit-2025) — cited in known.json` or `— linked by name from wallet-attribution "Bybit Exploiter 12"`.
- Cases: "Incidents touched" — each incident whose cited or linked addresses are in the case, with the case addresses that tie it, at most 50 incidents. In HTML, URLs pass `_safe_url` and names go through the escaping used for case text.
- Reference cases: `case.json` gains `"incident"`; `reference_cases.py` prints the incident line and fails when the id is unknown.

### 5. Wording

An incident line says what sources state: "Bybit (2025-02-21): about 401,000 ETH and staked ETH taken, per Bybit; attributed to DPRK by the FBI". A name link says "linked by name — the upstream label's name matches the incident; not checked against a post-mortem". No output says an address "is the hacker".

### 6. Seed

The first release has 13 incidents (task 1.1, 2026-11-27), each with a law-enforcement or vendor source read that day: Binance 2026, Coldcard 2026, Bybit 2025, WazirX 2024, DMM 2024, Stake 2023, Alphapo 2023, CoinsPaid 2023, Atomic Wallet 2023, Harmony 2022, Ronin 2022, Bitfinex 2016, Mt. Gox 2011. 967 cited addresses come from four FBI notices (Binance 628, Harmony 255, Bybit 51, Stake 33), all checksum-verified; 8 more are `known.json` entries (Ronin 1, Coldcard 7). Left out until a primary source is read: AFX Trade 2026 (only press reports of its statement), Upbit, Radiant Capital and Rain (named in the 2025 joint statement without dates). HANDOFF.md lists what was read.

## Risks / Trade-offs

- **Coverage is small.** A wallet from an uncatalogued hack keeps its label and gets no incident. Outputs never say "no incident" as if it meant "not a hack".
- **Name links can be wrong.** Upstream names vary; the two-word alias rule, the chain check and the ambiguity rule limit it, and every name link is marked.
- **Upkeep.** New incidents need a record; README says how to propose one (issue with a primary source).
