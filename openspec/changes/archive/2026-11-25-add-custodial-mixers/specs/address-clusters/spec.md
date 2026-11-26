## MODIFIED Requirements

### Requirement: Services are not expanded
A member whose shown label is of type `exchange`, `service`, `mixer`, `dex` or `bridge` SHALL be kept in the cluster but its history SHALL NOT be read, and the cluster SHALL say which member stopped growth and why. A seed of a curated custodial mixer and a member of a seeded mixer cluster SHALL stop growth the same way, with the reason "reaches <mixer> (mixer; heuristic cluster) — not expanded", and SHALL NOT be added to the ordinary cluster. A cluster that passes 2,000 addresses SHALL stop growing with the reason "probably a service's wallet"; this stop SHALL NOT apply to a seeded mixer cluster. The seed's own history SHALL be read once even when it is labelled.

#### Scenario: Exchange hot wallet among the co-signers
- **WHEN** a member is labelled "Binance" (exchange)
- **THEN** its history is not read, the cluster is incomplete and the output says "reaches Binance (exchange) — not expanded"

#### Scenario: Cluster asked for a mixer's address
- **WHEN** `cluster ADDRESS` runs for a member of Blender.io's seeded cluster or one of its seeds
- **THEN** it exits with an error naming Blender.io as a mixer's heuristic cluster and pointing to `mixers show`, and reads nothing

#### Scenario: Ordinary cluster reaches a mixer cluster
- **WHEN** `cluster ADDRESS` grows to an unlabelled address that is a member of Blender.io's seeded cluster
- **THEN** that address is not added or read, the cluster is incomplete and the output says "reaches Blender.io (mixer; heuristic cluster) — not expanded"

### Requirement: Clusters that meet are merged
When growth reaches a member of another stored cluster of the same chain and method, the two clusters SHALL be merged into one, and the output SHALL say so with the other cluster's seed and size. The merged cluster SHALL be complete only if both were. An ordinary cluster SHALL never absorb a seeded mixer cluster. Growth of a seeded mixer cluster SHALL absorb an ordinary cluster it reaches. Two seeded clusters of different mixers SHALL NOT be merged, and the one that grew into the other SHALL name it at the meeting address.

#### Scenario: Merge
- **WHEN** clusters of S1 and S2 are stored separately and growth from S1 adds a member of S2's cluster
- **THEN** one cluster remains containing both, and the output says it merged a stored cluster with S2's seed and size

#### Scenario: Mixer cluster reaches an ordinary cluster
- **WHEN** Blender.io's seeded cluster grows to a member of a stored ordinary cluster seeded at U
- **THEN** the ordinary cluster becomes part of Blender.io's cluster and the output names U and its size

#### Scenario: Two mixers meet
- **WHEN** Sinbad's seeded cluster grows to a member of Blender.io's seeded cluster
- **THEN** both clusters stay separate, and Sinbad's output says "reaches Blender.io (mixer cluster) — not merged"
