# reference-cases Specification

## Purpose
Keeps a few real, publicly documented thefts as offline reference cases, so that every change to tracing, heuristics, labels or fetchers is checked against what `trace` shows on real chain data, without network or API keys.

## Requirements

### Requirement: Reference cases are cited and bounded

Each reference case SHALL name its chain, a seed address, a time window, the trace parameters (direction, depth, branching), and at least one public source for the seed. Every cited fact checked for the case SHALL carry its own source. The window SHALL end where the cited sources describe the trail, and the frozen data SHALL contain no transfer outside it.

#### Scenario: Case without a source
- **WHEN** a case's definition has no source for its seed address
- **THEN** selftest fails for that case and names the missing source

#### Scenario: Transfer outside the window
- **WHEN** a frozen history holds a transfer dated after the window's end
- **THEN** selftest fails for that case and names the address and transaction

### Requirement: Ronin, Bybit and DMM are the first reference cases

ChainRecon SHALL ship the cases `ronin-2022` (Ethereum, Ronin Bridge exploiter), `bybit-2025` (Ethereum, Bybit exploiter) and `dmm-2024` (Bitcoin, DMM Bitcoin attacker), each with the facts its sources state that the trace can show.

#### Scenario: Ronin
- **WHEN** selftest replays `ronin-2022`
- **THEN** the seed is shown as a sanctioned address from the OFAC list, and the trail reaches a Tornado Cash address shown as a mixer, where it stops

#### Scenario: Bybit
- **WHEN** selftest replays `bybit-2025`
- **THEN** the seed's outgoing transfers inside the window go to many new wallets of about 10,000 ETH each, as the sources describe

#### Scenario: DMM
- **WHEN** selftest replays `dmm-2024`
- **THEN** the seed's outgoing transfers include all 10 addresses Beosin lists as where the stolen BTC was split

### Requirement: Selftest replays the cases offline

Selftest SHALL run the trace of every reference case over its frozen data with no network request and no API key, and SHALL produce the tree text, the findings and the graph as `trace`, case files and `/api/trace` would. Prices SHALL be absent, and labels SHALL come only from the labels shipped with ChainRecon.

#### Scenario: No network
- **WHEN** selftest replays the cases with every network call made to fail
- **THEN** every case runs to the end and no call is attempted

#### Scenario: Offline from the store
- **WHEN** a case is replayed once to fill the local store and then again with `--offline`
- **THEN** both runs give the same tree, findings and graph

### Requirement: Accepted output is a regression check

Each case SHALL hold the trace output the owner accepted. Selftest SHALL compare the replay with it and, when they differ, fail and print the lines that changed and the command that re-accepts the case. Re-accepting SHALL use the frozen data only and SHALL NOT touch the network.

#### Scenario: Heuristic changes the trail
- **WHEN** a change makes the replay of a case show a finding, stop or edge that its accepted output does not hold, or lose one it holds
- **THEN** selftest fails for that case, prints the added and removed lines, and names the re-accept command

#### Scenario: Re-accept
- **WHEN** the owner runs the re-accept command for a case with no network
- **THEN** the accepted output is rewritten from the frozen data, and the next selftest passes for that case

### Requirement: Cases are refreshed only by hand

Fixtures SHALL be frozen by a developer tool run by hand. It SHALL read only Etherscan (with the user's existing key) and mempool.space, walk the case with its trace parameters inside the window, store each address's history trimmed to the fields ChainRecon reads, and report every cap it reaches. Tests SHALL never run it.

#### Scenario: Cap reached while freezing
- **WHEN** an address holds more transfers inside the window than the per-address cap
- **THEN** the tool keeps the cap, records the address as truncated in the case, prints it, and selftest shows the case as truncated

#### Scenario: No Etherscan key
- **WHEN** the tool is asked to refresh an Ethereum case and no Etherscan key is set
- **THEN** it stops with a message naming the missing key and changes no fixture
