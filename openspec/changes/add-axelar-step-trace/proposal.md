# Proposal

## Why

Left open by add-axelarscan-legs (its task 2.1: "the step trace and the page show no Axelar legs today and stay as they are"). The CLI `trace` names the other side of every Axelar leg and Axelarscan's record of it, but the web page shows none of it:

- in *Step by step*, a transfer to or from an Axelar address is listed as a plain row whose counterparty is "Axelar ITS" or "Axelar (XRP Ledger multisig)" (type `bridge`). Adding it draws the Axelar node, and the trail ends there: the receiver on the other chain, the sender of an XRPL payout and whether the funds arrived are not shown anywhere on the page;
- in *Auto trace*, `/api/trace` stops at the Axelar node (type `bridge`, terminal) and the arrow carries nothing about the other side.

Checked on 2026-12-04 against the owner's store (offline):

- `steptrace.listing` for rfFc99eqqQgShHQbmM4qFdo4edUnMcWBum (xrp) gives 3 Axelar rows, for 0xd2f641d990a132f5c20a0beacdd989c4a7030e14 (xrplevm) 3, for 0x16A4E49030E2D07D1D58590533651b761841f316 (xrplevm) 150 of 615, for rhnu1DRT9AmPmz9C78WoAiEyXFdaGvxgfk (xrp) 200 of 901; each row says only "Axelar … bridge".
- The store already holds what the CLI found: rfFc99 3/3 legs and 3/3 Axelarscan records (e.g. 12 XRP → 0xd2f6…0e14 on XRPL EVM, Axelarscan: arrived in 0x589ca5…302430, 11.8 XRP); 0x16A4 296 legs / 200 records; rhnu1 156 legs / 100 records (payout F3D340FF…03D0: Axelarscan names sender 0x16a4…f316 on XRPL EVM in 0x030250…f461b2, 0.001 XRP).
- One transaction can give two rows (0x16A4's call 0x030250e8…61b2: 0.001 XRP transfer and 0.6566 XRP gas, both to ITS); both belong to the same leg. Rows with the Axelar Gas Service (refunds) have no leg.
- The CLI resets the Axelar caps per command (`cli.py`), but `serve` is one command: the 50-read and 50-lookup caps would be spent once for the server's whole life.

## What Changes

- **Step listing names the other side.** `/api/transfers` adds, to each row whose counterparty is an Axelar address, the leg as the trace shows it (one line), Axelarscan's line, and where to continue (chain, address, direction) — from the store only, so a listing makes no new request and stays as fast as today.
- **Look up on request.** A row with nothing stored shows *Look up*; the panel also offers *Look up this page*. Both call a new route `GET /api/axelar` for one transaction of the listed address: one chain read and at most 3 Axelarscan requests, stored as the CLI stores them. The route refuses a transaction that is not in the address's stored history with an Axelar address.
- **Continue on the other chain.** When the other side is on a chain ChainRecon reads, the row offers a link that fills in a new step-by-step investigation of that address and chain (opens in a new tab, does not start, as every link). Other chains are named only.
- **Auto trace arrows.** In `/api/trace`, an arrow into or from an Axelar address carries the lines the CLI prints under it (legs grouped, Axelarscan, continue links) as far as the store holds them, so the auto trace makes no Axelar request; legs not stored are named with where to look them up. Clicking the arrow lists them in the panel.
- **Caps per request.** The Axelar (and THORChain/Chainflip) caps are reset per API request in `serve`, as per command in the CLI.

Not in scope: drawing the other chain's address as a node on the same graph (a graph is one chain); saving Axelar lines in investigation files (they come from the store); IBC rows (already named in the listing); Axelar on chains other than `xrp` and `xrplevm`.

Affected: the web page and `serve` only. CLI output, reports, exports and case files are unchanged.

**No new host, no API key, no new dependency, no store change.**

## Capabilities

### Modified Capabilities
- `step-trace`: Axelar legs in the transfer listing, lookup on request, continue links.
- `axelar-bridge`: legs and Axelarscan lines on the page's arrows; caps per web request.

## Impact

`axelar.py` (one leg's data for a row; edge lines as data shared with `trace`), `steptrace.py` (annotate), `trace.py` (`_axelar_lines` split into data + printing; `build_graph` edge field), `webapp.py` (`/api/axelar`, per-request reset), `web/index.html` (row lines, *Look up*, continue link, arrow panel), `selftest.py`, `README.md`, `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
