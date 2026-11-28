# HANDOFF — keep-token-names

Branch `feat/token-names` off main a2a1da1. Proposal approved by the owner 2026-11-27 ("Так, починай").

## Done

- 1.1 table `token_meta`, store version 15 (selftest 191); sections 185–186 accept versions after 14.
- 1.2 `store.save` writes names and flags per contract (selftest 192).
- 1.3 `store.load` left-joins `token_meta` (selftest 193; lookup by primary key).
- 2.1 same verdict on every read path (selftest 194).
- 2.2 untrusted text (selftest 195). Spec, design and task wording corrected: no command or page prints a token name; it reaches output only inside a junk reason, which quotes only what its patterns matched. The earlier "web token list" scenario described a page that does not exist.
- 3.1 live, below.

selftest after 2.2: 1675 passed, 0 failed.

## 3.1 Live on the owner's store (2026-11-27)

Backup first: `~/.chainrecon/transfers.sqlite.before-token-names` (326,877,184 bytes, `sqlite3 .backup`). Delete it after the merge, once the owner agrees.

| | before | after |
|---|---|---|
| store version | 14 | 15 |
| `transfers` rows | 2,684 | 2,687 (3 new rows from the re-read) |
| token rows / contracts (eth) | 1,997 / 789 | 2,000 / 792 |
| `token_meta` rows (with a name) | — | 792 (792); no flags (Ethereum only) |
| token rows with a name on load | 0 | 2,000 |
| file size | 326,877,184 | 327,000,064 (+120 KB) |

Address: `0xd8da6bf26964af9d7eed9e03e53415d37aa96045`, all-token record `*`.

1. `--offline tokens` right after the upgrade: upgrade ran, nothing deleted, the `*` record stale with `newest_block` NULL (oldest block 25,094,671 kept); judged by symbol as before → **7** junk tokens hidden.
2. Online `tokens` (key via `zsh -ic`): read from the top, 2 pages, record now 25,094,694–26,507,262, not cut; 792 contracts named → **17** junk tokens hidden.
3. `--offline tokens --all` afterwards: the same 17, reasons from stored names, e.g. "link in its name (YFIBALANCER.FINANCE) — known phishing domain (MetaMask eth-phishing-detect)", "link in its name (gas711.com)", "link in its name (ethstonks.fun)"; 3 "counterfeit ETH" as before.

`token_holdings` offline over 2,000 rows: 0.16 s (verdicts included).

## Found, not in scope

- **`--offline tokens` makes network requests.** The command took 75–77 s both offline and online. Profile: `render.holdings_table` → `prices.token_price` makes 752 HTTP requests (DefiLlama by contract) even under `--offline`. This predates this change (prices are not touched here); proposed as its own change.
- "link in its name (www.)" for the token whose symbol is `www.softcrypt.com`: the link pattern stops at `www.` and the reason does not show the domain (the phishing lists still see the whole text). Pre-existing, small; worth a line in a later spam.py change.

- 3.2 docs: README "Caching & rate limits", architecture.md (version 15, `token_meta`), ЛОКАЛЬНІ-ЗМІНИ.md.
- 3.3 full checks 2026-11-27: selftest 1675 passed, 0 failed; `openspec validate keep-token-names --strict` valid; `openspec validate --specs --strict` 22/22.

## Next

All tasks done. Archive (new spec `token-names`, Purpose by hand) and merge `feat/token-names` into `main` on the owner's word; then the backup `transfers.sqlite.before-token-names` can be deleted (ask).
