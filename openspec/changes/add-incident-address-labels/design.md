# Design — add-incident-address-labels

## Context

`add-hacks-catalogue` ships `labels/hacks.json`: 13 incident records, each with sources of kind `victim`, `vendor`, `law-enforcement`, `court` or `research`, an `attribution {actor, by, url}`, and optional address blocks `{source, role, <chain>: [addresses]}` whose checksums are checked at load. Its rule was that an incident never labels an address or changes risk (decision 4 there). The owner left the risk question open on 2026-11-27 and asked for a separate change; this is it.

Precedent: `os-us_fbi_lazarus_crypto` (OpenSanctions copy of the FBI's Lazarus address list) is an official-list dataset, type `scam`, category `hack`, and `risk.official_entries` gives it `dprk` and `hack` whatever label is shown.

## Decisions

### 1. Which citations count

A block counts when its `source` URL equals the `url` of one of the record's sources of kind `law-enforcement` or `court`. Blocks from a `victim` or `vendor` source, `known.json` `incident` entries and name links do not count. The rule is checked when the catalogue loads; a block whose source is in none of the record's sources already fails validation (4.15).

Why only law enforcement and courts: they publish addresses as part of an attribution they stand behind, and they are the sources the FBI Lazarus list precedent already trusts. A victim's own list (e.g. an exchange's "our hot wallet was drained") names victims' addresses as often as attackers'.

### 2. Rows, not imports

`hacks.le_rows()` builds, once per process, a dict `address.lower() → [row]` with the columns `bulk.imported_rows` returns: `dataset "hacks-le"`, `title "Hack incidents — law-enforcement citations"`, `source_kind "official-list"`, `kind "attribution"`, `type "scam"`, `category "hack: <incident id>"`, `name`, `chain`, `url` (block source), `strength` like the FBI list, `actor ""`, `incident` (id), `role`. `bulk.imported_rows(address)` appends these rows (with `hidden` from the hide list) to the stored ones. Nothing is written to `bulk_labels.sqlite`, so `update-labels` and the store need no change, and a new catalogue release takes effect on the next run.

Without a labels database (`_db()` is None) the built-in rows are still returned: they need no download.

### 3. Lookup order

Official tier (0), after the FBI list in `LIST_ORDER` (`hacks-le`: 6). The existing tie-breaks hold: a sanctions row wins, then a row naming a holder (`actor`), so an OFAC or FBI-list row of the same address stays the shown label and `hacks-le` adds its categories. `known.json` still wins over every imported row.

### 4. Name

"<record name> hack (<record date>) — <block role>", the role verbatim, through `untrusted.plain` like other names. For Harmony the role's tail "0x addresses not given a chain by the FBI, read as Ethereum" is a curator note: the name uses the role up to the first `;`, `labels why` shows the whole role.

### 5. Categories

In `risk.official_entries`, a non-hidden `hacks-le` row gives:

- `hack`, basis "<attribution by short form>: <record name> (<role up to ;>)", e.g. "FBI PSA I-022625-PSA: Bybit (operated by or closely connected to TraderTraitor (FBI))". The short form is the source's own label from the record (`sources[].title` up to the first `:`), falling back to "law enforcement".
- `dprk` when `attribution.actor` starts with "DPRK" and `attribution.url` is a `law-enforcement` or `court` source of the record. WazirX's attribution ("based on industry analysis") is law enforcement too, but WazirX has no address block, so nothing changes there.

Several blocks or incidents for one address give one entry each, and `risk.ordered` keeps one entry per category (the first not hidden): an OFAC or FBI-list row of the same address comes first and names the basis; the shown `hacks-le` label's own `hack` (from its category) comes after the official entry and is dropped.

### 6. What the user sees

- `label`: the `hacks-le` name, type scam, risk 100 from `dprk`.
- `labels why`: the `hacks-le` row like any official row (dataset, page URL, role), and the existing incident line now says "— cited in the catalogue: <role>, per <url> — labelled (law-enforcement source)".
- `hacks show`: a column/marker for cited rows that label (law enforcement) versus context only (victim, vendor, known.json); `hacks list` unchanged.
- `case show` / reports: the CASE_NOTE "context only" wording changes to "name links and non-law-enforcement citations are context only".

### 7. Trace and reference cases

The label type is `scam`, as for FBI-list rows; trace decisions follow the type as before. The Bybit reference case's `reaches-any` list equals the 51 PSA addresses; if `refresh_reference_cases.py --expect bybit-2025` changes `expected.json`, the diff is reviewed and recorded in HANDOFF.md, and the check stays "reaches any of the 51".

## Risks

- **A citation is wrong or an address is later cleared.** The row is as good as the notice; `labels hide` removes it locally, a catalogue fix removes it for everyone, and `labels why` always shows the page.
- **Victim addresses in a law-enforcement block.** All four blocks today describe attacker-side addresses ("holding or held stolen assets", "operated by or closely connected to", "received the stolen funds", "contained or continue to contain stolen assets"). Task 1.1 checks each role; a future block whose role names victims must use source kind `victim` or carry `"labels": false` (new optional block field, validated).
- **Cost.** 967 rows in a dict, built once (< 50 ms with EIP-55 off); `imported_rows` adds one dict lookup.
