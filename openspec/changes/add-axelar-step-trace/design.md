# Design

## Context

add-xrpl-evm-axelar and add-axelarscan-legs give the CLI everything: `axelar.leg_for` (chain data, stored in `axelar_links`), `axelar.scan` (Axelarscan, stored in `axelarscan_messages`), `leg_text`, `scan_text`, `scan_group`, `follow_command`. The page uses none of them. `steptrace.annotate` already gives IBC rows a text of their own (`ibc_leg`), which the panel prints in the counterparty cell. Live facts are in proposal.md.

## Decisions

1. **Row field `axelar`.** For a row whose counterparty is an Axelar address (`axelar.is_axelar`), `annotate` adds `axelar = {state, leg, scan, follow}`: `state` is `found`, `none` (the transaction holds no leg, e.g. a gas refund) or `unread`; `leg` is `leg_text`; `scan` is `scan_text` of the stored record ("" when none is stored); `follow` is a list of `{chain, address, direction, source}` built like `follow_command` (and, for an XRPL payout, from the Axelarscan sender). The counterparty, label and type stay as today, so the Axelar node can still be added.
2. **Store only in the listing.** `annotate` reads `axelar_links` / `axelarscan_messages` and never the network (a page of 200 rows must not make 600 requests). A function `axelar.row_info(chain, address, tx, lookup=False)` serves both the listing (`lookup=False`) and the route (`lookup=True`), so the two cannot drift.
3. **`GET /api/axelar?address&chain&tx`.** Checks before any upstream request: address valid on the chain, chain `xrp` or `xrplevm`, `tx` a hash of that chain's shape, and the stored history of the address holding a row with that hash and an Axelar counterparty — else 400. Then `row_info(..., lookup=True)`: `leg_for` (one chain read) and `scan` (≤3 Axelarscan requests), both stored. `--offline` answers from the store. Same-origin rule as every route.
4. **Caps per request.** `before_request` calls `thorchain.reset()` and `axelar.reset()` (they were reset once when `serve` started). One `/api/axelar` call uses at most 1 read and 1 leg lookup, so the caps only bite in `/api/trace`.
5. **Page, step listing.** Under the counterparty a muted line with the leg and one with Axelarscan's (escaped). `unread` → *Look up* link; *Look up this page* calls the route for the page's unread Axelar rows one at a time (2 per second at most, as Axelarscan's pace), updating each row, and stops on the first error. A `follow` entry whose chain the page offers becomes a link `/?address=…&chain=…&direction=…&mode=step` (built with `URLSearchParams`, `target=_blank rel=noopener`); the link fills in, the user presses Investigate. An address is linked only if `axelar.valid_on` accepted it on the server.
6. **Auto trace.** `trace._axelar_lines` is split: `axelar.edge_lines(address, to, chain, asset, direction)` returns per group `{leg, scan_lines, follow, finding}` (and the not-looked-up groups); `trace` prints them as today, `build_graph` puts them on the edge as `axelar: [{lines, follow}]`. The arrow's tooltip shows the first line; a click lists all lines and links in the panel instead of opening the explorer. The Axelar node stays terminal.
7. **Not saved.** Investigation files keep their format (2): rows are saved without `axelar`; opening a file draws the graph without Axelar lines, and the panel shows them again when the address's transfers are listed.

## Risks

- *Look up this page* on rhnu1 (200 payouts on a page) is up to 600 Axelarscan requests: the button names the count and the time before it starts, and the page caps it at 50 rows per press.
- A wrong `follow` address would send the analyst to the wrong place: only addresses `valid_on` the named chain are linked, and Axelarscan-named senders keep the source "named by Axelarscan (Axelar's indexer)" in the link's title.
