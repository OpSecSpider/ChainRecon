# Design

## Context

Chainabuse's free key allows 10 calls a month and its terms allow personal, non-commercial use only. Every decision below follows from those two facts.

## Decisions

### 1. Explicit lookups only

`labels/chainabuse.py` has `lookup(address=None, domain=None, refresh=False, all_pages=False)` and `stored(address)`. Only `lookup` touches the network; it is called by the `chainabuse` command and by `POST /api/chainabuse`. Everything else (`labels.lookup`, profile, trace, report, case) calls `stored`, which reads SQLite only. No retry of a failed call: a retry would spend the budget twice.

### 2. Query by address, no chain filter

The API's chain list is shorter than ChainRecon's and an EVM address is shared by all EVM chains. One call without `chain` returns every report naming the address; each report's own `addresses[].chain` is shown. Addresses are compared case-insensitively for EVM, exactly for the rest.

### 3. Storage

`chainabuse.sqlite`: `answers(query TEXT PRIMARY KEY, kind TEXT, asked_at INTEGER, count INTEGER, json TEXT)` with the reports as returned (description included, for the user's own reading), and `calls(at INTEGER, status INTEGER)`. Kept until `--refresh` or `chainrecon chainabuse --forget ADDRESS`. A 4xx answer is stored in `calls` (it was spent) but not in `answers`.

### 4. Budget

Before a request: count `calls` in the current UTC calendar month; at `CHAINRECON_CHAINABUSE_MONTHLY` (default 10) stop with "Chainabuse budget for this month is used (10 of 10); it resets on <date>." The server may count differently; an HTTP 429 or a quota `reason` is shown as Chainabuse's own words and the local count is set to the limit for the month.

### 5. Effect on labels and risk

`community` label (strength 1) of type scam only when the address has no label from a stronger source and at least one stored report has `trusted: true`. Its name: "Reported to Chainabuse (trusted): <top category>". Reports without a trusted contributor are a fact, not a label: one person's report is a claim. The fact line is shown in text output, the Overview card and case files. Disputes and `labels hide --dataset chainabuse` use the existing mechanisms.

### 6. What leaves the machine

Nothing from the stored answers goes into `known.json`, label updates, graph exports (Gephi/yEd/CSV) or the repository. A case file (the user's own document for an exchange or police) carries count, categories, dates, losses and report links (`https://www.chainabuse.com/report/<id>`), not descriptions. The README says the reports are for personal, non-commercial use under Chainabuse's terms.

### 7. Web UI

`POST /api/chainabuse {address|domain, refresh}` → the answer plus `left` (calls left this month); `GET /api/profile` gains `chainabuse` (stored answer or null) and `chainabuse_left` (null without a key). The button is shown only with a key. Report descriptions are inserted as text, never HTML.

### 8. Spec conflict with add-blockscout-fallback

Both changes modify "API keys go only to their own service". Whichever is archived second rewrites its MODIFIED block from the then-current spec so neither key is lost.
