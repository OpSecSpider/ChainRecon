# HANDOFF — add-scamsniffer-domains

Branch `feat/scamsniffer-domains` off main c08993c. One commit per step; find them by message ("add-scamsniffer-domains …").

## State

- All tasks done. 1.1–1.3, 2.1, 2.2 in one commit (the code is one module; the split would not build on its own); 2.3, 3.1, 3.2, 3.3 one commit each.
- 3.3: selftest 1646/0 (offline; sections 31 extended, 173–176 wording updated, 187–190 new); `openspec validate add-scamsniffer-domains --strict` valid; `openspec validate --specs --strict` 22/22.

## Upstream checked (task 1.1)

- `scamsniffer/scam-database`, last commit to `blacklist/domains.json` ec4a013b90 at 2026-11-27T05:30:05Z ("update 2026-11-27").
- LICENSE: GNU GPL v3 (29 June 2007). README: "Is this list free to use? Yes, under GPL-3.0"; public list published with a 7-day delay; wrong entries via an issue titled `[Legitimate Site Blocked] <domain>`; the JSON is generated, pull requests are overwritten; `address.json` and `combined.json` are no longer updated (last update February 2024).
- ChainRecon downloads the file on the user's machine and never ships it (as for `address.json`).

## Live run on the owner's machine (task 3.1, 2026-11-27)

Backup before the run: `~/.chainrecon/bulk_labels.sqlite.before-scamsniffer-domains` (214,331,392 bytes). Delete it once the owner is satisfied.

`chainrecon update-labels` (1 min 3 s in all):

- `✓ MetaMask eth-phishing-detect — phishing domains: 120762 blocked domains` (1,964 pages)
- `✓ ScamSniffer — phishing domains: 363131 blocked domains` (licence GPL-3.0; public list lags by 7 days; skipped 1 entry that is not a domain — `pqwnsa.top:448`)
- `✓ ScamSniffer — phishing and drainer addresses (EVM): 2530 addresses` with the note "not updated upstream since February 2024 (ScamSniffer now publishes domains only)"

Labels database: 214,331,392 → 237,568,000 bytes (+23.2 MB, the MetaMask refresh included). Hosts on both blocklists: 10,366.

`chainrecon domain check` answers:

| Input | Answer |
|---|---|
| `proposal-octra.info` | known phishing domain (ScamSniffer, downloaded 2026-11-27) |
| `0gfoundation.app` | known phishing domain (MetaMask eth-phishing-detect, downloaded 2026-11-27; ScamSniffer, downloaded 2026-11-27) |
| `https://login.0gfoundation.app/claim` | the same, "matched 0gfoundation.app" for each list |
| `metamask.com`, `opensea.app`, `imtoken.metamask.tools` | listed as phishing by ScamSniffer …; allowlisted by MetaMask eth-phishing-detect — check the site yourself |
| `opensea.io` | not flagged: allowlisted by MetaMask eth-phishing-detect |
| `оpensea.io` (Cyrillic о) | looks like opensea.io: written with look-alike letters |
| `example-unknown.xyz`, `pages.dev` | not on the lists (… ScamSniffer's public list lags by 7 days) |

`labels why 0x000000002651a7206f8d7a23fe4410edf16dbec3` (a ScamSniffer address): source line ends "blacklist/address.json; not updated upstream since February 2024".

## Lookup cost (task 1.2)

- `chainrecon domain check` with two inputs: 0.27 s wall, 59 MB peak RSS; importing the CLI alone: 0.17 s, 50 MB. So lookups add about 0.1 s and 9 MB.
- The old way (every blocked host of both lists in a Python set): 471,563 hosts, 0.2 s to load and about 50 MB more, paid at the first token check of every command.

## Notes

- `phishing_sources.version` for ScamSniffer is empty: the raw file carries no date or commit, and asking the GitHub API would be one more host.
- Next: archive (`phishing-domains` Purpose by hand: two lists) and merge on the owner's word.
- Still paused: `feat/blockscout-fallback` until `BLOCKSCOUT_API_KEY` is in `~/.zshrc`.
