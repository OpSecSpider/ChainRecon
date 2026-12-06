# Proposal

## Why

Roadmap item 4.19: Chainabuse (TRM Labs) collects victim reports about scam addresses and domains — category, losses, report date, whether the reporter is a trusted contributor. None of ChainRecon's label sources has these: they say who runs an address, not who reported being robbed by it. For a fresh scam address that no list knows yet, a Chainabuse report is often the only public trace.

The owner created a key on 2026-12-05 (`CHAINABUSE_KEY` in the shell profile). Facts read the same day (docs.chainabuse.com → chainabuse.readme.io, and the Terms of Use PDF linked from chainabuse.com):

- API: `GET https://api.chainabuse.com/v0/reports?address=…` (or `domain=…`), HTTP Basic with the key as user name and an empty password. Up to 50 reports a call (`perPage` ≤ 50, `page`), answer `{reports: [...], count}`. A report has `id`, `createdAt`, `scamCategory`, `trusted` (reported by a contributor registered as trusted), `checked`, `addresses[{address, chain, domain}]`, `losses[{amount, asset}]`, `description`. Errors 400/403 with `{reason}`.
- **Quota of a standard (free) key: 10 calls a month** (one call = up to 50 reports). Partner keys: 5,000 calls an hour, by request.
- Chains in the API's `chain` filter: BTC, ETH, TRON, SOL, POLYGON, BINANCE, HBAR, CARDANO, LITECOIN, AVALANCHE, MULTIVERSX, ARBITRUM, ALGORAND, BASE, TON.
- Terms of Use: content is licensed "solely for your personal, non-commercial use", without the right to sublicense. The API is marked "Proprietary API".

So Chainabuse cannot be imported like the open lists, and cannot be asked automatically during a trace: ten calls a month would be gone in one run. It fits an explicit, per-address check whose answer is kept on the user's machine.

## What Changes

- **New command `chainrecon chainabuse ADDRESS`** (and `--domain DOMAIN`): one call to the reports endpoint by address only, without a chain filter (an EVM address is the same on every chain; each report names its own chain). Shows count, categories, trusted/checked counts, reported losses in USD where given, first and last report date, and links to each report on chainabuse.com. `--json` for scripts.
- **Answers are kept locally**, in `~/.chainrecon/chainabuse.sqlite`, with the time asked. A later check of the same address reads the stored answer without a call; `--refresh` asks again. Analyses (`trace`, `profile`, `report`, the web UI) show a stored answer but **never call Chainabuse themselves** — the "Lookups do not use the network" rule holds.
- **Monthly budget kept locally.** Each call is counted in the same file; at the limit (default 10 a calendar month, UTC; `CHAINRECON_CHAINABUSE_MONTHLY` for a partner key) the command stops before the request and says when the month resets. The remaining count is shown after every call and in the web UI.
- **More than 50 reports**: the first 50 (newest first) are kept, the answer says "50 of N", and `--all` spends further calls only when asked.
- **What a report changes.** A stored Chainabuse answer is shown as its own fact ("Reported to Chainabuse: 3 reports — phishing ×2, rug pull; 1 by a trusted contributor"), next to the address's label, never replacing a stronger label. An address with at least one report from a trusted contributor and no other label gets a `community` label of type scam with Chainabuse as the source (strength 1, risk category scam); reports without a trusted contributor are shown and kept but set no risk. Disputes and `labels hide` work as for other imported labels.
- **Web UI**: the Overview card shows the stored answer for the address, or a button "Check Chainabuse (N of 10 left this month)" that calls `/api/chainabuse` (POST, so a page reload never spends a call).
- **Terms respected**: reports stay in the user's own `~/.chainrecon`; nothing goes into `labels/known.json`, the repository, label updates or graph exports. A case file lists the report count, categories and links to chainabuse.com, not the report texts.

Not in scope: contributing reports (`POST /v0/reports/batch`); automatic checks during traces; the deprecated sanctions endpoint (OFAC lists are already imported); bulk import.

**Network:** adds api.chainabuse.com, contacted only by `chainrecon chainabuse` and the web UI's check button, only with `CHAINABUSE_KEY`. It receives the address or domain asked about and the key. **Key:** `CHAINABUSE_KEY`, optional, a secret in `config.SECRET_VARS`. **Files:** new `~/.chainrecon/chainabuse.sqlite`. **Caps:** the local monthly budget above; at most one request a second.

## Capabilities

### New Capabilities
- `chainabuse-reports`: on-demand Chainabuse lookups, local storage, monthly budget, how reports show and when they become a label.

### Modified Capabilities
- `network-access`: new requirement "Chainabuse only on request"; "API keys go only to their own service" gains `CHAINABUSE_KEY`.

## Impact

- Code: new `labels/chainabuse.py`; `config.py` (key, budget var, `SECRET_VARS`); `cli.py` (`chainabuse` command); `labels` lookup (stored trusted reports as a `community` label); `webapp.py` (`/api/chainabuse`, profile field); `web/index.html` (Overview section); case file; `selftest.py`.
- Docs: README (key table, section on Chainabuse, terms note), `openspec/docs/architecture.md`, `openspec/docs/security.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`.
