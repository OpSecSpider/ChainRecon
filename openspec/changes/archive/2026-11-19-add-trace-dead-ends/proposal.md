# Proposal

## Why

When Bitcoin funds go into a Lightning channel or into a BTC→Monero atomic swap, `trace` shows the channel or swap address as an ordinary unknown wallet and, where it was spent, follows the money on to the channel peer or the swap's market maker as if they had received the victim's funds. In both cases the on-chain trail really ends: Lightning payments happen off-chain, and in an atomic swap the owner leaves with Monero while the BTC goes to a stranger. Phase-4 item 4.17 of add-open-attribution-sources asks the trace to mark these dead ends instead of showing them as unknown.

## What Changes

- Bitcoin addresses are checked for two dead ends, each a `heuristic` with a method and a confidence:
  - `lightning-channel`: a P2WSH output whose spending witness script is the BOLT 3 funding script (`2 <key1> <key2> 2 OP_CHECKMULTISIG`, keys sorted) — confidence `high` when the spend is a commitment transaction (BOLT 3 locktime/sequence markers) or when mempool.space's Lightning index lists the output as a public channel, `medium` for a cooperative close; an unspent P2WSH output counts only when the index lists it.
  - `xmr-atomic-swap`: a P2WSH output whose spending witness script is the COMIT / eigenwallet (UnstoppableSwap) lock script (`<A> OP_CHECKSIGVERIFY <B> OP_CHECKSIG`) — confidence `medium`.
- Transfer rows of such an address carry the dead-end method and confidence; they stay ordinary transfers otherwise (balances, counterparties and exports unchanged), and the store keeps the marks for `--offline`.
- `trace` (tree) and `/api/trace` (graph): when the trail reaches such an address (direction `out`: the funds went in; direction `in`: the funds came out), the tree shows e.g. "↳ Lightning channel (confidence high) — payments inside the channel are off-chain; trail ends here [heuristic: lightning-channel]" and the graph a terminal node; the address is not followed further. Findings get a `kind = "heuristic"` entry with method, confidence, the funding and closing transaction ids, and risk 0.
- Case files (`report`, `investigate`, `/api/report`) list these findings with method and confidence as other heuristics; no address gets a label or risk points from them.
- Rows stored before this change have no dead-end marks: the store re-reads Bitcoin history once on upgrade (as for CoinJoin).

Affected: CLI `trace`, `investigate`, `report`, graph export; web routes `/api/trace`, `/api/report`; output files: case files (MD/HTML/JSON), graph exports (PNG/SVG node kind). No new network host: the Lightning lookup uses mempool.space (`/api/v1/lightning/channels/txids`), already the Bitcoin host, and sends only transaction ids of unspent P2WSH outputs the trace reaches. No API key, no new dependency. No new file under `~/.chainrecon`; the existing `store.sqlite` gains one table (`deadends`, per address) and one Bitcoin refetch.

Only Bitcoin is checked. Out of scope, stated in design.md: Taproot Lightning channels and unannounced unspent channels (not visible on-chain), Litecoin MWEB peg-ins, swaps to Monero through instant-exchange services (their deposit addresses are not labelled; labelled exchanges already end the trail).

## Capabilities

### New Capabilities
- `trace-dead-ends`: which Bitcoin addresses ChainRecon recognises as the end of an on-chain trail (Lightning channel, Monero atomic swap), how it marks them in transfers, traces and case files, and that the result is a heuristic, never a label or a risk score.

### Modified Capabilities
None. The address-labels requirement "Attributions and heuristics stay apart" already covers keeping these results out of labels.

## Impact

- Code: new `src/chainrecon/deadend.py`; `fetchers/bitcoin.py` (`transfers`, Lightning lookup), `store.py` (`deadends` table, upgrade), `heuristics.py` (methods `lightning-channel`, `xmr-atomic-swap`), `trace.py`, `render.py`, `report.py`, `export.py`, web graph rendering; `selftest.py`.
- Data: offline fixtures under `tools/fixtures/deadend/` and a dev tool `tools/refresh_deadend_fixtures.py` (reads mempool.space, run by hand, not by tests).
- Docs: `openspec/docs/architecture.md` (Bitcoin tracing, heuristics), `openspec/docs/security.md` (new mempool.space path), `ЛОКАЛЬНІ-ЗМІНИ.md`.
