# Design

## Context

- `freeze.py` reads the issuers' own contracts live (`isBlackListed` / `isBlacklisted` and `balanceOf` on Ethereum and Tron, token-account state on Solana). `report.collect` and `investigate` call it for the subject only (not for exchange wallets); `assess` turns a live freeze into the signal "frozen by issuer" with weight 40. Offline or on a node error it returns entries with `error` and no reading.
- `labels._wa_rows` skips wallet-attribution rows with category `frozen` (counted: "skipped N stablecoin freezes"), and before that skips whole rows citing a directly imported source (`WA_DIRECT`) or, without `--etherscan-derived`, `etherscan-labels`. `_tagpack_rows` skips GraphSense `black_list` tags. Background: archived change `2026-11-19-add-open-attribution-sources`, design.md decisions 4, 6, 10, 12, 14.
- wallet-attribution's blacklist data (README, checked 2026-11-19): its `fetch_onchain.py` replays every `AddedBlackList`/`RemovedBlackList` (USDT on Ethereum and Tron) and `Blacklisted`/`UnBlacklisted` (USDC on Ethereum) event, so the set is the *current* one; cross-checked against live contract state. The rows carry no freeze date; `last_updated` is the aggregator's build date.
- Live numbers (`data/_all.csv.gz` built 2026-10-01, downloaded 2026-11-19): rows whose `+`-joined `source` contains `tether-blacklist` or `circle-blacklist` — Tether on Tron 7,707, Tether on Ethereum 2,788, Circle on Ethereum 650; 11,145 (address, network, issuer) facts. 10,573 of these rows have category `frozen`; the rest are merged with a sanctions, hack or scam row of another source (e.g. `ofac-sdn+graphsense+tether-blacklist`, category `sanctioned`), so today the freeze is lost twice: as `frozen`, and inside rows skipped for `WA_DIRECT`. One stray `polygon` row.
- After task 1.2, `labels._wa_rows` on that snapshot (parsed locally 2026-11-19, ~2 s; `update-labels` was not run against the owner's database): 5,574 labelled addresses (without `--etherscan-derived`), 11,145 freeze facts — 10,495 Tether, 650 Circle; no blacklist entry on an unsupported chain or invalid.

## Goals / Non-Goals

**Goals:**
- Keep every current issuer-blacklist fact wallet-attribution carries, whatever the row's category or other sources.
- Show stored facts wherever case files and `labels why` show label provenance; fall back to them when the live check cannot run.
- Make "frozen" carry no risk anywhere (owner's decision, 2026-11-19).

**Non-Goals:**
- Freeze dates from contract events (would need log queries per address — a host and paging problem; see Open Questions).
- Live checks for addresses other than the subject (one RPC call per issuer per address; traces have hundreds).
- Bridged USDT/USDC on other chains (the issuer cannot freeze them the same way — as `freeze.py` already says).
- A separate blacklist importer from the contracts; wallet-attribution already does it.

## Decisions

1. **Source: wallet-attribution's `tether-blacklist` / `circle-blacklist` source parts, read before every skip.** A freeze fact is taken from any row whose `source` parts include them, before the `WA_DIRECT`, Etherscan and category checks, because those skips are about the *label* in the row; the freeze part was rebuilt from the contracts by the aggregator, not copied from Etherscan or GraphSense. The row itself is then handled as today (a `frozen`-category row still makes no label). Issuer from the part (`tether-blacklist` → Tether/USDT, `circle-blacklist` → Circle/USDC); chain from `network` through the same map as labels, kept only where `freeze.SUPPORTED` and the issuer's token exist (`assets.tokens_for(chain)`): Tether on eth/tron, Circle on eth. Others (the polygon row) are counted and skipped. Addresses are validated like labels. *Alternative*: only `category == frozen` rows — loses ~570 facts on sanctioned/hacked addresses, exactly the ones an investigator cares about.
2. **GraphSense `black_list` stays skipped.** Its tags are a past snapshot with no unfreezes applied; storing them would contradict "only current blacklists" (same reasoning as decision 12 for sanctions). Its note says "skipped N stablecoin-blacklist tags (historical; current blacklists come from wallet-attribution)".
3. **Storage: table `freezes (key, chain, issuer, token, dataset, as_of, imported_at, upstream)`, primary key `(key, chain, issuer, dataset)`, in `bulk_labels.sqlite`.** Written by `bulk.replace_dataset(meta, rows, freezes=…)` inside the same transaction that replaces the dataset's labels, so a failed download keeps both, and a successful one drops unfrozen addresses. `drop_dataset` deletes them too. `_create`/`_upgrade` add the table to older databases. `as_of` is wallet-attribution's `last_updated` (snapshot), `imported_at` the download date; `upstream` "tether-blacklist (contract events, via wallet-attribution)". *Alternative*: a column on `imported` — no: a freeze exists for addresses that have no label row (the `frozen` rows), and facts are per issuer.
4. **Lookup: `bulk.freezes(address, include_hidden=False)`** returns the facts, honouring the hide list per dataset (decision 14: hidden rows give no notes); with `include_hidden` each fact carries `hidden`. `freeze.stored(address, chain)` filters to the chain; `freeze.describe_stored(f)` gives the one wording: "blacklisted by Tether (USDT on Tron) per wallet-attribution, snapshot 2026-10-01 (downloaded 2026-11-19); not checked live". Text goes through `untrusted` like every imported field.
5. **Combining with the live check (`freeze.combine(live, stored)`)**: per issuer — live reading present → it is the state; a stored fact that says otherwise becomes `history` ("listed as blacklisted by Circle per …, snapshot …"); live `error` or no live check → the stored fact with the error as the reason ("not checked live: working offline"). `report.collect` and `investigate` use it for the subject; for other addresses the stored facts alone. Exchange wallets keep skipping the live check, but stored facts are still listed (spec: frozen exchange wallet keeps its label, fact beside it).
6. **No risk: `assess` weight 40 → 0** for "frozen by issuer", text unchanged; stored facts never become a signal with weight. `labels.attribution()`/`lookup()` ignore the table. Decided by the owner 2026-11-19, following decision 10.
7. **Output**: `audit.evidence()["freezes"]` (printed by `labels why`, hidden ones marked "hidden on this machine"); `audit.provenance()` gains `freezes`, so `report.collect` gets them for every address in `label_evidence`, and also adds an address that has only a freeze fact (like sanctions notes). Markdown/HTML case files get "Stablecoin blacklists" after "Sanctions claims not on the current list"; JSON carries `freezes` per address. Evidence packs are unchanged in this change (they target an exchange, not the issuer).
8. **Update report**: `_wa_rows` returns the facts with the rows; the note replaces "skipped N stablecoin freezes" with "kept N Tether and M Circle blacklist entries as facts (not labels)" plus skipped ones on unsupported chains.

## Risks / Trade-offs

- [Snapshot is weeks old: an address unfrozen since shows as blacklisted] → wording always says "snapshot <date>; not checked live", and the subject's live check overrides it.
- [Scores of frozen addresses drop by 40] → intended (owner's decision); recorded in ЛОКАЛЬНІ-ЗМІНИ.md so old and new case files are not compared blindly.
- [wallet-attribution stops publishing the blacklist parts or renames them] → `update-labels` then reports 0 kept; selftest pins the part names; the previous facts are replaced (a successful download is the truth), as for labels.
- [Merged rows lose which network a part applied to] → wallet-attribution merges per `(address, network)`, so the network is the row's own; no cross-network guessing.

## Migration Plan

`_upgrade()` creates the table on open; it stays empty until the next `update-labels`. Rollback: the table is ignored by older code.

## Open Questions

- Freeze dates: Tether's `AddedBlackList` logs via Etherscan/TronGrid would date each freeze, at one paged query per issuer per chain; deferred to a later change if investigators ask for dates.
