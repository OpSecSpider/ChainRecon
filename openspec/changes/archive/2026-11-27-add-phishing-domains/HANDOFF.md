# HANDOFF — add-phishing-domains

Branch `feat/phishing-domains` off main 515fc5b. Find commits by message ("add-phishing-domains N.N").

## 1.1 Research (2026-11-27)

**Source.** `https://raw.githubusercontent.com/MetaMask/eth-phishing-detect/main/src/config.json`, last commit to the file 4e0f290225 (2026-11-26 16:07 UTC; three commits within four minutes that hour). 3,583,771 bytes. Keys: `version` 2, `tolerance` 1, `fuzzylist` 8, `whitelist` 59, `blacklist` 120,952. No duplicates, no entry on both lists, all lower case, no non-strings.

Blacklist shapes: 1,843 entries with a path (1,842 `sites.google.com/view/…`, 1 `storage.googleapis.com/…`); 1,950 with `_` in a label (e.g. `coinbase_1_login.godaddysites.com`); 372 punycode; 36 IPv4; 29 start with `www.`; 49,552 with three or more labels; longest host label 63. Whitelist has `localhost` (no dot). Top TLDs: com 31,554, dev 21,532, app 11,504, xyz 8,346, io 3,903.

**Licence.** `LICENSE` at that commit: DBAD 1.2 (February 2021), copyright 2018 kumavis. Use and modify freely; not allowed: copying and renaming, selling unmodified, hidden harmful content, claiming it as one's own (cite the repo). No warranty. → default download with the list named in every verdict and in README (decision 1 unchanged).

**Matching rules.** `eth-phishing-detect/src/detector.ts` extends `@metamask/phishing-controller`'s `PhishingDetector` and calls `check("https://" + hostname)`. Read MetaMask/core `packages/phishing-controller/src/PhishingDetector.ts` (last change 210bfde28c, 2026-08-28) and `utils.ts`:

- hostname from `new URL()` (lower case, punycode), trailing dot dropped, split on `.` and reversed;
- order: path trie (not in this config) → allowlist → per config: blocklist, then fuzzy;
- allow/block match = the entry's reversed parts are a prefix of the host's (host or a parent);
- fuzzy form = parts without the TLD, in normal order (`login.opensea.io` → `login.opensea`), leading `www.` removed; match when `levenshtein(form, target form) <= tolerance`, so distance 0 counts (`opensea.xyz` → look-alike of `opensea.io`);
- all 8 fuzzy targets are allowlisted, so the targets themselves are never flagged;
- legacy config entries with a path are split on dots and never match a hostname.

Design updated: decision 4 step 3 (fuzzy form and distance 0), new decision 4a (path entries matched by ChainRecon), decision 2 list `path`, decision 3 keeps the path. Spec gains two scenarios (another TLD, path entry).

## 1.2–3.2 Code (2026-11-27)

One commit per task ("add-phishing-domains 1.2" … "3.2"). Selftest sections 173–178. Tables `phishing_domains` / `phishing_sources` in `bulk_labels.sqlite`, not a `datasets` row (decision 2). `spam.verdict` checks a blocked domain before the bait-word rule (decision 7 as changed). `find_domains` skips file names and ENS names (`.pdf`, `.json`, `.eth` …) so a case's notes do not list them.

## 4.1 Live check (owner's machine, 2026-11-27)

- `domains.update()` against the real list into `~/.chainrecon/bulk_labels.sqlite`: 0.8 s, 120,951 stored (block 119,109 + 1,842 pages; one page entry differs only by a trailing `/`), 0 skipped; database 205.8 → 214.3 MB.
- `domain check` (0.3 s): `flarefdn-participate.live`, `rbhoodvote-moonshot.xyz`, `https://trezor-hom-suite.pages.dev/start` (random sample) → known phishing domain; `login.metamask.io/x`, `etherscan.io` → allowlisted; `opensea.xyz` → looks like opensea.io; `uniswap.org` → not on the list; `sites.google.com/view/k05vgn38lchkfx/home` → known phishing page.
- `tokens 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045 --all` (first run, 97 s, read from Etherscan): YFIB "YFIBALANCER.FINANCE" → "link in its name (YFIBALANCER.FINANCE) — known phishing domain (MetaMask eth-phishing-detect)"; 15+ other link-bait tokens unlisted.
- **Found, not fixed here:** a second `tokens` run (83 s) served from `transfers.sqlite` lost every reason that came from a token's *name* (CATE "catecoin.shop", YFIB): the `transfers` table stores `symbol` but not `name`. Pre-existing; it hides link bait in the default listing after the first read. Proposed as a separate change.

## Next

4.3 done 2026-11-27: selftest 1522/0 (offline, no keys), validate --strict for the change and 20/20 specs. All tasks done; archive and merge when the owner asks.
