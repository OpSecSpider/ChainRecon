# Proposal

## Why

Follow-up of `add-hacks-catalogue` (4.15, archived 2026-11-27), whose live check found that most addresses law enforcement published for a hack carry no label in the owner's database: Binance 2026 (628 FBI addresses), Bybit 2025 (51, FBI PSA I-022625-PSA) and Harmony 2022 (255) have no imported label at all; only Stake.com's 33 are labelled, because the same FBI list also reached OpenSanctions' `os-us_fbi_lazarus_crypto`. The catalogue already ships these addresses with their checksums and the FBI page that lists them, but by 4.15's rule an incident is context only: `label` says "Unknown address — risk 0/100" for a wallet the FBI names as holding stolen Bybit funds, and a counterparty check does not see it.

The FBI's Lazarus list via OpenSanctions already gives `dprk` and `hack` whatever label is shown. An FBI notice that lists addresses for one incident is the same kind of source. This change gives those citations the same standing.

## What Changes

- **Law-enforcement citations become an official list.** An address block of a catalogue record whose `source` is one of the record's `law-enforcement` or `court` sources gives every address in it a label from a built-in dataset `hacks-le` ("Hack incidents — law-enforcement citations"), type `scam`, category `hack`, at the official-list tier. Name: "<incident name> hack (<date>) — <role as the source states it>", e.g. "Bybit hack (2025-02-21) — operated by or closely connected to TraderTraitor (FBI)". Source: the page URL; `labels why` names the incident and the page.
- **Risk categories, whatever label is shown.** Such an address gets `hack` (85) with basis "FBI: <incident> (<role>)", and `dprk` (100) when the record's attribution names DPRK and its URL is one of the record's law-enforcement sources. Like the FBI Lazarus list, this holds also when `known.json` or another dataset gives the shown label. The counterparty check of `profile` / `investigate` / `report` then reports DPRK exposure to these addresses without a cut (existing rule).
- **What stays context only.** Name links (imported hack labels matched by alias), `known.json` `incident` entries (they already carry their own label and source), and address blocks cited by a `victim` or `vendor` source give no label and no category, as before.
- **Hiding.** A `hacks-le` row can be hidden on this machine with `labels hide ADDRESS --dataset hacks-le` like an imported row: the label and its categories go away and `labels why` says so. A wrong citation is corrected in `hacks.json` (README says how).
- **No download.** Rows are built from the shipped `hacks.json` when the labels are loaded; nothing is written to `bulk_labels.sqlite` and `update-labels` is unchanged.

Numbers today (catalogue of 2026-11-27): 4 incidents with law-enforcement address blocks — binance-2026 628 (eth 608, btc 19, sol 1), bybit-2025 51, harmony-2022 255, stake-2023 33 — 967 addresses, all attributed to DPRK by the FBI.

Not in scope: new incidents or addresses in the catalogue; OFAC-style "fail closed" for hidden rows (a hidden `hacks-le` row gives nothing, as a hidden FBI-list row does today); the web step trace's own styling.

## Affected

- Code: `hacks.py` (rows for law-enforcement blocks), `labels/bulk.py` (`imported_rows` and `lookup_imported` see the built-in rows; `LIST_ORDER` gains `hacks-le` after the FBI list), `risk.py` (`official_entries` gives `hack`/`dprk` for `hacks-le`), `labels/audit.py` (`labels why` line), `cli.py` (`hacks show` says which addresses are labelled).
- Specs: `hack-incidents` ("Incidents never change labels or risk" modified, new "Law-enforcement citations label addresses"), `risk-scoring` ("Only the shown label and official lists give categories" and "DPRK attribution" modified), `address-labels` ("Source priority" modified).
- Reference cases: `bybit-2025` traces now meet labelled addresses; `expected.json` is rewritten if the trace output changes, with the diff in HANDOFF.md.
- Docs: README, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
- **No new host, no key, no dependency, no store version.**
