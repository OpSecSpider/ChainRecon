# Proposal

## Why

Custodial Bitcoin mixers (Blender.io, Sinbad, ChipMixer, Bitcoin Fog) take coins into their own wallets and pay out other coins, so a trace that reaches one ends there. ChainRecon knows almost nothing about them today. Checked against the code and the local label database on 2026-11-25:

- **No curated record.** `known.json` and `entities.json` have no entry for any of the four. `known.json` has `mixer` entries only for Tornado Cash contracts.
- **Sanctions rows only.** After `update-labels --opensanctions`, 45 Bitcoin addresses of Blender.io and 2 of Sinbad come from the OFAC SDN list (OpenSanctions holders `NK-KufmBdWzVt6DBj8Ertkgoh` and `NK-3vNcvaCkqnTczbAYtrBVqj`, also in 0xB10C's OFAC list). They show as "OFAC SDN (sanctioned): Blender.io" with risk 100 and category `sanctions`. They get no `mixer` category, and nothing says the holder is a mixer. ChipMixer and Bitcoin Fog were never on the SDN list. Their addresses can only come from court and law-enforcement documents.
- **Listed addresses are a small part of each mixer.** A custodial mixer runs many wallets and spends them together, so common-input clustering from the published addresses can find more of its wallets. The clustering engine (4.6) would do this, but it never expands a member labelled `mixer`. It would also merge a mixer cluster into any ordinary cluster that touches it. A user's cluster can then grow into a mixer's wallet.

Phase-4 item 4.14 asks for these mixers' OFAC and court-document addresses as seeds, with expansion only as `heuristic` clusters (design.md decision 13 of add-open-attribution-sources: mixer methods are heuristics and never create labels).

## What Changes

- **Curated mixer entities.** `entities.json` gains `cr:blender`, `cr:sinbad`, `cr:chipmixer` and `cr:bitcoin-fog`. Each has the category `mixing_service`, a `mixer` block (custodial, chains `btc`, the date the service ended and how: sanctioned, seized or closed, with its source) and `risk: "mixer"` with a `risk_source`. `cr:blender` and `cr:sinbad` are `same_as` their OpenSanctions holders, so the sanctioned addresses' entity is the mixer.
- **Seeds come only from cited sources.** A mixer's seeds are (a) addresses whose official-list holder is `same_as` the mixer's entity, read from the lists already imported on the machine and never copied into the repository, and (b) `known.json` entries of type `mixer` with entity `cr:chipmixer` or `cr:bitcoin-fog`, each citing the court or law-enforcement document that prints the address (`source_kind: "court"` or `"government"`). Only addresses printed in a primary document are added. A mixer with none shows "no published addresses found" and lists the documents checked.
- **`mixer` risk category from the curated entity.** An address whose shown label's entity is a curated record with `risk: "mixer"` and a `risk_source` gets the `mixer` category (90) next to `sanctions`. The score stays the maximum, and the label type does not change.
- **Seeded mixer clusters.** `chainrecon mixers grow NAME` grows one common-input cluster from all of a mixer's seeds (seeds at distance 0). It uses the clustering engine with two differences: members that are the mixer's own seeds or members of its cluster are expanded, and the 2,000-address "probable service" stop does not apply because the cluster is known to be a service. Other services (an exchange co-signing, which would be a false link) are still not expanded. The cluster is stored with `seed_entity` and its seeds. It is grown across runs like any cluster.
- **Ordinary clusters stop at mixer clusters.** When `cluster ADDRESS` reaches a mixer seed or a member of a seeded mixer cluster, that member is not expanded or merged. The output says "reaches Blender.io (mixer; heuristic cluster) — not expanded".
- **Leads, never labels.** A member of a seeded mixer cluster keeps its own label (usually none) and gets no type, label or risk category. It is shown as a lead with method `mixer-cluster`, its distance and linking transaction, and the seed's source: in `label` / `profile` output, in trace findings and in the step graph's facts, e.g. "probably a Blender.io wallet (heuristic: mixer-cluster, 2 hops from an OFAC-listed address)". Trace decisions do not change.
- **CLI.**
  - `mixers list` shows each mixer with its status and seed counts by source. It also shows the stored cluster's size, confidence, whether it is complete and its date.
  - `mixers show NAME [--json]` shows the seeds with their sources and the stored cluster.
  - `mixers grow NAME [--max-reads N] [--max-addresses N]`.
  - `cluster` and `store clusters` mark seeded clusters with the mixer's name.
- **Web.** `/api/cluster` and `/api/graph-facts` carry `seeded_from` (entity id, name, seed source) for a seeded cluster. The side panel's cluster line and the graph tooltips show "Blender.io mixer cluster (heuristic)". Seeded clusters are grown from the CLI only.

Not in scope: Tornado Cash linking (4.13); non-custodial mixing beyond the CoinJoin detector (4.12); other custodial mixers (Helix, Samourai's custodial products, Wasabi coordinators). The catalogue format allows adding them later with their own sources. Chains other than Bitcoin, because none of the four has published non-Bitcoin addresses on the lists checked. Changing trace decisions or scoring cluster members. De-mixing a deposit to its payout.

Affected: CLI `mixers list|show|grow` (new), `cluster`, `store clusters`, `label` / `labels why` / `profile` (entity, `mixer` category, cluster lead), `trace` findings; web routes `/api/cluster`, `/api/graph-facts`, `/api/label`, the side panel and graph tooltips; output files: JSON reports, case files and evidence packs carry the `mixer` category and cluster leads where they already carry categories and findings.

**Network, keys, dependencies, files:** no new host, key or dependency. Seeds come from lists already imported (`bulk_labels.sqlite`) and from `known.json`. Growth reads histories from mempool.space through the existing cache and throttle, as `cluster` does. The documents behind the court seeds are read by hand during the change and cited, and are never fetched at runtime. `~/.chainrecon/transfers.sqlite` gets two new columns on `clusters` (`seed_entity`, `seeds`) so a seeded cluster survives between runs and is grown, not recomputed. No new file.

**Caps** (Resource limits): `mixers grow` has `--max-reads` 25 member histories a run (maximum 500), seeds read first, and `--max-addresses` 2,000 (maximum 10,000). History depth is 500 transactions per member (unchanged). Members read in full are not read again without `--fresh`. Other services met are not expanded. The probable-service stop does not apply. Reaching a cap is reported as in `cluster`: "stopped after 25 histories read — 20 seeds and 312 members not read yet; run again to grow". The cluster is marked incomplete. A seed or member with a history over 500 transactions (common for a mixer) is marked cut, and the cluster stays incomplete. Cache: the stored cluster with its seeds and the time of each read. `--offline` shows only that. `--fresh` re-reads within the caps. Web routes read only stored clusters.

## Capabilities

### New Capabilities
- `custodial-mixers`: the curated mixer catalogue and its sources. Covers seeds from official-list holders and cited documents, `mixers list|show|grow`, seeded clusters (expansion rules, caps, stop reasons, storage, offline/fresh), and members shown as `mixer-cluster` leads in label, trace, graph facts and web output, never as labels or risk.

### Modified Capabilities
- `address-clusters`: "Services are not expanded" is extended: a mixer seed or a member of a seeded mixer cluster stops ordinary growth, and seeded mixer clusters expand their own members. "Clusters that meet are merged": a seeded mixer cluster is never merged with an ordinary cluster.
- `risk-scoring`: `mixer` from a curated entity record marked `"risk": "mixer"` with a source, like `high-risk-exchange`.

## Impact

- Code:
  - `src/chainrecon/mixers.py` (new): catalogue, seeds, grow, leads.
  - `cluster.py`: seeded growth, the stop at mixer clusters, no merge.
  - `store.py`: columns, member lookup returning `seed_entity`.
  - `labels/entities.json`, `labels/known.json` (court seeds only).
  - `risk.py`: `ENTITY_RISKS` gains `mixer`.
  - `heuristics.py`: method `mixer-cluster`.
  - `labels/labels.py` / `graphfacts.py` / `trace.py`: the lead.
  - `cli.py`, `render.py`, `webapp.py`, `web/index.html`, `selftest.py`.
- Docs: `openspec/docs/architecture.md` (module, columns, caps), `README.md` (custodial mixers: what a seed claims, what a mixer cluster claims), `ЛОКАЛЬНІ-ЗМІНИ.md`.
