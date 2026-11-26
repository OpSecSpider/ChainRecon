# Design

## Context

- **Sanctions imports.** `update-labels --opensanctions` imports OFAC SDN rows into `bulk_labels.sqlite` (`imported`, dataset `os-us_ofac_sdn`, `actor` = `os:<holder id>`) and holders into `sanction_holders`. 0xB10C's OFAC list (`ofac-0xb10c`) has the same addresses without holders. Live local data (imported 2026-11-20):
  - Blender.io (`NK-KufmBdWzVt6DBj8Ertkgoh`, programme CYBER2): 45 btc addresses.
  - Sinbad (`NK-3vNcvaCkqnTczbAYtrBVqj`, CYBER2): 2 btc addresses.
  - ChipMixer and Bitcoin Fog: no rows.
- **Entities (4.5).** A sanctioned address's entity is its holder, `os:<id>` (spec entities). Curated records in `entities.json` can be `same_as` other ids (`labels.curated_for()` matches `entity_id in same_as`).
- **Risk (4.8).** `risk.ENTITY_RISKS = {"high-risk-exchange"}`: a curated record with `risk` and `risk_source` gives that category to addresses whose shown label's entity is the record. `mixer` (90) comes today only from label type `mixer`.
- **Clustering (4.6).** `cluster.grow()` does a breadth-first common-input closure over the stored tables `clusters` / `cluster_members` (PK `chain, method, address`). `cluster._service()` stops at shown-label types in `SERVICE_TYPES` (which includes `mixer`, not `sanctioned`). `PROBABLE_SERVICE = 2000` stops growth. Clusters that meet are merged.
- **Trace.** `trace.py` stops at types `exchange`, `mixer`, `sanctioned` (lines 145, 279). Findings with `kind` `heuristic` come from `heuristics.mark()`.
- **Graph facts (4.7).** `graphfacts.py` returns `cluster` per address from `store.cluster_brief`.

## Goals / Non-Goals

**Goals:**
- Name the four custodial mixers as entities with cited sources.
- Give their published addresses the `mixer` category.
- Grow their wallets as stored heuristic clusters within stated caps.
- Show cluster members as leads where an investigator meets them (label, trace, graph, panel).
- Keep ordinary clusters from growing into a mixer.

**Non-Goals:**
- Labelling or scoring cluster members.
- Changing trace decisions.
- Linking a deposit to a payout.
- Non-Bitcoin chains.
- Fetching court documents at runtime.
- Tornado Cash (4.13).

## Decisions

### 1. Catalogue lives in `entities.json`

Each mixer is a curated entity record with an extra `mixer` block:

```json
"cr:blender": {
  "name": "Blender.io",
  "categories": ["mixing_service"],
  "same_as": ["os:NK-KufmBdWzVt6DBj8Ertkgoh"],
  "source": "<OFAC press release, URL>",
  "risk": "mixer", "risk_source": "<OFAC designation 2022-05-06, URL>",
  "mixer": {"custodial": true, "chains": ["btc"],
            "ended": "2022-05-06", "ended_how": "sanctioned", "ended_source": "<URL>",
            "checked": ["<documents searched for addresses, URL each>"]},
  "added": "2026-11-25"
}
```

`mixers.catalogue()` returns the records that have a `mixer` block. Dates and URLs are filled in task 1.1 from the primary documents, not from memory:
- Blender.io: OFAC designation, May 2022.
- Sinbad: OFAC designation, November 2023, where Treasury calls it a successor of Blender.
- ChipMixer: DOJ and Europol takedown, March 2023.
- Bitcoin Fog: DOJ case against its operator.

A successor relation is stated in `source` text only. It never joins two catalogue entries.

Alternative considered: a separate `mixers.json`. Rejected because the entity record is already where the name, the `same_as` link and the risk flag live. A second file would duplicate them.

### 2. Seeds

`mixers.seeds(entity_id)` returns a list of `{address, chain, source, basis}`:

- **Official lists.** Rows in `imported` whose `actor` is one of the record's `same_as` ids and whose dataset is an official list (the sanctions datasets risk-scoring already treats as official). Read at call time and never copied into the repository: the lists are CC BY-NC (OpenSanctions) and change, and the user's own import is the source. `basis` is the list, the programme and the list's download date. Without an import, the mixer says "no list seeds: run update-labels --opensanctions".
- **Documents.** `known.json` entries with `type: "mixer"`, `entity: "cr:…"`, `source` naming the document with its URL and page or exhibit, and `source_kind` `court` or `government`. Only an address printed in the document is entered. An address found by a third party's analysis of the document is not entered. The address is copied and checked twice (checksum validation by `addresses.py`). The `known.json` row also gives the shown label (type `mixer`, so the trace stops at it as today).

0xB10C rows have no holder, so they never make a seed on their own. They do confirm the same addresses.

Spelling (found in task 1.4): `bulk.replace_dataset` stores every imported key lower-cased. Legacy and P2SH Bitcoin addresses are base58 and case-sensitive, so a lower-cased key cannot be sent to an explorer. `imported` therefore gains a column `spelled`, filled on import with the source's spelling when lower-casing changed it and the value is a plain alphanumeric address. Rows imported before this change have no spelling: such a seed is listed with `spelling_lost` and the hint to run `update-labels --opensanctions` again, and growth skips it. Nothing else reads `spelled` in this change.

### 3. `mixer` category from the curated entity

`risk.ENTITY_RISKS` becomes `{"high-risk-exchange", "mixer"}`. Rules are unchanged: a record without `risk_source` gives nothing, and `labels audit` lists it. A Blender.io address then has `sanctions` (100, fail-closed) and `mixer` (90). The score is 100, and the type stays `sanctioned`, so trace behaviour is unchanged.

### 4. Seeded growth

`mixers.grow(entity_id, max_reads, max_addresses)` calls `cluster.grow()` with `seeds=[…]` and `seed_entity=entity_id`. Changes inside `cluster.grow()` for a seeded run:

- All seeds enter at distance 0 and are read first: unread seeds before any member, in catalogue order.
- `_service(m)` does not stop a member that is a seed of this entity or a member of this cluster. A member whose shown label is another service (exchange, other mixer, bridge, DEX) is still not expanded. A mixer's cluster that reaches an exchange is a false link, or a mixer paying from an exchange account.
- The `PROBABLE_SERVICE` stop is skipped. The address cap is the bound: default 2,000, maximum 10,000.
- Seeds that never co-spend with each other still form one stored cluster, because the seeds are attributed by their source, not linked by the heuristic. Each member records `distance` from its nearest seed and `via_tx`.
- Confidence uses the existing rules (wide links give `medium`, ltc and doge do not apply). `confidence_reason` adds "seeds from <source>".

Largest structure in memory: one cluster's member dicts, up to 10,000 (as in 4.6), plus the seed list (at most a few hundred).

### 5. Storage

`clusters` gains `seed_entity TEXT`, `seeds TEXT` (a JSON list of `{address, source, basis, gone}`) and `meets TEXT` (decision 6), added by `ALTER TABLE` when the store opens, defaulting to NULL. Member rows are unchanged. Each mixer has one seeded cluster per chain and method. `mixers grow` finds it by `seed_entity`.

- **Incremental.** A later run reads unread seeds and members only.
- **New seeds.** A seed added later (a new list import) is inserted at distance 0 and read on the next run.
- **Removed seeds.** A seed whose source no longer lists it is marked `seed_gone` in `seeds`. It stays a member (its links were read) and the output says so.
- **Offline and fresh.** `--offline` shows the stored cluster and makes no request. `--fresh` re-reads within the caps.

### 6. Ordinary clusters stop at mixer clusters

In `cluster.grow()` without `seed_entity`, a candidate member is handled as follows:
- If it is in a seeded cluster (looked up in `cluster_members` and then `clusters.seed_entity`), or is a seed of a catalogue mixer, it is not added.
- The cluster records it under `not_expanded` with the reason "reaches Blender.io (mixer; heuristic cluster)". The cluster is then incomplete.

It is not merged. The member stays in the mixer cluster (the primary key allows one cluster per address and method). The meeting is stored in a third new column, `clusters.meets` (JSON: address, mixer, linking transaction), because the address cannot also be a member of the ordinary cluster. `cluster ADDRESS` on a mixer's seed or a member of its cluster exits with an error that names the mixer and points to `mixers show` (offline it shows the stored mixer cluster).

In a seeded run, reaching a member of an ordinary stored cluster merges that cluster into the mixer cluster as today. A user's cluster that co-spent with the mixer's wallet is the mixer's (common-input). The output names the merged cluster's seed so the investigator sees the claim.

Two seeded clusters of different mixers that meet are not merged. Both record the meeting address as "reaches Sinbad (mixer cluster)". Treasury's successor statement is not proof of shared wallets.

### 7. Leads

`heuristics.METHODS["mixer-cluster"]` = "addresses that co-signed inputs with a custodial mixer's published addresses are probably that mixer's wallets".

`mixers.lead(chain, address)` returns `None` for addresses that are not members, and for a seed, which has its own label. For a non-seed member it returns:

```
{kind: heuristic, method: mixer-cluster, entity, name, distance, via_tx, confidence, cluster_id, seed_source}
```

Where it is shown:
- **`label` / `profile`.** A line under the label: "probably a Blender.io wallet (heuristic: mixer-cluster, medium, 2 hops from an OFAC-listed address via <tx>)". In JSON as `heuristics: [lead]`, never in `label`, `type` or `risk_categories`.
- **Trace.** When a traced counterparty is a lead, the finding is "funds reach a probable Blender.io wallet (heuristic)". The trace continues as it would for an unknown address. Decisions are unchanged.
- **Graph facts.** `cluster.seeded_from = {entity, name, source}`. The tooltip and panel say "Blender.io mixer cluster (heuristic)".

Every text that names the mixer comes from the curated record, which is not chain data. The address and transaction ids are escaped like all other output.

### 8. CLI and output

- **`mixers list`.** Columns: name, status (ended date and how), seeds (lists / documents), and cluster (size, confidence, complete or stop reason, as of).
- **`mixers show NAME [--json]`.** Shows the record's sources, each seed with its basis and a "gone" mark, and the stored cluster summary with its first 50 members by distance (`--show N`). The JSON shape is the cluster JSON of 4.6 plus `seeded_from` and `seeds`.
- **`mixers grow NAME [--max-reads N] [--max-addresses N]`.** Caps are checked first, and a value above the maximum is refused before any read. NAME matches an id, name or alias, case-insensitively. An unknown name lists the catalogue.

Seeded clusters are not grown from the web. One seeded run can read 25 histories of busy wallets, which takes minutes on mempool.space, past what a request should take.

### 9. Test data

- **Synthetic.** selftest uses synthetic Esplora transactions for seeded growth, the stop at a mixer cluster, the merge of an ordinary cluster into a mixer cluster and the non-merge of two mixers.
- **List seeds.** A stub `imported` row set with two holder ids.
- **Document seeds.** The real `known.json` entries.
- **Network.** No test touches the network.
- **Live check.** Task 4.1 runs `mixers grow blender` on the owner's machine and records the reads, the time, the size and the stop reason.

## Risks / Trade-offs

- **False merges spread wider than in ordinary clusters**, because the probable-service stop is off. A mixer that ever co-spent with a payment processor's wallet pulls that wallet in. Mitigations:
  - Other services are not expanded.
  - The address cap still applies.
  - Every member has `via_tx` and distance.
  - Confidence is `medium` on wide links.
  - Leads say "probably".
- **Old histories.** Mixer wallets often have more than 500 transactions, so many members will be cut. The cluster stays incomplete and says how many members are cut.
- **Court documents are scarce.** ChipMixer and Bitcoin Fog may end with no document seeds. The catalogue then says so honestly, and no address is invented or taken from a secondary blog.
- **Privacy.** A lead about a member is a claim that an address belongs to a mixer, not that its sender is a criminal. README states this in the usage-policy section.

## Research results (task 1.1, 2026-11-25)

Primary documents read in full (PDFs as text). Every Bitcoin-address-shaped string in them was listed and checked against its context.

| Mixer | Ended | Document | Service addresses printed |
|---|---|---|---|
| Blender.io | OFAC designation 2022-05-06 | Treasury press release jy0768, "U.S. Treasury Issues First-Ever Sanctions on a Virtual Currency Mixer, Targets DPRK Cyber Threats" (https://home.treasury.gov/news/press-releases/jy0768) | none in the release; its addresses are on the SDN list (45 btc in the local `os-us_ofac_sdn` import) |
| Sinbad | OFAC designation 2023-11-29 | Treasury press release jy1933, "Treasury Sanctions Mixer Used by the DPRK to Launder Stolen Virtual Currency" (https://home.treasury.gov/news/press-releases/jy1933) | none in the release; 2 btc on the SDN list. The release says Sinbad "is believed by some industry experts to be a successor" to Blender.io; this is kept as text only (decision 1) |
| ChipMixer | takedown 2023-03-15 (US authorities and Germany's BKA: two domains, the back-end servers and over $46 million in bitcoin seized; HSI release https://www.ice.gov/news/releases/hsi-arizona-investigation-leads-takedown-cryptocurrency-mixer-processed-over-3) | FBI affidavit for a criminal complaint against Minh Quoc Nguyen, E.D. Pa. case 2:23-mj-00528, Document 1, filed 2023-03-14, 60 pages (https://www.justice.gov/opa/press-release/file/1574581/dl) | none. The affidavit prints 14 Bitcoin addresses (pp. 35–40), all attributed to the defendant personally: a payment address, his Binance deposit address and his Remitano deposit addresses. It says the ChipMixer addresses from the FBI's undercover transactions sit in a commercial vendor's cluster (p. 15) but does not print them. Personal addresses of a defendant are not mixer seeds and are not added. |
| Bitcoin Fog | operator arrested 2021-04-27; the complaint says the service was still operating on 2021-04-26 | Criminal complaint and statement of facts, US v. Roman Sterlingov, D.D.C. 1:21-cr-00399, signed 2021-04-26 (https://media.complianceconcourse.willkie.com/uploads/2024/04/20240312-Sterlingov-Complaint.pdf); Memorandum Opinion and Order on release of funds, same case, 2023-03-06 (https://www.govinfo.gov/content/pkg/USCOURTS-dcd-1_21-cr-00399/pdf/USCOURTS-dcd-1_21-cr-00399-1.pdf) | none; the undercover transactions are described by amount and date without addresses |

Not read: the D.C. Circuit opinion in No. 24-3161 (2026), because the court's server returned HTTP 500, and the DOJ conviction press release (March 2024). Both are listed in `mixer.checked` as not yet read.

Consequence: in this change no `known.json` document seed is added. ChipMixer and Bitcoin Fog show "no published addresses found" with the documents checked. Their records still give the entity and the risk source, so a seed can be added later from a document that prints one. Blender.io and Sinbad get list seeds only.
