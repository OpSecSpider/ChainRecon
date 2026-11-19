# Design

## Context

Bitcoin history comes from mempool.space (Esplora) in `fetchers/bitcoin.py`. `raw_txs` returns full transactions (`vin[].prevout.{scriptpubkey_address,scriptpubkey_type,value}`, `vin[].is_coinbase`, `vout[].{scriptpubkey_address,scriptpubkey_type,value}`, `status.block_height`). `transfers` turns each into directional rows, splitting value in proportion over inputs and outputs; `chains.transfers` stores them in `store.sqlite` (columns include `kind`), and `chains.flows`, `analysis`, `assess`, `funder`, `drain`, `gascluster` already skip rows that have a `kind` (TON plumbing and notes). `trace._expand`/`build_graph` walk `chains.flows`. `bitcoin.cluster` is common-input ownership over `raw_txs`. `heuristics.py` marks heuristic results (`kind = "heuristic"`, `method`) and keeps them out of labels (address-labels "Attributions and heuristics stay apart").

Sources reviewed for this change (2026-11-19):

- Stütz et al., "Adoption and Actual Privacy of Decentralized CoinJoin Implementations in Bitcoin" (arXiv 2109.10229): Wasabi and Samourai detection with >99% accuracy; uses Dumplings-style rules.
- Schnoering & Vazirgiannis (arXiv 2311.12491): CoinJoin detection and its pitfalls; reference for the generic rule.
- Dumplings scanner (`nopara73/Dumplings`, `Scanning/Scanner.cs`): the rules below. **No licence file** — the rules are described in our own words and re-implemented, no code is copied.
- crocs-muni/coinjoin-analysis (PETS 2026, **MIT**): `data/wasabi1/false_cjtxs.json`, `data/wasabi2/false_cjtxs.json`, `data/whirlpool/false_cjtxs.json` (empty) — transaction ids that Dumplings misdetected. Used as test data (ids only).
- blocksecteam/bitcoinmixing (no licence): Wasabi transactions used only as an optional local benchmark, never committed.

## Goals / Non-Goals

Goals: recognise CoinJoin rounds on Bitcoin with published rules; stop trace and clustering from treating round participants as counterparties or co-owners; say clearly, as a heuristic, that the trail is obscured.

Non-goals: de-anonymising CoinJoins (amount or timing linking through the round), post-mix/TX0 tagging, custodial mixers (4.14), Tornado Cash (4.13), Litecoin/Dogecoin, labelling coordinators.

## Decisions

### 1. Rules (one pure function over an Esplora transaction)

`coinjoin.detect(tx) -> dict | None` returns `{"protocol", "confidence", "denomination" (sats or None), "equal_outputs", "inputs", "outputs"}`. Checked in this order, first match wins:

Common precondition: no coinbase input; some output value appears more than once.

- **wasabi2** (`high`): block height ≥ first Wasabi 2 round; every input P2WPKH or P2TR; ≥ 50 inputs; > 80% of outputs are standard denominations: within 5,000 sats … 1,343.75 BTC, values that are powers of 2, powers of 3, 2·3ⁱ, or 1/2/5·10ⁱ sats.
- **wasabi1** (`high`): block height in the Wasabi 1 range; all inputs and outputs P2WPKH; the most frequent output value appears ≥ 10 times and is within the base-denomination precision of ~0.1 BTC; inputs ≥ that count; ≥ 2 outputs with a unique value. Rounds before the coordinator stopped using a fixed address: an output pays a known coordinator script and some value appears more than twice.
- **whirlpool** (`high`): all P2WPKH; 5 ≤ inputs = outputs ≤ 10; all outputs equal and equal to a pool size; at least one input exactly the pool size; every other input in [pool, pool + 0.0011 BTC].
- **equal-output** (`medium`, JoinMarket and others): exactly one group of equal outputs with ≥ 3 members (Dumplings uses ≥ 2; we raise it to 3 because two-equal-output payments are common and JoinMarket rounds almost always have ≥ 3 parties); count of other outputs ≤ group size; distinct input scripts and distinct output scripts ≥ group size; largest input ≤ equal value + largest other output − 0.0001 BTC (no single input could have paid it alone).

Constants that implementation must pin from a primary source and cite in the module docstring, not from memory: first Wasabi 1 / Wasabi 2 / no-coordinator-address block heights, Wasabi 1 base denomination and precision, the Wasabi 1 coordinator scripts, the Whirlpool pool sizes (commonly 0.001 / 0.01 / 0.05 / 0.5 BTC). Where a constant cannot be confirmed, the rule is left out rather than guessed and the gap recorded here.

Alternatives: an ML classifier (Schnoering) — rejected, needs training data and is opaque; Dumplings' "other" rule with groups of 2 — rejected, see above.

### 2. Where detection happens: in `bitcoin.transfers`

Each transaction is checked once while building rows; rows from a CoinJoin get `kind = "coinjoin"`, `coinjoin` = protocol and `confidence`. Because every consumer of counterparties already ignores rows with a `kind`, the semantic change ("not a payment") reaches `flows`, `analysis`, `assess`, `funder`, `drain` with no change to them. Rows keep their values, so exports and `verify` reconcile unchanged.

Esplora gives script types; BlockCypher (Dogecoin) does not, and Dogecoin/Litecoin are not checked (`chain == "btc"` only).

Alternative: detect in `trace` only — rejected, `profile`/`assess`/`funder` would still list round participants.

Implemented (task 2.1): rows also carry `denomination` (sats, None for Wasabi 2) so the trace step can name the pool offline. ChainRecon has no per-transfer CSV/JSON export today; "transfer exports" in the spec are the rows `chains.transfers` returns (and `/api` views built on them), which keep `kind = "coinjoin"`; the graph exports get the CoinJoin node in task 3.1.

### 3. Store

`transfers` gains columns `coinjoin TEXT` and `confidence TEXT` (`kind` exists). A `user_version` step deletes `chain='btc'` rows and their `fetched` entries so history is read again with marks — the same pattern as the TON upgrades. Cost: one refetch per Bitcoin address on next use; offline mode shows no stored Bitcoin history until then (said in `ЛОКАЛЬНІ-ЗМІНИ.md`).

Implemented (task 2.2): `user_version` 8; a third column `denomination INTEGER` (sats) beside `coinjoin`/`confidence`, see decision 2. The two store queries that span a case, `sources_of` and `path_exists`, read SQL directly and so did not see `kind`; they now skip rows with a `kind` like every other counterparty view (this also leaves TON plumbing/notes out of them, which is the existing meaning of `kind`).

### 4. Trace and graph

In `_expand`/`_walk`, for `btc`, CoinJoin rows of the address in the traced direction are grouped by protocol (value, tx count, denomination, txids). The tree gets one terminal line per protocol; the graph a synthetic node `coinjoin:<protocol>:<address>` with `type = "coinjoin"`, `terminal = True`, `protocol`, `confidence`, and an edge with value/tx. Findings get `heuristics.mark({...}, "coinjoin")` with `protocol`, `confidence`, `txids`, `value_reached`, `usd_reached`, risk 0. Reading these rows needs the address's transfers, which `flows` already loaded (same store read; no extra request).

### 5. Clustering

`bitcoin.cluster` skips transactions where `coinjoin.detect` matches and returns the skipped count; `cli cluster` and `render.cluster_table` print it. For `ltc`/`doge` the CLI prints that CoinJoins are not detected there.

### 6. Heuristic, not label

`heuristics.METHODS["coinjoin"]` = "equal outputs and many unrelated inputs in one transaction mean a CoinJoin round, so the funds' path through it cannot be followed". Confidence is shown next to it. Nothing writes to the label database; coordinator scripts stay internal constants and are never shown as labels. Risk 0: mixing is a privacy practice, and risk from mixers stays with labelled custodial mixers (4.14) and the risk engine (4.8).

Implemented (task 3.3): Markdown lists CoinJoin findings in "Key findings" (the table row plus a line per finding with the description and transaction links); the HTML case file, which shows the off-ramp heuristic in "Act now", gets its own section "Where the trail is obscured" right after it; JSON carries the finding fields. `investigate` dedupes findings per address and protocol and its guidance headline names the round as a heuristic. Writing the checks found counterparty views that read rows without looking at `kind`, which decision 2 assumed did: the case file's top counterparties, `profile` (CLI table and `/api/profile` count), `assess` inflow/outflow signals, `offramp`, and `poisoning` (a round's tiny shares looked like a dust campaign, +40 risk). They now skip CoinJoin rows (report/profile counterparties skip every `kind`, as `flows` does; the others skip `coinjoin` only, so TON notes still count as bait).

### 7. Test data

Selftest uses synthetic transactions for each rule and boundary (4 vs 5 inputs, 2 vs 3 equal outputs, coinbase, Taproot inputs) plus real ones frozen under `tools/fixtures/coinjoin/*.json` (Esplora shape): at least one round per protocol and a sample of ids from crocs-muni `false_cjtxs.json`. `tools/refresh_coinjoin_fixtures.py` fetches given txids from mempool.space by hand; tests never touch the network. Sends to mempool.space: transaction ids only (the host is already used for Bitcoin).

### 8. Known false positives: crocs-muni exclusion list (owner decision 2026-11-19)

Task 1.2 showed the published single-transaction rules match the look-alikes crocs-muni lists as misdetected: in a random sample of 20 from each list, 20/20 Wasabi 1 and 3/20 Wasabi 2 false positives matched the same protocol (Wasabi 1 copies at heights 738k–787k with ten ~0.1 BTC outputs; Wasabi 2 look-alikes with many inputs and five equal outputs). The owner chose an exclusion list over changing the rules or the spec: `src/chainrecon/coinjoin_false.json` carries every id from crocs-muni `data/<protocol>/false_cjtxs.json` and `data/wasabi1/false_cjtxs__ww1_other_2018.json` (MIT, commit 24a0cdf, `joinmarket` → `equal-output`), shortened to the first 16 hex digits (~100 KB; 854 Wasabi 1, 4,710 Wasabi 2, none for Whirlpool or JoinMarket). `detect` skips a protocol's rule for a transaction listed against that protocol and goes on to the next rule. `tools/refresh_coinjoin_fixtures.py --false-lists <commit>` rebuilds the file by hand. Unlisted look-alikes still match; the confidence stays as in decision 1.

Alternatives: lower Wasabi 1 (no-coordinator-address) to `medium` — not chosen for now; drop the requirement for zero listed false positives — rejected by the owner.

False negatives seen while choosing fixtures (kept as they are, per the published rules): Whirlpool round `7e0814e8…` (0.01 pool, 8×8) has a P2WSH output, so the segwit-only condition rejects it; JoinMarket transaction `1e513e33…` fails the "no single input could pay it" bound by 6,800 sats because the taker's input also pays the fee. Real Whirlpool rounds in the fixtures are 8×8 (the coordinator raised round size in 2023), within the 5–10 rule.

## Risks / Trade-offs

- False negatives (new Wasabi 2 coordinators with < 50 inputs, Whirlpool forks with other pool sizes): the trail continues as today — no worse than now. Recorded in the description so investigators know.
- False positives on the generic rule (batch payouts with equal amounts): `medium` confidence and trace stops with an explicit note; the investigator can still read the transaction. Clustering loses links only through that transaction.
- Store refetch on upgrade costs requests for big Bitcoin histories once.

Constants pinned in task 1.1 (2026-11-19) from Dumplings `Constants.cs` (commit fcf00a0) and `Scanner.cs` (0addd31), each start height cited there to the project's announcement; all confirmed, none left out: first Wasabi 1 block 530500, no-coordinator-address block 610000, two Wasabi 1 coordinator addresses, base denomination 0.1 BTC ± 0.02 BTC; first Wasabi 2 block 741213; first Whirlpool block 570000, pools 0.001/0.01/0.05/0.5 BTC. Two details read from `Scanner.cs` that the wording above left out and that the implementation keeps: a Wasabi 2 round has its inputs and its outputs sorted by value, descending; Whirlpool also requires the round mined at or after block 570000. A missing `block_height` (unconfirmed) counts as newer than every start height.

## Open Questions

- Exact constants in decision 1 — answered in task 1.1, see above.
- Whether to follow Whirlpool post-mix outputs one hop as "probably the same owner's remix" — out of scope; not a deterministic rule.
