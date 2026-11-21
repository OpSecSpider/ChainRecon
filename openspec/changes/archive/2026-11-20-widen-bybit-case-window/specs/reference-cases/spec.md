## MODIFIED Requirements

### Requirement: Ronin, Bybit and DMM are the first reference cases

ChainRecon SHALL ship the cases `ronin-2022` (Ethereum, Ronin Bridge exploiter), `bybit-2025` (Ethereum, Bybit exploiter, 2025-02-21 to 2025-03-03) and `dmm-2024` (Bitcoin, DMM Bitcoin attacker), each with the facts its sources state that the trace can show.

#### Scenario: Ronin
- **WHEN** selftest replays `ronin-2022`
- **THEN** the seed is shown as a sanctioned address from the OFAC list, and the trail reaches a Tornado Cash address shown as a mixer, where it stops

#### Scenario: Bybit
- **WHEN** selftest replays `bybit-2025`
- **THEN** the seed's outgoing transfers inside the window go to many new wallets of about 10,000 ETH each, as the sources describe

#### Scenario: Bybit payouts past the dust
- **WHEN** selftest replays `bybit-2025`, whose seed received more dust transfers after the payouts than one Etherscan page holds
- **THEN** the trace still shows the 10,000 ETH payouts, read from older pages

#### Scenario: DMM
- **WHEN** selftest replays `dmm-2024`
- **THEN** the seed's outgoing transfers include all 10 addresses Beosin lists as where the stolen BTC was split

### Requirement: Selftest replays the cases offline

Selftest SHALL run the trace of every reference case over its frozen data with no network request and no API key, and SHALL produce the tree text, the findings and the graph as `trace`, case files and `/api/trace` would. Prices SHALL be absent, and labels SHALL come only from the labels shipped with ChainRecon. Frozen Etherscan histories SHALL be answered page by page as Etherscan answers them: newest first, as many rows as the request asks up to Etherscan's largest page, bounded by the requested start and end blocks.

#### Scenario: No network
- **WHEN** selftest replays the cases with every network call made to fail
- **THEN** every case runs to the end and no call is attempted

#### Scenario: Offline from the store
- **WHEN** a case is replayed once to fill the local store and then again with `--offline`
- **THEN** both runs give the same tree, findings and graph

#### Scenario: History longer than one page
- **WHEN** a frozen address holds more rows inside the window than one request returns
- **THEN** the replay reads the older rows with the end-block cursor, as a live trace does, and no row is read twice

### Requirement: Cases are refreshed only by hand

Fixtures SHALL be frozen by a developer tool run by hand. It SHALL read only Etherscan (with the user's existing key) and mempool.space, walk the case with its trace parameters inside the window, store each address's history trimmed to the fields ChainRecon reads, and report every cap it reaches. It SHALL read an Etherscan list page by page, 1000 rows a page by the end-block cursor, up to 5 pages, keeping dust rows. Tests SHALL never run it.

#### Scenario: Cap reached while freezing
- **WHEN** an address holds more transfers inside the window than the per-address cap
- **THEN** the tool keeps the cap, records the address as truncated in the case, prints it, and selftest shows the case as truncated

#### Scenario: History past one page
- **WHEN** an address holds more than 1000 rows in a list inside the window and fewer than 5 pages' worth
- **THEN** the tool stores all of them once each and does not record the address as truncated

#### Scenario: No Etherscan key
- **WHEN** the tool is asked to refresh an Ethereum case and no Etherscan key is set
- **THEN** it stops with a message naming the missing key and changes no fixture
