# Proposal

## Why

ChainRecon follows funds hop by hop and stops at exchanges, mixers, bridges, CoinJoins and dead ends, but it does not say when the *shape* of the flows looks like layering: one wallet splitting funds over many fresh wallets in a day (fan-out), many wallets sweeping into one (fan-in), a split that is merged back a few hours later into another wallet (scatter-gather), a sweep that is split again (gather-scatter), or funds that come back to where they started (cycle). An analyst sees these only by staring at the graph. The README roadmap and the archived add-bitcoinheist-and-mining-pools proposal deferred IBM AML-Data until ChainRecon has "a fan-in / fan-out / cycle detector"; this change adds that detector. The benchmark tool that tests it against IBM's synthetic data was planned here and moved to a follow-up change on 2026-12-02, because the data needs a manual Kaggle download.

## What Changes

- New module `patterns.py`: one pure function over transfer rows (`from`, `to`, `value`, `symbol`, `timestamp`, `hash`) that finds five shapes with the definitions of Altman et al. (arXiv 2306.16424, sec. 3.2) and fixed thresholds of our own (design decision 2): `fan-out`, `fan-in`, `gather-scatter`, `scatter-gather`, `cycle`. Each result is a heuristic lead with method, centre or members, degree, time span, value, the transactions and a confidence. Rows that are not payments (`coinjoin`, `coinbase`, `dex`, `script`) and rows without a time are left out.
- An address whose shown label is a service (exchange, mixer, bridge, DEX, mining pool, payment processor and the like) is never the centre of a pattern — fanning in and out is its business — and the output says how many were skipped.
- `profile`, `investigate` and `/api/profile`: fan-out, fan-in and gather-scatter of the address itself, from the history they already read.
- `trace` and `/api/trace` (both directions): the same three shapes for every address the trace expands, plus `cycle` and `scatter-gather` over the transfers between drawn addresses; tree lines and findings marked `heuristic: <method>`, a `patterns` list in the graph JSON, node tooltips in the web page and a `patterns` attribute in GraphML, GEXF and CSV exports.
- Step graphs kept with a case: `chainrecon case patterns NAME [--graph N]` and `case export` list the five shapes over the graph's transfers.
- Case files (Markdown, HTML, JSON, PDF) list pattern findings in the place of other heuristic findings.
- No pattern result becomes a label, a label type, risk points or a trace stop; it changes no other output.
- (Moved to a follow-up change.) Benchmark tool `tools/aml_patterns_benchmark.py`: reads an IBM AML-Data transactions file and its patterns file that the owner downloaded by hand, runs the detector and prints, per pattern type, how many of IBM's laundering attempts it finds and how many results fall outside them. Run by hand; the data is not committed and not read by selftest.

Affected: CLI `profile`, `investigate`, `trace`, `report`, `case export`, new `case patterns`; web routes `/api/profile`, `/api/trace`, `/api/report`; output files: case files, graph exports. No new network request or host, no API key, no new dependency, no store change.

## Capabilities

### New Capabilities
- `flow-patterns`: which fan-out, fan-in, gather-scatter, scatter-gather and cycle shapes ChainRecon finds in transfers, where it shows them, and that they are leads, never labels, risk or trace stops.

### Modified Capabilities
None. The address-labels requirement "Attributions and heuristics stay apart" already covers keeping pattern results out of labels; graph exports gain an attribute under the new capability.

## Impact

- Code: new `src/chainrecon/patterns.py`; `heuristics.py` (five methods), `trace.py`, `render.py`, `cli.py` (`profile`, `case patterns`), `investigate.py`, `report.py`, `casefile.py`, `export.py`, `webapp.py`, `web/index.html`; `selftest.py`.
- Tools: none in this change (`tools/aml_patterns_benchmark.py` moved to a follow-up change).
- Docs: README (what the patterns mean, the roadmap line), `openspec/docs/architecture.md`, `ЛОКАЛЬНІ-ЗМІНИ.md`, `licenses-third-party` only if anything from IBM is ever committed (it is not planned).
